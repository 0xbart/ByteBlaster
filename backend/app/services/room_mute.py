"""In-memory per-room mute state — same pattern as services/global_mute.py,
keyed by room_id. Coexists with the global mute; global mute always wins
(checked separately, first, by callers).
"""
from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta

from ..schemas import GlobalMuteState

_lock = asyncio.Lock()
_state: dict[int, dict[str, object]] = {}
_expiry_tasks: dict[int, asyncio.Task] = {}


def _default() -> dict[str, object]:
    return {"active": False, "by": None, "at": None, "expires_at": None}


def state(room_id: int) -> GlobalMuteState:
    s = _state.get(room_id, _default())
    return GlobalMuteState(
        active=bool(s["active"]),
        by=s["by"],  # type: ignore[arg-type]
        at=s["at"],  # type: ignore[arg-type]
        expires_at=s["expires_at"],  # type: ignore[arg-type]
    )


async def _broadcast_state(room_id: int) -> None:
    from ..ws.manager import manager
    from ..schemas import WsRoomMuteEvent

    s = state(room_id)
    await manager.broadcast_to_room(
        room_id,
        WsRoomMuteEvent(room_id=room_id, active=s.active, by=s.by, at=s.at, expires_at=s.expires_at),
    )


async def _auto_unmute(room_id: int, delay_seconds: float) -> None:
    try:
        await asyncio.sleep(delay_seconds)
    except asyncio.CancelledError:
        return
    async with _lock:
        s = _state.get(room_id)
        if s is None or not s["active"]:
            return
        _state[room_id] = _default()
    await _broadcast_state(room_id)


def _cancel_expiry(room_id: int) -> None:
    task = _expiry_tasks.pop(room_id, None)
    if task is not None and not task.done():
        task.cancel()


async def set_state(
    room_id: int, active: bool, by: str, duration_minutes: int | None = None
) -> GlobalMuteState:
    _cancel_expiry(room_id)
    now = datetime.now(tz=UTC)
    async with _lock:
        s = _default()
        s["active"] = bool(active)
        s["by"] = by
        s["at"] = now if active else None
        if active and duration_minutes and duration_minutes > 0:
            s["expires_at"] = now + timedelta(minutes=int(duration_minutes))
        else:
            s["expires_at"] = None
        _state[room_id] = s
    if active and duration_minutes and duration_minutes > 0:
        _expiry_tasks[room_id] = asyncio.create_task(_auto_unmute(room_id, duration_minutes * 60))
    return state(room_id)
