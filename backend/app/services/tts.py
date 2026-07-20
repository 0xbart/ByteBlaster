"""Offline text-to-speech via Piper.

Voices are ``.onnx`` model files with a sibling ``.onnx.json`` config, dropped
into ``settings.tts_voices_dir``. The directory scan below is the whole
language-extension mechanism: no voice or language is named in code, so adding
a language means adding two files and restarting.

Piper writes 16/22.05 kHz mono wav; ffmpeg re-encodes to the same mp3 shape the
rest of the storage layer uses (see ``services/editor.py``).
"""
from __future__ import annotations

import asyncio
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException, status

from ..config import Settings

# Piper on 2 cores: let one synthesis run at a time so concurrent requests
# queue instead of thrashing. Waiting here counts toward the caller's timeout.
_synth_lock = asyncio.Semaphore(1)


@dataclass(frozen=True)
class VoiceInfo:
    id: str  # file stem, e.g. "nl_NL-mls_7432-low"
    name: str  # human label, e.g. "mls_7432 (low)"
    language_code: str  # e.g. "nl_NL"
    language_name: str  # e.g. "Nederlands"


# Cache the scan against the voices dir mtime so it doesn't run per request.
_voice_cache: tuple[float, tuple[VoiceInfo, ...]] | None = None


def _parse_voice(model: Path) -> VoiceInfo | None:
    config = model.with_suffix(".onnx.json")
    if not config.is_file():
        return None
    try:
        with config.open("rb") as f:
            meta = json.load(f)
    except (OSError, ValueError):
        return None
    if not isinstance(meta, dict):
        return None

    lang = meta.get("language")
    if isinstance(lang, dict):
        code = str(lang.get("code") or "").strip()
        native = str(lang.get("name_native") or "").strip()
        english = str(lang.get("name_english") or "").strip()
    else:
        code, native, english = "", "", ""
    if not code:
        # Older voice configs only carry the espeak voice ("nl", "en-us").
        espeak = meta.get("espeak")
        if isinstance(espeak, dict):
            code = str(espeak.get("voice") or "").strip()
    if not code:
        code = model.stem.split("-", 1)[0]

    # "nl_NL-mls_7432-low" -> "mls_7432 (low)"
    parts = model.stem.split("-")
    name = f"{parts[1]} ({parts[2]})" if len(parts) >= 3 else model.stem

    return VoiceInfo(
        id=model.stem,
        name=name,
        language_code=code,
        language_name=native or english or code,
    )


def list_voices(settings: Settings) -> list[VoiceInfo]:
    """Scan the voices dir. Returns [] when TTS is off or nothing is mounted."""
    global _voice_cache

    if not settings.tts_enabled:
        return []
    voices_dir = settings.tts_voices_dir
    try:
        stamp = voices_dir.stat().st_mtime
    except OSError:
        return []

    if _voice_cache is not None and _voice_cache[0] == stamp:
        return list(_voice_cache[1])

    found = [v for m in sorted(voices_dir.glob("*.onnx")) if (v := _parse_voice(m))]
    _voice_cache = (stamp, tuple(found))
    return found


def resolve_voice(voice_id: str | None, settings: Settings) -> VoiceInfo:
    """Map a client-supplied id onto a scanned voice.

    Never builds a path from the client string: the id must match a voice the
    scan already found, so a traversal attempt just 404s.
    """
    voices = list_voices(settings)
    if not voices:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Text-to-speech is not configured (no voices installed).",
        )
    wanted = (voice_id or settings.tts_default_voice or "").strip()
    for v in voices:
        if v.id == wanted:
            return v
    if voice_id:
        raise HTTPException(status_code=404, detail=f"Unknown voice: {voice_id!r}.")
    # Configured default is missing — fall back rather than break the feature.
    return voices[0]


async def synthesize(text: str, voice: VoiceInfo, out_path: Path, settings: Settings) -> None:
    """Render `text` to an mp3 at `out_path` (piper -> wav -> ffmpeg -> mp3)."""
    model = settings.tts_voices_dir / f"{voice.id}.onnx"
    if not model.is_file():
        raise HTTPException(status_code=404, detail=f"Voice file missing: {voice.id}.")

    tmp_wav = out_path.parent / f".tts-{uuid4().hex}.wav"
    async with _synth_lock:
        try:
            await _run_piper(text, model, tmp_wav)
            await _encode_mp3(tmp_wav, out_path)
        finally:
            tmp_wav.unlink(missing_ok=True)


async def _run_piper(text: str, model: Path, out_wav: Path) -> None:
    proc = await asyncio.create_subprocess_exec(
        sys.executable,
        "-m",
        "piper",
        "--model",
        str(model),
        "--output_file",
        str(out_wav),
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.PIPE,
    )
    _, stderr = await proc.communicate(text.encode("utf-8"))
    if proc.returncode != 0:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"piper failed: {stderr.decode(errors='ignore')[:200]}",
        )
    if not out_wav.is_file() or out_wav.stat().st_size == 0:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="piper produced no audio.",
        )


async def _encode_mp3(src_wav: Path, out_mp3: Path) -> None:
    proc = await asyncio.create_subprocess_exec(
        "ffmpeg",
        "-nostdin",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(src_wav),
        "-c:a",
        "libmp3lame",
        "-q:a",
        "4",
        "-ar",
        "44100",
        "-ac",
        "2",
        "-y",
        str(out_mp3),
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.PIPE,
    )
    _, stderr = await proc.communicate()
    if proc.returncode != 0:
        out_mp3.unlink(missing_ok=True)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"ffmpeg failed: {stderr.decode(errors='ignore')[:200]}",
        )
    if not out_mp3.is_file() or out_mp3.stat().st_size == 0:
        out_mp3.unlink(missing_ok=True)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="ffmpeg produced no output.",
        )
