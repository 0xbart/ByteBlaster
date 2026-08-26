from __future__ import annotations

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from ..deps import ActiveUser, CurrentUser, DbSession
from ..deps_rooms import get_room_membership, is_room_privileged
from ..models import Tag, sound_tags
from ..schemas import TagOut, WsTagRemovedEvent, WsTagRenamedEvent
from ..services.rooms import resolve_active_room
from ..ws.manager import manager


class TagPatchIn(BaseModel):
    name: str = Field(min_length=1, max_length=32, pattern=r"^[a-z0-9_\- ]+$")

router = APIRouter(prefix="/tags", tags=["tags"])


@router.get("", response_model=list[TagOut])
async def list_tags(
    user: CurrentUser, session: DbSession, room_id: int | None = None
) -> list[TagOut]:
    target_room_id = room_id if room_id is not None else (await resolve_active_room(session, user)).id
    # LEFT JOIN sound_tags so orphan tags (count=0) still appear.
    stmt = (
        select(Tag, func.count(sound_tags.c.sound_id).label("sound_count"))
        .outerjoin(sound_tags, sound_tags.c.tag_id == Tag.id)
        .where(Tag.room_id == target_room_id)
        .group_by(Tag.id)
        .order_by(Tag.name.asc())
    )
    rows = (await session.execute(stmt)).all()
    return [
        TagOut(id=t.id, room_id=t.room_id, name=t.name, created_at=t.created_at, sound_count=cnt)
        for (t, cnt) in rows
    ]


async def _require_room_admin(session: DbSession, user: ActiveUser, tag: Tag) -> None:
    membership = await get_room_membership(tag.room_id, user, session)
    if not is_room_privileged(user, membership, "admin"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Room admin only.")


@router.patch("/{tag_id}", response_model=TagOut)
async def rename_tag(
    tag_id: int,
    body: TagPatchIn,
    user: ActiveUser,
    session: DbSession,
) -> TagOut:
    tag = await session.get(Tag, tag_id)
    if tag is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)
    await _require_room_admin(session, user, tag)
    new_name = body.name.strip().lower()
    if new_name == tag.name:
        count_stmt = select(func.count(sound_tags.c.sound_id)).where(sound_tags.c.tag_id == tag.id)
        cnt = (await session.execute(count_stmt)).scalar_one()
        return TagOut(id=tag.id, room_id=tag.room_id, name=tag.name, created_at=tag.created_at, sound_count=cnt)
    old_name = tag.name
    tag.name = new_name
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Tag '{new_name}' already exists in this room.",
        ) from None
    await session.refresh(tag)
    count_stmt = select(func.count(sound_tags.c.sound_id)).where(sound_tags.c.tag_id == tag.id)
    cnt = (await session.execute(count_stmt)).scalar_one()
    await manager.broadcast_to_room(
        tag.room_id,
        WsTagRenamedEvent(id=tag.id, room_id=tag.room_id, old_name=old_name, new_name=tag.name),
    )
    return TagOut(id=tag.id, room_id=tag.room_id, name=tag.name, created_at=tag.created_at, sound_count=cnt)


@router.delete("/{tag_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_tag(tag_id: int, user: ActiveUser, session: DbSession) -> None:
    tag = await session.get(Tag, tag_id)
    if tag is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)
    await _require_room_admin(session, user, tag)
    name = tag.name
    room_id = tag.room_id
    await session.delete(tag)
    await session.commit()
    # Inform other clients so they can strip the tag chip from cached sounds
    # without a full /sounds refetch.
    await manager.broadcast_to_room(room_id, WsTagRemovedEvent(room_id=room_id, name=name))
