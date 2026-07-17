"""Personal, time-limited per-user mutes.

A personal mute means "A stops HEARING B": it is a private preference of the
muter, not a punishment. B is never told, nothing is broadcast, and no activity
entry is written — the muted user's events still reach the muter, who simply
skips the audio client-side (see frontend useWebSocket dispatch).

State lives in the ``user_mutes`` table; a row's existence IS the mute. This
service schedules a background task per mute that deletes the row on expiry and
pushes a fresh snapshot to the muter's sockets, so the UI flips back without a
reload.

Single-worker office deployment: tasks live in this process. ``reschedule_all``
re-arms them after a backend restart (mirrors ``services/ban.py``).
"""
from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import SessionLocal
from ..models import User, UserMute

if TYPE_CHECKING:
    from ..schemas import UserMuteOut

# (muter_id, muted_id) -> pending auto-unmute task.
_tasks: dict[tuple[int, int], asyncio.Task] = {}


def cancel(muter_id: int, muted_id: int) -> None:
    """Cancel a pending auto-unmute (e.g. on manual unmute or re-mute)."""
    task = _tasks.pop((muter_id, muted_id), None)
    if task is not None and not task.done():
        task.cancel()


def schedule(muter_id: int, muted_id: int, expires_at: datetime) -> None:
    """(Re)arm an auto-unmute for the (muter, muted) pair at ``expires_at``."""
    cancel(muter_id, muted_id)
    delay = (expires_at - datetime.now(tz=UTC)).total_seconds()
    _tasks[(muter_id, muted_id)] = asyncio.create_task(
        _auto_unmute(muter_id, muted_id, max(0.0, delay))
    )


async def _auto_unmute(muter_id: int, muted_id: int, delay_seconds: float) -> None:
    try:
        await asyncio.sleep(delay_seconds)
    except asyncio.CancelledError:
        return

    async with SessionLocal() as session:
        row = (
            await session.execute(
                select(UserMute).where(
                    UserMute.muter_user_id == muter_id,
                    UserMute.muted_user_id == muted_id,
                )
            )
        ).scalar_one_or_none()
        if row is None:
            _tasks.pop((muter_id, muted_id), None)
            return
        # Guard against clock races / rescheduling: only lift if actually due.
        if row.expires_at > datetime.now(tz=UTC):
            schedule(muter_id, muted_id, row.expires_at)
            return
        await session.delete(row)
        await session.commit()

    _tasks.pop((muter_id, muted_id), None)
    # Private to the muter: no broadcast, no event sound.
    await push_to_user(muter_id)


async def list_for(session: AsyncSession, muter_id: int) -> list["UserMuteOut"]:
    """Mutes currently held by ``muter_id``.

    The ``expires_at > now()`` filter is the correctness guard (cf. the lazy ban
    clear in deps.py): a row that outlived its task can never apply.
    """
    from ..schemas import UserMuteOut

    rows = (
        await session.execute(
            select(UserMute, User.username)
            .join(User, User.id == UserMute.muted_user_id)
            .where(
                UserMute.muter_user_id == muter_id,
                UserMute.expires_at > datetime.now(tz=UTC),
            )
        )
    ).all()
    return [
        UserMuteOut(
            muted_user_id=mute.muted_user_id,
            username=username,
            expires_at=mute.expires_at,
        )
        for mute, username in rows
    ]


async def push_to_user(muter_id: int) -> None:
    """Send ``muter_id`` a fresh snapshot of their own mute list (all tabs)."""
    # Local imports avoid a circular dependency at module load.
    from ..schemas import WsPersonalMutesEvent
    from ..ws.manager import manager

    async with SessionLocal() as session:
        mutes = await list_for(session, muter_id)
    # No-op if the user has no sockets open.
    await manager.send_to_user(muter_id, WsPersonalMutesEvent(mutes=mutes))


async def reschedule_all() -> None:
    """Re-arm auto-unmute tasks for all stored mutes (startup).

    Rows that are already due get delay 0 and clean themselves up immediately.
    """
    async with SessionLocal() as session:
        rows = list((await session.execute(select(UserMute))).scalars().all())
    for row in rows:
        schedule(row.muter_user_id, row.muted_user_id, row.expires_at)


async def clear_for_pair(session: AsyncSession, muter_id: int, muted_id: int) -> None:
    """Delete a mute if present. Idempotent — no error when there is none."""
    await session.execute(
        delete(UserMute).where(
            UserMute.muter_user_id == muter_id,
            UserMute.muted_user_id == muted_id,
        )
    )
    await session.commit()
    cancel(muter_id, muted_id)
