"""Personal mutes: the caller's own "don't play sounds from this user" list.

Modelled as a /me sub-collection rather than an action on the target (unlike
ban): a personal mute is a preference belonging to the caller, grants nothing,
and is invisible to the muted user. PUT is idempotent — re-picking a preset just
resets the timer — so unmute is a plain DELETE with no `active` flag.
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, HTTPException, status
from sqlalchemy.dialects.postgresql import insert as pg_insert

from ..deps import CurrentUser, DbSession
from ..models import User, UserMute
from ..schemas import UserMuteIn, UserMuteOut
from ..services import personal_mute

router = APIRouter(prefix="/me/mutes", tags=["mutes"])


@router.get("", response_model=list[UserMuteOut])
async def list_my_mutes(user: CurrentUser, session: DbSession) -> list[UserMuteOut]:
    return await personal_mute.list_for(session, user.id)


@router.put("/{user_id}", response_model=UserMuteOut)
async def mute_user(
    user_id: int,
    body: UserMuteIn,
    user: CurrentUser,
    session: DbSession,
) -> UserMuteOut:
    if user_id == user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You cannot mute yourself.",
        )
    target = await session.get(User, user_id)
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)
    # No superadmin exemption: a personal mute is not a punishment and is
    # invisible to the target, so nobody needs protection from it.

    expires_at = datetime.now(tz=UTC) + timedelta(minutes=body.duration_minutes)
    await session.execute(
        pg_insert(UserMute)
        .values(muter_user_id=user.id, muted_user_id=user_id, expires_at=expires_at)
        .on_conflict_do_update(
            index_elements=["muter_user_id", "muted_user_id"],
            set_={"expires_at": expires_at},
        )
    )
    await session.commit()
    from ..services import badges
    await badges.award_one_shot(session, user, "silence_please")
    personal_mute.schedule(user.id, user_id, expires_at)
    # Fans out to every tab the caller has open.
    await personal_mute.push_to_user(user.id)
    return UserMuteOut(
        muted_user_id=user_id,
        username=target.username,
        expires_at=expires_at,
    )


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def unmute_user(user_id: int, user: CurrentUser, session: DbSession) -> None:
    await personal_mute.clear_for_pair(session, user.id, user_id)
    await personal_mute.push_to_user(user.id)
