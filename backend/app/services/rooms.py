"""Room membership/role business logic.

Kick-cooldown and last-admin/General guards live here so every entry point
(router, future callers) gets the same rules. WS membership-set sync
(``manager.update_room_membership``) happens here too, in every mutator, so
it can never be forgotten in a router — visible broadcasts (feed entries,
targeted kick notices) stay the router's job, mirroring how other routers
build their own WsSoundAddedEvent/etc. after calling into a service.
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import Room, RoomMembership, User

KICK_COOLDOWN_SECONDS = 120

# (room_id, user_id) -> cooldown expiry. In-memory, same "office deployment,
# state may reset on restart" philosophy as services/global_mute.py.
_kick_cooldowns: dict[tuple[int, int], datetime] = {}


async def _joined_room_ids(session: AsyncSession, user_id: int) -> frozenset[int]:
    rows = await session.execute(
        select(RoomMembership.room_id).where(RoomMembership.user_id == user_id)
    )
    return frozenset(r[0] for r in rows.all())


async def _sync_ws_membership(session: AsyncSession, user_id: int) -> None:
    from ..ws.manager import manager

    await manager.update_room_membership(user_id, await _joined_room_ids(session, user_id))


def kick_cooldown_remaining(room_id: int, user_id: int) -> int | None:
    """Seconds left on a kick cooldown for (room, user), or None if clear."""
    expiry = _kick_cooldowns.get((room_id, user_id))
    if expiry is None:
        return None
    remaining = (expiry - datetime.now(tz=UTC)).total_seconds()
    if remaining <= 0:
        _kick_cooldowns.pop((room_id, user_id), None)
        return None
    return int(remaining) + 1


async def get_general_room(session: AsyncSession) -> Room:
    room = (await session.execute(select(Room).where(Room.is_default.is_(True)))).scalar_one()
    return room


async def resolve_active_room(session: AsyncSession, user: User) -> Room:
    """Self-healing fallback: NULL/dangling active_room_id -> General, persisted."""
    if user.active_room_id is not None:
        room = await session.get(Room, user.active_room_id)
        if room is not None:
            return room
    general = await get_general_room(session)
    user.active_room_id = general.id
    await session.commit()
    return general


async def create_room(session: AsyncSession, name: str, creator: User) -> Room:
    room = Room(name=name, created_by_user_id=creator.id)
    session.add(room)
    await session.flush()
    session.add(RoomMembership(room_id=room.id, user_id=creator.id, role="admin"))
    await session.commit()
    await session.refresh(room)
    await _sync_ws_membership(session, creator.id)

    from . import badges

    await badges.award_one_shot(session, creator, "founder")
    return room


async def join_room(session: AsyncSession, room: Room, user: User) -> RoomMembership:
    remaining = kick_cooldown_remaining(room.id, user.id)
    if remaining is not None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"You were recently kicked from this room. Try again in {remaining}s.",
        )
    existing = (
        await session.execute(
            select(RoomMembership).where(
                RoomMembership.room_id == room.id, RoomMembership.user_id == user.id
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        return existing
    membership = RoomMembership(room_id=room.id, user_id=user.id, role="member")
    session.add(membership)
    await session.commit()
    await session.refresh(membership)
    await _sync_ws_membership(session, user.id)

    # General is everyone's default room, not "somebody else's" in the sense
    # this badge means — only count joining an actual player-created room.
    if not room.is_default and room.created_by_user_id != user.id:
        from . import badges

        await badges.award_one_shot(session, user, "guest_star")
    return membership


async def leave_room(session: AsyncSession, room: Room, user: User) -> bool:
    """Leave ``room``. Returns True if the room was deleted as a result
    (the leaving user was its last remaining member — see the room-delete
    branch below), False for a normal membership removal."""
    if room.is_default:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="You cannot leave the General room."
        )
    membership = (
        await session.execute(
            select(RoomMembership).where(
                RoomMembership.room_id == room.id, RoomMembership.user_id == user.id
            )
        )
    ).scalar_one_or_none()
    if membership is None:
        return False

    member_count = (
        await session.execute(
            select(func.count(RoomMembership.id)).where(RoomMembership.room_id == room.id)
        )
    ).scalar_one()
    if member_count <= 1:
        # Last member leaving: the room has no one left to hand it to, so it
        # gets deleted along with everything scoped to it (sounds, categories,
        # tags, plays — all ON DELETE CASCADE from rooms.id). The client is
        # responsible for confirming this destructively with the user first.
        if user.active_room_id == room.id:
            general = await get_general_room(session)
            user.active_room_id = general.id
        await session.delete(room)
        await session.commit()
        await _sync_ws_membership(session, user.id)

        from . import badges

        await badges.award_one_shot(session, user, "ghost_town")
        return True

    if membership.role == "admin":
        other_admins = (
            await session.execute(
                select(RoomMembership.id).where(
                    RoomMembership.room_id == room.id,
                    RoomMembership.role == "admin",
                    RoomMembership.user_id != user.id,
                )
            )
        ).first()
        if other_admins is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="You are the only admin. Promote another member to admin before leaving.",
            )
    await session.delete(membership)
    if user.active_room_id == room.id:
        general = await get_general_room(session)
        user.active_room_id = general.id
    await session.commit()
    await _sync_ws_membership(session, user.id)
    return False


async def switch_active_room(session: AsyncSession, user: User, room: Room) -> RoomMembership:
    membership = await join_room(session, room, user)
    user.active_room_id = room.id
    await session.commit()
    return membership


async def kick(session: AsyncSession, room: Room, target: User, actor: User) -> None:
    if room.is_default:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Cannot kick from the General room."
        )
    membership = (
        await session.execute(
            select(RoomMembership).where(
                RoomMembership.room_id == room.id, RoomMembership.user_id == target.id
            )
        )
    ).scalar_one_or_none()
    if membership is None:
        return
    await session.delete(membership)
    if target.active_room_id == room.id:
        general = await get_general_room(session)
        target.active_room_id = general.id
    await session.commit()
    _kick_cooldowns[(room.id, target.id)] = datetime.now(tz=UTC) + timedelta(
        seconds=KICK_COOLDOWN_SECONDS
    )
    await _sync_ws_membership(session, target.id)


async def set_role(session: AsyncSession, room: Room, target: User, role: str) -> RoomMembership:
    membership = (
        await session.execute(
            select(RoomMembership).where(
                RoomMembership.room_id == room.id, RoomMembership.user_id == target.id
            )
        )
    ).scalar_one_or_none()
    if membership is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not a member of this room.")
    if membership.role == "admin" and role != "admin":
        other_admins = (
            await session.execute(
                select(RoomMembership.id).where(
                    RoomMembership.room_id == room.id,
                    RoomMembership.role == "admin",
                    RoomMembership.user_id != target.id,
                )
            )
        ).first()
        if other_admins is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot demote the only admin. Promote another member first.",
            )
    membership.role = role
    await session.commit()
    await session.refresh(membership)
    return membership
