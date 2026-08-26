"""Text-to-speech: generate a one-shot preview and broadcast it.

Mirrors the YouTube flow in routers/explore.py — synthesise into a temporary
token-named preview file and hand back its URL. Saving to the board is not a
route here: the client posts the preview URL to POST /api/sounds, which already
knows how to promote a preview (see _ingest_url in routers/sounds.py).
"""
from __future__ import annotations

import asyncio
import re
import secrets
import time
from datetime import UTC, datetime
from pathlib import Path

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import FileResponse

from ..config import Settings
from ..deps import ActiveUser, CurrentUser, DbSession, SettingsDep
from ..models import User
from ..schemas import TtsSpeakIn, TtsSpeakOut, TtsVoiceOut, TtsVoicesOut, WsTtsEvent
from ..services import global_mute, ratelimit, room_mute, storage, tts
from ..services.rooms import resolve_active_room
from ..ws.manager import manager

router = APIRouter(prefix="/tts", tags=["tts"])

PREVIEW_SUBDIR = "_tts_previews"
_PREVIEW_TTL_SECONDS = 3600.0
_TOKEN_RE = re.compile(r"^[A-Za-z0-9_\-]{8,40}\.mp3$")


def _cleanup_old_previews(prev_dir: Path) -> None:
    cutoff = time.time() - _PREVIEW_TTL_SECONDS
    for f in prev_dir.iterdir():
        try:
            if f.is_file() and f.stat().st_mtime < cutoff:
                f.unlink(missing_ok=True)
        except OSError:
            continue


def _check_rate_limit(user: User, settings: Settings) -> None:
    window = settings.rate_limit_tts_window_seconds
    retry_in = ratelimit.check(
        "tts", user.id, settings.rate_limit_tts, window, exempt=user.is_superadmin
    )
    if retry_in is not None:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Rate limit: max {settings.rate_limit_tts} per {window}s. "
            f"Try again in {retry_in}s.",
        )


@router.get("/voices", response_model=TtsVoicesOut)
async def tts_voices(_: CurrentUser, settings: SettingsDep) -> TtsVoicesOut:
    voices = tts.list_voices(settings)
    return TtsVoicesOut(
        voices=[
            TtsVoiceOut(
                id=v.id,
                name=v.name,
                language_code=v.language_code,
                language_name=v.language_name,
            )
            for v in voices
        ],
        # Report the voice a speak-without-voice would actually use, so the
        # dialog preselects it (configured default, else the first scanned one).
        default_voice=tts.resolve_voice(None, settings).id if voices else None,
        max_chars=settings.tts_max_chars,
    )


@router.post("/speak", response_model=TtsSpeakOut)
async def tts_speak(
    body: TtsSpeakIn,
    user: ActiveUser,
    session: DbSession,
    settings: SettingsDep,
) -> TtsSpeakOut:
    if not settings.tts_enabled:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Text-to-speech is disabled.",
        )

    # Same rule as POST /sounds/{id}/play: a global mute silences the board for
    # everyone but the superadmin, so speech must not slip past it either.
    if global_mute.state().active and not user.is_superadmin:
        raise HTTPException(
            status_code=status.HTTP_423_LOCKED,
            detail="Sounds are globally muted.",
        )

    room = await resolve_active_room(session, user)
    if room_mute.state(room.id).active and not user.is_superadmin:
        raise HTTPException(
            status_code=status.HTTP_423_LOCKED,
            detail="Sounds are muted in this room.",
        )

    text = body.text.strip()
    if not text:
        raise HTTPException(status_code=422, detail="Text must not be empty.")
    if len(text) > settings.tts_max_chars:
        raise HTTPException(
            status_code=422,
            detail=f"Text is {len(text)} characters; max is {settings.tts_max_chars}.",
        )

    voice = tts.resolve_voice(body.voice, settings)
    _check_rate_limit(user, settings)

    prev_dir = settings.storage_dir / PREVIEW_SUBDIR
    prev_dir.mkdir(parents=True, exist_ok=True)
    _cleanup_old_previews(prev_dir)

    token = secrets.token_urlsafe(12)
    out_path = prev_dir / f"{token}.mp3"

    try:
        await asyncio.wait_for(
            tts.synthesize(text, voice, out_path, settings),
            timeout=settings.tts_timeout_seconds,
        )
    except asyncio.TimeoutError as exc:
        out_path.unlink(missing_ok=True)
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail="Speech synthesis timed out.",
        ) from exc

    preview_url = f"/api/tts/preview/{token}.mp3"
    duration_ms = storage.probe_duration_ms(out_path)

    await manager.broadcast_to_room(
        room.id,
        WsTtsEvent(
            room_id=room.id,
            sound_url=preview_url,
            text=text,
            voice=voice.id,
            by=user.username,
            by_user_id=user.id,
            at=datetime.now(tz=UTC),
        ),
    )

    return TtsSpeakOut(preview_url=preview_url, duration_ms=duration_ms, voice=voice.id)


@router.get("/preview/{token}")
async def tts_preview(token: str, settings: SettingsDep) -> FileResponse:
    if not _TOKEN_RE.fullmatch(token):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)
    path = settings.storage_dir / PREVIEW_SUBDIR / token
    if not path.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)
    return FileResponse(path, media_type="audio/mpeg", filename=token)
