from __future__ import annotations

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from ..deps import ActiveUser, CurrentUser, DbSession, SettingsDep
from ..deps_rooms import RoomAdmin, RoomKickmaster, RoomMutemaster
from ..models import Room, RoomMembership, User
from ..schemas import (
    GlobalMuteSetIn,
    GlobalMuteState,
    RoomIn,
    RoomMemberOut,
    RoomMembershipOut,
    RoomOut,
    RoomRoleSetIn,
    WsRoomKickedEvent,
    WsRoomMemberJoinedEvent,
    WsRoomMemberLeftEvent,
    WsRoomMuteEvent,
)
from ..services import ratelimit, room_mute
from ..services import rooms as rooms_service
from ..ws.manager import manager

router = APIRouter(prefix="/rooms", tags=["rooms"])


async def _to_out(session: DbSession, room: Room) -> RoomOut:
    count = (
        await session.execute(
            select(func.count(RoomMembership.id)).where(RoomMembership.room_id == room.id)
        )
    ).scalar_one()
    return RoomOut(id=room.id, name=room.name, is_default=room.is_default, member_count=count)


@router.get("", response_model=list[RoomOut])
async def list_rooms(_: CurrentUser, session: DbSession) -> list[RoomOut]:
    rows = (await session.execute(select(Room).order_by(Room.name.asc()))).scalars().all()
    return [await _to_out(session, r) for r in rows]


@router.post("", response_model=RoomOut, status_code=status.HTTP_201_CREATED)
async def create_room(
    body: RoomIn, user: ActiveUser, session: DbSession, settings: SettingsDep
) -> RoomOut:
    window = settings.rate_limit_room_create_window_seconds
    retry_in = ratelimit.check(
        "room_create", user.id, settings.rate_limit_room_create, window, exempt=user.is_superadmin
    )
    if retry_in is not None:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Rate limit: max {settings.rate_limit_room_create} rooms per {window}s. "
            f"Try again in {retry_in}s.",
            headers={"Retry-After": str(retry_in)},
        )
    name = body.name.strip()
    try:
        room = await rooms_service.create_room(session, name, user)
    except IntegrityError:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=f"Room '{name}' already exists."
        ) from None
    return await _to_out(session, room)


@router.get("/mine", response_model=list[RoomMembershipOut])
async def my_rooms(user: ActiveUser, session: DbSession) -> list[RoomMembershipOut]:
    rows = (
        await session.execute(
            select(RoomMembership, Room.name)
            .join(Room, Room.id == RoomMembership.room_id)
            .where(RoomMembership.user_id == user.id)
            .order_by(Room.is_default.desc(), Room.name.asc())
        )
    ).all()
    return [
        RoomMembershipOut(
            room_id=m.room_id,
            room_name=name,
            role=m.role,
            is_active=(m.room_id == user.active_room_id),
        )
        for (m, name) in rows
    ]


@router.get("/{room_id}", response_model=RoomOut)
async def get_room(room_id: int, _: CurrentUser, session: DbSession) -> RoomOut:
    room = await session.get(Room, room_id)
    if room is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)
    return await _to_out(session, room)


@router.get("/{room_id}/members", response_model=list[RoomMemberOut])
async def list_room_members(room_id: int, _: CurrentUser, session: DbSession) -> list[RoomMemberOut]:
    rows = (
        await session.execute(
            select(RoomMembership, User.username)
            .join(User, User.id == RoomMembership.user_id)
            .where(RoomMembership.room_id == room_id)
            .order_by(RoomMembership.role.desc(), User.username.asc())
        )
    ).all()
    return [
        RoomMemberOut(user_id=m.user_id, username=username, role=m.role, joined_at=m.joined_at)
        for (m, username) in rows
    ]


@router.post("/{room_id}/join", response_model=RoomMembershipOut)
async def join_room(room_id: int, user: ActiveUser, session: DbSession) -> RoomMembershipOut:
    room = await session.get(Room, room_id)
    if room is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)
    membership = await rooms_service.join_room(session, room, user)
    await manager.broadcast_to_room(
        room.id, WsRoomMemberJoinedEvent(room_id=room.id, user_id=user.id, username=user.username)
    )
    return RoomMembershipOut(
        room_id=room.id, room_name=room.name, role=membership.role,
        is_active=(room.id == user.active_room_id),
    )


@router.post("/{room_id}/leave", status_code=status.HTTP_204_NO_CONTENT)
async def leave_room(room_id: int, user: ActiveUser, session: DbSession) -> None:
    room = await session.get(Room, room_id)
    if room is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)
    deleted = await rooms_service.leave_room(session, room, user)
    if not deleted:
        await manager.broadcast_to_room(
            room.id, WsRoomMemberLeftEvent(room_id=room.id, user_id=user.id, username=user.username)
        )


@router.post("/{room_id}/activate", response_model=RoomMembershipOut)
async def activate_room(room_id: int, user: ActiveUser, session: DbSession) -> RoomMembershipOut:
    room = await session.get(Room, room_id)
    if room is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)
    was_member = (
        await session.execute(
            select(RoomMembership.id).where(
                RoomMembership.room_id == room.id, RoomMembership.user_id == user.id
            )
        )
    ).first() is not None
    membership = await rooms_service.switch_active_room(session, user, room)
    if not was_member:
        await manager.broadcast_to_room(
            room.id, WsRoomMemberJoinedEvent(room_id=room.id, user_id=user.id, username=user.username)
        )
    return RoomMembershipOut(room_id=room.id, room_name=room.name, role=membership.role, is_active=True)


@router.post("/{room_id}/members/{user_id}/kick", status_code=status.HTTP_204_NO_CONTENT)
async def kick_member(
    room_id: int,
    user_id: int,
    actor: ActiveUser,
    session: DbSession,
    _: RoomKickmaster,
) -> None:
    room = await session.get(Room, room_id)
    target = await session.get(User, user_id)
    if room is None or target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)
    await rooms_service.kick(session, room, target, actor)
    await manager.send_to_user(
        target.id,
        WsRoomKickedEvent(
            room_id=room.id,
            room_name=room.name,
            by=actor.username,
            cooldown_seconds=rooms_service.KICK_COOLDOWN_SECONDS,
        ),
    )
    await manager.broadcast_to_room(
        room.id, WsRoomMemberLeftEvent(room_id=room.id, user_id=target.id, username=target.username)
    )


@router.patch("/{room_id}/members/{user_id}", response_model=RoomMembershipOut)
async def set_member_role(
    room_id: int,
    user_id: int,
    body: RoomRoleSetIn,
    session: DbSession,
    _: RoomAdmin,
) -> RoomMembershipOut:
    room = await session.get(Room, room_id)
    target = await session.get(User, user_id)
    if room is None or target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)
    membership = await rooms_service.set_role(session, room, target, body.role)
    return RoomMembershipOut(
        room_id=room.id, room_name=room.name, role=membership.role,
        is_active=(room.id == target.active_room_id),
    )


@router.get("/{room_id}/mute", response_model=GlobalMuteState)
async def get_room_mute(room_id: int, _: CurrentUser) -> GlobalMuteState:
    return room_mute.state(room_id)


@router.post("/{room_id}/mute", response_model=GlobalMuteState)
async def set_room_mute(
    room_id: int,
    body: GlobalMuteSetIn,
    user: ActiveUser,
    session: DbSession,
    _: RoomMutemaster,
) -> GlobalMuteState:
    room = await session.get(Room, room_id)
    if room is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)
    new = await room_mute.set_state(room_id, body.active, user.username, body.duration_minutes)
    await manager.broadcast_to_room(
        room_id,
        WsRoomMuteEvent(
            room_id=room_id, active=new.active, by=new.by, at=new.at, expires_at=new.expires_at
        ),
    )
    return new
