from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    ip: str
    is_admin: bool
    is_superadmin: bool
    is_mutemaster: bool = False
    is_banmaster: bool = False
    is_banned: bool = False
    ban_expires_at: datetime | None = None
    created_at: datetime

    @field_validator("ip", mode="before")
    @classmethod
    def _stringify_ip(cls, v: Any) -> Any:
        # SQLAlchemy's INET column hands us an ipaddress.IPv4Address / IPv6Address.
        return str(v) if v is not None else v


class MeOut(BaseModel):
    user: UserOut | None
    needs_claim: bool
    ip: str


class ClaimIn(BaseModel):
    username: str = Field(min_length=2, max_length=64, pattern=r"^[A-Za-z0-9_\- ]+$")

    @field_validator("username")
    @classmethod
    def _normalize_username(cls, v: str) -> str:
        # Collapse surrounding whitespace so " bob" / "bob " / "bob" can't
        # coexist as distinct claims. Pattern re-checks after stripping.
        v = v.strip()
        if len(v) < 2:
            raise ValueError("Username too short after trimming.")
        return v


class UserPatchIn(BaseModel):
    is_admin: bool | None = None
    is_mutemaster: bool | None = None
    is_banmaster: bool | None = None


class UserBanIn(BaseModel):
    active: bool
    # None while active = indefinite ban; otherwise ban expires after this many minutes.
    duration_minutes: int | None = Field(default=None, ge=1, le=60 * 24 * 30)


class UserMuteIn(BaseModel):
    # Required: a personal mute is always timed (no indefinite mode, cf. UserBanIn).
    duration_minutes: int = Field(ge=1, le=60 * 24)


class UserMuteOut(BaseModel):
    muted_user_id: int
    username: str
    expires_at: datetime


class RoomOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    is_default: bool
    member_count: int = 0


class RoomIn(BaseModel):
    name: str = Field(min_length=1, max_length=20)


class RoomMembershipOut(BaseModel):
    room_id: int
    room_name: str
    role: str
    is_active: bool


class RoomRoleSetIn(BaseModel):
    role: Literal["member", "admin", "mutemaster", "kickmaster"]


class RoomMemberOut(BaseModel):
    user_id: int
    username: str
    role: str
    joined_at: datetime


class CategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    room_id: int
    name: str
    created_at: datetime
    sound_count: int = 0


class CategoryIn(BaseModel):
    name: str = Field(min_length=1, max_length=64)


class TagOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    room_id: int
    name: str
    created_at: datetime
    sound_count: int = 0


class SoundOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    room_id: int
    display_name: str
    mime_type: str
    size_bytes: int
    uploaded_by_user_id: int
    uploader_username: str
    category_id: int | None
    category_name: str | None
    tags: list[str]
    created_at: datetime
    url: str
    is_favorite: bool = False
    duration_ms: int | None = None


class EventSoundOut(BaseModel):
    event_type: str
    sound_id: int | None = None
    sound_display_name: str | None = None


class EventSoundSetIn(BaseModel):
    # `null` explicitly unsets the event (no sound plays).
    sound_id: int | None = None


class SoundPatchIn(BaseModel):
    # PATCH semantics via Pydantic's `exclude_unset`: omit a field to leave it
    # unchanged; send `category_id: null` to clear the category;
    # send `tags: []` to clear all tags.
    display_name: str | None = Field(default=None, min_length=1, max_length=120)
    category_id: int | None = None
    tags: list[str] | None = None


class SoundStatOut(BaseModel):
    sound_id: int
    display_name: str
    category_name: str | None
    play_count: int


class UserStatOut(BaseModel):
    user_id: int
    username: str
    play_count: int


class CategoryStatOut(BaseModel):
    category_id: int | None
    category_name: str | None
    play_count: int


class OverviewStatOut(BaseModel):
    total_sounds: int
    total_users: int
    total_plays: int
    plays_day: int
    plays_week: int
    plays_month: int


class MeStatsOut(BaseModel):
    total_plays: int
    plays_day: int
    plays_week: int
    plays_month: int
    favorites_count: int
    sounds_uploaded: int
    member_since: datetime
    top_sounds: list[SoundStatOut]


class ExploreResult(BaseModel):
    title: str
    mp3_url: str


class ExploreSearchOut(BaseModel):
    query: str
    page: int
    results: list[ExploreResult]
    has_more: bool


class LocalSound(BaseModel):
    title: str            # filename without extension
    rel: str              # posix relative path under local_sounds_dir
    url: str              # /api/explore/local/file?rel=<urlencoded rel>
    duration_ms: int | None = None


class LocalCategory(BaseModel):
    name: str             # top-level subfolder, or "Uncategorized" for root files
    sounds: list[LocalSound]


class LocalSoundsOut(BaseModel):
    categories: list[LocalCategory]


class LocalImportIn(BaseModel):
    rel: str = Field(min_length=1, max_length=1024)
    display_name: str = Field(min_length=1, max_length=120)
    category_id: int | None = None
    tags: list[str] = Field(default_factory=list)


class YoutubeFetchIn(BaseModel):
    url: str = Field(min_length=4, max_length=512)


class YoutubeFetchOut(BaseModel):
    title: str
    duration_ms: int
    preview_url: str
    # True when the clip is longer than the direct-save threshold (90 s) and may
    # only be sent to the editor, not added to the soundboard directly.
    editor_only: bool


class TtsVoiceOut(BaseModel):
    id: str
    name: str
    language_code: str
    language_name: str


class TtsVoicesOut(BaseModel):
    voices: list[TtsVoiceOut]
    default_voice: str | None
    # Server-side cap so the client can show a live counter without hardcoding it.
    max_chars: int


class TtsSpeakIn(BaseModel):
    # No max_length here: the cap is env-configurable and enforced in the route
    # against settings.tts_max_chars. This bound is only an abuse guard.
    text: str = Field(min_length=1, max_length=5000)
    voice: str | None = Field(default=None, max_length=120)


class TtsSpeakOut(BaseModel):
    preview_url: str
    duration_ms: int | None
    voice: str


class EditorTrimIn(BaseModel):
    # Provide exactly one source; sound_id reads the file directly from
    # storage (avoids loopback auth round-trip), source_url fetches HTTP.
    sound_id: int | None = None
    source_url: str | None = Field(default=None, min_length=4, max_length=1024)
    start_s: float = Field(ge=0, le=24 * 3600)
    end_s: float = Field(gt=0, le=24 * 3600)
    display_name: str = Field(min_length=1, max_length=120)
    category_id: int | None = None
    tags: list[str] = []


class PlayOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    sound_id: int
    room_id: int
    sound_display_name: str
    played_by_user_id: int
    played_by_username: str
    played_at: datetime


class BadgeDefOut(BaseModel):
    """Catalog entry describing one badge definition."""

    key: str
    name: str
    description: str
    icon: str
    category: str
    secret: bool
    # Milestone thresholds per tier (index 0 = tier 1). None for one-shot badges.
    tiers: list[int] | None = None
    # Username of the first person ever to unlock this badge; None if nobody has.
    first_earner: str | None = None


class UserBadgeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    badge_key: str
    tier: int
    earned_at: datetime
    # True when this user is the earliest earner of this (badge, tier) — worth a
    # bonus point on the leaderboard.
    is_first: bool = False


class MemberOut(BaseModel):
    id: int
    username: str
    is_admin: bool
    is_superadmin: bool
    is_mutemaster: bool
    is_banmaster: bool = False
    created_at: datetime
    badges: list[UserBadgeOut]


class BadgeProgressOut(BaseModel):
    """Own progress for a single badge: which tiers are earned + current count."""

    key: str
    tiers_earned: list[int]
    # Current counter value for count-based badges; None for pure one-shot/secret.
    count: int | None = None


class MeBadgesOut(BaseModel):
    earned: list[UserBadgeOut]
    progress: list[BadgeProgressOut]


class BadgeActionIn(BaseModel):
    """Client-reported action for badges with no server footprint (skin/mute)."""

    action: Literal["skin_used", "mute_used", "hack_used", "secret"]
    # Required only for ``skin_used``; must be one of the known skins.
    skin: Literal["default", "cyber", "pink", "government", "money", "blazecore"] | None = None
    # Required only for ``secret``; whitelist of client-awardable one-shot badges.
    badge: Literal[
        "radio_silence",
        "to_eleven",
        "deep_thought",
        "silent_runner",
        "cheat_code",
        "superhacker",
        "party_animal",
    ] | None = None

    @field_validator("skin")
    @classmethod
    def _skin_required_for_skin_used(cls, v: str | None, info: Any) -> str | None:
        if info.data.get("action") == "skin_used" and v is None:
            raise ValueError("skin is required for action 'skin_used'.")
        return v

    @field_validator("badge")
    @classmethod
    def _badge_required_for_secret(cls, v: str | None, info: Any) -> str | None:
        if info.data.get("action") == "secret" and v is None:
            raise ValueError("badge is required for action 'secret'.")
        return v


# WebSocket events (documented; not part of OpenAPI)

class WsBadgeEarnedEvent(BaseModel):
    type: Literal["badge_earned"] = "badge_earned"
    user_id: int
    username: str
    badge_key: str
    badge_name: str
    tier: int  # 0 for one-shot / secret badges
    icon: str
    secret: bool = False
    at: datetime


class WsPlayEvent(BaseModel):
    type: Literal["play"] = "play"
    play_id: int
    sound_id: int
    room_id: int
    play_count: int
    sound_url: str
    display_name: str
    by: str
    # Actor id: lets a client skip the audio if it has personally muted the player
    # (the event itself is still delivered so the activity feed stays complete).
    by_user_id: int
    at: datetime


class WsEventSoundEvent(BaseModel):
    # Configurable per-event sound. Clients just play `sound_url` — no history,
    # vote popup, or Play row (unlike WsPlayEvent).
    type: Literal["event_sound"] = "event_sound"
    event_type: str
    sound_url: str
    # The user the event is about, when there is one (user_online/user_offline).
    # None for events with no personal actor (badge_earned, user_banned/unbanned),
    # which are therefore never suppressed by a personal mute.
    actor_user_id: int | None = None
    at: datetime


class WsTtsEvent(BaseModel):
    # One-shot generated speech: no Sound row, no play row, no vote popup. The
    # preview file behind sound_url is temporary (TTL-cleaned) unless the author
    # saves it to the board afterwards.
    type: Literal["tts"] = "tts"
    room_id: int
    sound_url: str
    text: str
    voice: str
    by: str
    # Actor id: lets a client skip the audio if it has personally muted the speaker.
    by_user_id: int
    at: datetime


class WsVoteIn(BaseModel):
    """Client → server: react to a recent play."""

    type: Literal["vote"]
    play_id: int
    direction: Literal["up", "down"]


class VoteVoter(BaseModel):
    username: str
    direction: Literal["up", "down"]


class WsVoteEvent(BaseModel):
    type: Literal["vote"] = "vote"
    play_id: int
    room_id: int
    by: str  # who just voted (drives the floating glyph)
    direction: Literal["up", "down"]
    up: int
    down: int
    voters: list[VoteVoter]  # full current tally (feed tooltip + popup)
    at: datetime


class WsSoundAddedEvent(BaseModel):
    type: Literal["sound_added"] = "sound_added"
    sound: SoundOut
    by: str


class WsSoundUpdatedEvent(BaseModel):
    type: Literal["sound_updated"] = "sound_updated"
    sound: SoundOut
    by: str


class WsSoundRemovedEvent(BaseModel):
    type: Literal["sound_removed"] = "sound_removed"
    sound_id: int
    room_id: int
    display_name: str
    by: str


class WsTagRemovedEvent(BaseModel):
    type: Literal["tag_removed"] = "tag_removed"
    room_id: int
    name: str


class WsTagRenamedEvent(BaseModel):
    type: Literal["tag_renamed"] = "tag_renamed"
    id: int
    room_id: int
    old_name: str
    new_name: str


class WsCategoryRenamedEvent(BaseModel):
    type: Literal["category_renamed"] = "category_renamed"
    id: int
    room_id: int
    new_name: str


class PresenceUser(BaseModel):
    id: int
    username: str
    ip: str
    is_admin: bool = False
    is_superadmin: bool = False
    is_banned: bool = False
    volume: int = 100

    @field_validator("ip", mode="before")
    @classmethod
    def _stringify_ip(cls, v: Any) -> Any:
        return str(v) if v is not None else v


class WsPresenceEvent(BaseModel):
    type: Literal["presence"] = "presence"
    users: list[PresenceUser]


class WsPersonalMutesEvent(BaseModel):
    """The recipient's own personal mute list — sent only to that user's sockets.

    Full snapshot, not a delta (mirrors WsPresenceEvent): the server is the
    source of truth and the client overwrites, so a missed event self-heals on
    the next push or reconnect.
    """

    type: Literal["personal_mutes"] = "personal_mutes"
    mutes: list[UserMuteOut]


class GlobalMuteState(BaseModel):
    active: bool
    by: str | None = None
    at: datetime | None = None
    expires_at: datetime | None = None


class GlobalMuteSetIn(BaseModel):
    active: bool
    # null = forever; otherwise minutes until auto-unmute.
    duration_minutes: int | None = None


class WsGlobalMuteEvent(BaseModel):
    type: Literal["global_mute"] = "global_mute"
    active: bool
    by: str | None = None
    at: datetime | None = None
    expires_at: datetime | None = None


class WsStopAllEvent(BaseModel):
    type: Literal["stop_all"] = "stop_all"
    by: str


class WsRoomMuteEvent(BaseModel):
    """Room-scoped analogue of WsGlobalMuteEvent. Global mute always overrides
    this; a room-muted room whose global mute is also active stays silent
    regardless of this event's `active` value."""

    type: Literal["room_mute"] = "room_mute"
    room_id: int
    active: bool
    by: str | None = None
    at: datetime | None = None
    expires_at: datetime | None = None


class WsRoomKickedEvent(BaseModel):
    """Targeted (send_to_user) — tells the kicked user's own client to drop
    the room from its list and fall back to General if it was active."""

    type: Literal["room_kicked"] = "room_kicked"
    room_id: int
    room_name: str
    by: str
    cooldown_seconds: int


class WsRoomMemberJoinedEvent(BaseModel):
    type: Literal["room_member_joined"] = "room_member_joined"
    room_id: int
    user_id: int
    username: str


class WsRoomMemberLeftEvent(BaseModel):
    """Broadcast to the room's remaining members on a normal leave OR a kick
    (kick additionally sends WsRoomKickedEvent to the target directly)."""

    type: Literal["room_member_left"] = "room_member_left"
    room_id: int
    user_id: int
    username: str


class WsRateLimitEvent(BaseModel):
    """Server→client: a single user's action was throttled (e.g. vote spam)."""

    type: Literal["rate_limit"] = "rate_limit"
    scope: str
    retry_in: int


class WsBannedEvent(BaseModel):
    """Server→client: broadcast to all. The targeted user disables their UI;
    everyone logs it in their activity feed."""

    type: Literal["banned"] = "banned"
    user_id: int
    username: str
    active: bool
    expires_at: datetime | None = None
    # None while active = indefinite ban; otherwise the chosen ban length.
    duration_minutes: int | None = None
    # None = automatic (timed) unban; otherwise the admin who toggled it.
    by: str | None = None


# Theme override pushed by a superadmin to a single target user. mode = Bulma
# light/dark; skin = standalone look layered on top (see frontend theme store).
ThemeMode = Literal["light", "dark"]
ThemeSkin = Literal["default", "cyber", "pink", "government", "money", "blazecore"]


class WsSetThemeIn(BaseModel):
    """Client→server message: a superadmin sets another user's active theme."""

    type: Literal["set_theme"]
    target_user_id: int
    mode: ThemeMode
    skin: ThemeSkin


class WsThemeSetEvent(BaseModel):
    """Server→client: applied only to the targeted user's sockets."""

    type: Literal["theme_set"] = "theme_set"
    mode: ThemeMode
    skin: ThemeSkin
    by: str
