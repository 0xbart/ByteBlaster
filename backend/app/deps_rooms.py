"""Room-scoped authorization.

Room roles are a ranked hierarchy (admin > mutemaster/kickmaster > member),
unlike the independent global role booleans in deps.py, so this is a
dependency *factory* (``require_room_role(min_role)``) rather than a fixed
set of ``Annotated`` aliases — there's no single "RoomAdminUser", only
"admin of room X", and X is only known per-request.
"""
from __future__ import annotations

from typing import Annotated

from fastapi import Depends, HTTPException, status
from sqlalchemy import select

from .deps import ActiveUser, DbSession
from .models import RoomMembership, User

ROOM_ROLE_RANK: dict[str, int] = {"member": 0, "kickmaster": 1, "mutemaster": 2, "admin": 3}


async def get_room_membership(
    room_id: int, user: User, session: DbSession
) -> RoomMembership | None:
    return (
        await session.execute(
            select(RoomMembership).where(
                RoomMembership.room_id == room_id, RoomMembership.user_id == user.id
            )
        )
    ).scalar_one_or_none()


def is_room_privileged(
    user: User, membership: RoomMembership | None, min_role: str
) -> bool:
    """Single source of truth for the superadmin bypass, shared by the
    dependency below and any in-handler checks (e.g. uploader-or-room-admin
    on sound delete) so the bypass can't be forgotten in one of them."""
    if user.is_superadmin:
        return True
    if membership is None:
        return False
    return ROOM_ROLE_RANK[membership.role] >= ROOM_ROLE_RANK[min_role]


def require_room_role(min_role: str):
    async def _check(
        room_id: int,
        user: ActiveUser,
        session: DbSession,
    ) -> RoomMembership | None:
        membership = await get_room_membership(room_id, user, session)
        if not is_room_privileged(user, membership, min_role):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, detail=f"Room {min_role} only."
            )
        return membership

    return _check


RoomAdmin = Annotated[RoomMembership | None, Depends(require_room_role("admin"))]
RoomMutemaster = Annotated[RoomMembership | None, Depends(require_room_role("mutemaster"))]
RoomKickmaster = Annotated[RoomMembership | None, Depends(require_room_role("kickmaster"))]
