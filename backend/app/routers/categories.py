from __future__ import annotations

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from ..deps import ActiveUser, CurrentUser, DbSession
from ..deps_rooms import get_room_membership, is_room_privileged
from ..models import Category, Sound
from ..schemas import CategoryIn, CategoryOut, WsCategoryRenamedEvent
from ..services.rooms import resolve_active_room
from ..ws.manager import manager

router = APIRouter(prefix="/categories", tags=["categories"])


@router.get("", response_model=list[CategoryOut])
async def list_categories(
    user: CurrentUser, session: DbSession, room_id: int | None = None
) -> list[CategoryOut]:
    target_room_id = room_id if room_id is not None else (await resolve_active_room(session, user)).id
    # LEFT JOIN sounds so empty categories still appear with count 0.
    stmt = (
        select(Category, func.count(Sound.id).label("sound_count"))
        .outerjoin(Sound, Sound.category_id == Category.id)
        .where(Category.room_id == target_room_id)
        .group_by(Category.id)
        .order_by(Category.name.asc())
    )
    rows = (await session.execute(stmt)).all()
    return [
        CategoryOut(id=c.id, room_id=c.room_id, name=c.name, created_at=c.created_at, sound_count=cnt)
        for (c, cnt) in rows
    ]


async def _require_room_admin(session: DbSession, user: ActiveUser, category: Category) -> None:
    membership = await get_room_membership(category.room_id, user, session)
    if not is_room_privileged(user, membership, "admin"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Room admin only.")


@router.post("", response_model=CategoryOut, status_code=status.HTTP_201_CREATED)
async def create_category(
    body: CategoryIn, user: ActiveUser, session: DbSession
) -> CategoryOut:
    room = await resolve_active_room(session, user)
    membership = await get_room_membership(room.id, user, session)
    if not is_room_privileged(user, membership, "admin"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Room admin only.")
    name = body.name.strip()
    cat = Category(room_id=room.id, name=name)
    session.add(cat)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Category '{name}' already exists in this room.",
        ) from None
    await session.refresh(cat)
    return CategoryOut(id=cat.id, room_id=cat.room_id, name=cat.name, created_at=cat.created_at, sound_count=0)


@router.patch("/{category_id}", response_model=CategoryOut)
async def rename_category(
    category_id: int,
    body: CategoryIn,
    user: ActiveUser,
    session: DbSession,
) -> CategoryOut:
    cat = await session.get(Category, category_id)
    if cat is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)
    await _require_room_admin(session, user, cat)
    new_name = body.name.strip()
    if new_name == cat.name:
        # No-op rename — return current sound count.
        count_stmt = select(func.count(Sound.id)).where(Sound.category_id == cat.id)
        cnt = (await session.execute(count_stmt)).scalar_one()
        return CategoryOut(id=cat.id, room_id=cat.room_id, name=cat.name, created_at=cat.created_at, sound_count=cnt)
    cat.name = new_name
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Category '{new_name}' already exists in this room.",
        ) from None
    await session.refresh(cat)
    count_stmt = select(func.count(Sound.id)).where(Sound.category_id == cat.id)
    cnt = (await session.execute(count_stmt)).scalar_one()
    await manager.broadcast_to_room(
        cat.room_id, WsCategoryRenamedEvent(id=cat.id, room_id=cat.room_id, new_name=cat.name)
    )
    return CategoryOut(id=cat.id, room_id=cat.room_id, name=cat.name, created_at=cat.created_at, sound_count=cnt)


@router.delete("/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_category(
    category_id: int, user: ActiveUser, session: DbSession
) -> None:
    cat = await session.get(Category, category_id)
    if cat is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)
    await _require_room_admin(session, user, cat)
    await session.delete(cat)
    await session.commit()
