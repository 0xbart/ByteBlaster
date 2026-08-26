from __future__ import annotations

from datetime import datetime

from sqlalchemy import BigInteger, Boolean, CheckConstraint, Column, DateTime, ForeignKey, Index, Integer, String, Table, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import INET
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


sound_tags = Table(
    "sound_tags",
    Base.metadata,
    Column("sound_id", Integer, ForeignKey("sounds.id", ondelete="CASCADE"), primary_key=True),
    Column("tag_id", Integer, ForeignKey("tags.id", ondelete="CASCADE"), primary_key=True),
    Index("ix_sound_tags_tag_id", "tag_id"),
)


sound_favorites = Table(
    "sound_favorites",
    Base.metadata,
    Column("user_id", Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    Column("sound_id", Integer, ForeignKey("sounds.id", ondelete="CASCADE"), primary_key=True),
    Column(
        "created_at",
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    ),
    Index("ix_sound_favorites_user", "user_id"),
)


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        # Case-insensitive uniqueness: "Alice" and "alice" cannot coexist.
        Index("uq_users_username_lower", text("lower(username)"), unique=True),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    ip: Mapped[str] = mapped_column(INET, unique=True, nullable=False)
    is_admin: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    is_superadmin: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    is_mutemaster: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    is_banmaster: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    is_banned: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    # NULL while banned = indefinite ban; otherwise the ban auto-expires at this time.
    ban_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # The room whose board/uploads/plays this user currently targets. NULL (room
    # deleted out from under them) is treated as "fall back to General" at every
    # read site — see services/rooms.py:resolve_active_room.
    active_room_id: Mapped[int | None] = mapped_column(
        ForeignKey("rooms.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    sounds: Mapped[list["Sound"]] = relationship(back_populates="uploader")
    plays: Mapped[list["Play"]] = relationship(back_populates="user")
    badges: Mapped[list["UserBadge"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )


class Room(Base):
    """A joinable space with its own sounds/categories/tags and roles.

    ``is_default`` marks the one "General" room every user always belongs to
    (created by the 0016 migration) — it can never be left or deleted, which
    guarantees every user always has somewhere to be.
    """

    __tablename__ = "rooms"
    __table_args__ = (
        Index("uq_rooms_name_lower", text("lower(name)"), unique=True),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(20), nullable=False)
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    # SET NULL, not CASCADE: a room outlives its creator's account.
    created_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    memberships: Mapped[list["RoomMembership"]] = relationship(
        back_populates="room", cascade="all, delete-orphan"
    )


class RoomMembership(Base):
    """One user's join + role in one room. Existing = "joined/subscribed".

    ``role`` is a ranked hierarchy (admin > mutemaster/kickmaster > member),
    unlike the independent global role booleans on ``User`` — see
    deps_rooms.ROOM_ROLE_RANK for the comparison this enables.
    """

    __tablename__ = "room_memberships"
    __table_args__ = (
        UniqueConstraint("room_id", "user_id", name="uq_room_membership"),
        Index("ix_room_memberships_user", "user_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False, default="member", server_default="member")
    joined_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    room: Mapped[Room] = relationship(back_populates="memberships")
    user: Mapped[User] = relationship()


class Category(Base):
    __tablename__ = "categories"
    __table_args__ = (
        UniqueConstraint("room_id", "name", name="uq_categories_room_name"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    sounds: Mapped[list["Sound"]] = relationship(back_populates="category")


class Sound(Base):
    __tablename__ = "sounds"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    original_filename: Mapped[str | None] = mapped_column(String(255))
    file_path: Mapped[str] = mapped_column(String(512), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(64), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    uploaded_by_user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    category_id: Mapped[int | None] = mapped_column(
        ForeignKey("categories.id", ondelete="SET NULL"), nullable=True
    )
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    uploader: Mapped[User] = relationship(back_populates="sounds")
    category: Mapped[Category | None] = relationship(back_populates="sounds")
    tags: Mapped[list["Tag"]] = relationship(secondary=sound_tags, back_populates="sounds")
    plays: Mapped[list["Play"]] = relationship(back_populates="sound", cascade="all, delete-orphan")

    __table_args__ = (
        Index("ix_sounds_created_at_desc", created_at.desc()),
        Index("ix_sounds_room_id", "room_id"),
    )


class EventSound(Base):
    """Maps a system event (e.g. ``user_banned``, ``badge_earned``) to a Sound.

    One row per event type. ``sound_id = NULL`` means the event is unset (no
    sound plays). ``ondelete=SET NULL`` clears the mapping if the sound is
    deleted. Superadmin-only writes; enforced in the router.
    """

    __tablename__ = "event_sounds"

    event_type: Mapped[str] = mapped_column(String(40), primary_key=True)
    sound_id: Mapped[int | None] = mapped_column(
        ForeignKey("sounds.id", ondelete="SET NULL"), nullable=True
    )

    sound: Mapped[Sound | None] = relationship()


class Tag(Base):
    __tablename__ = "tags"
    __table_args__ = (
        UniqueConstraint("room_id", "name", name="uq_tags_room_name"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(32), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    sounds: Mapped[list[Sound]] = relationship(secondary=sound_tags, back_populates="tags")


class Play(Base):
    __tablename__ = "plays"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    sound_id: Mapped[int] = mapped_column(
        ForeignKey("sounds.id", ondelete="CASCADE"), nullable=False
    )
    # Denormalized copy of sound.room_id at play-time: a sound never changes
    # room, but the uploader can delete their own sound (cascading its plays)
    # independent of admin action, so room-scoped activity queries/broadcasts
    # need a plain indexed column rather than a join through sounds.
    room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False)
    played_by_user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    played_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    sound: Mapped[Sound] = relationship(back_populates="plays")
    user: Mapped[User] = relationship(back_populates="plays")

    __table_args__ = (
        Index("ix_plays_played_at_desc", played_at.desc()),
        Index("ix_plays_sound_id", sound_id),
        Index("ix_plays_room_id", "room_id"),
    )


class UserBadge(Base):
    """One earned badge (or badge tier) for a user.

    ``tier`` is 0 for one-shot / secret badges and the 1-based tier index for
    tiered milestone badges. Uniqueness on (user, key, tier) makes awarding
    idempotent — re-evaluating never inserts a duplicate.
    """

    __tablename__ = "user_badges"
    __table_args__ = (
        UniqueConstraint("user_id", "badge_key", "tier", name="uq_user_badge"),
        Index("ix_user_badges_user", "user_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    badge_key: Mapped[str] = mapped_column(String(64), nullable=False)
    tier: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    earned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    user: Mapped[User] = relationship(back_populates="badges")


class UserMute(Base):
    """One personal, time-limited mute: ``muter`` stops HEARING ``muted``.

    Purely per-viewer: no broadcast, no feed entry, and the muted user is never
    told. A row's existence IS the state — unlike a ban there is no indefinite
    mode, so ``expires_at`` is NOT NULL and unmute is a plain row delete.
    """

    __tablename__ = "user_mutes"
    __table_args__ = (
        UniqueConstraint("muter_user_id", "muted_user_id", name="uq_user_mute"),
        Index("ix_user_mutes_muter", "muter_user_id"),
        CheckConstraint("muter_user_id <> muted_user_id", name="ck_user_mutes_not_self"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    muter_user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    muted_user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class UserCounter(Base):
    """Persistent per-user tallies for signals that aren't stored elsewhere.

    Votes are ephemeral/in-memory (see services/votes.py), so tiered vote
    badges need a durable count. One row per user, upsert-incremented.
    """

    __tablename__ = "user_counters"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    votes_cast: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    upvotes_received: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    # New-tag introductions and sound edits: durable tallies for tiered badges.
    tags_created: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    sounds_edited: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    # Bitmasks of distinct sources imported / skins used (for grouped one-shots).
    # sources: youtube=1, myinstants=2, local=4 (all=7).
    # skins: default=1, cyber=2, pink=4, government=8, money=16,
    # blazecore=32 (all=63).
    sources_mask: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    skins_mask: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")


class BadgeState(Base):
    """Single-row table holding the badge epoch.

    Milestone counts only consider events at/after ``epoch`` so pre-existing
    plays/uploads/votes don't retroactively grant badges at launch.
    """

    __tablename__ = "badge_state"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    epoch: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
