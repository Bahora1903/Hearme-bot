"""Dataclass models representing database rows."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone


@dataclass(slots=True)
class UserRecord:
    user_id: int
    username: str | None
    full_name: str
    language_code: str | None
    created_at: str
    last_active_at: str


@dataclass(slots=True)
class UserSettings:
    user_id: int
    language: str = "ru"
    video_quality: str = "best"
    auto_audio: bool = False
    notifications_enabled: bool = True


@dataclass(slots=True)
class Subscription:
    user_id: int
    plan: str = "free"
    expires_at: str | None = None
    updated_at: str = ""

    @property
    def is_plus(self) -> bool:
        """Return True if user has an active Plus subscription."""
        if self.plan != "plus" or not self.expires_at:
            return False
        try:
            expiry = datetime.fromisoformat(self.expires_at)
            if expiry.tzinfo is None:
                expiry = expiry.replace(tzinfo=timezone.utc)
            return expiry > datetime.now(timezone.utc)
        except ValueError:
            return False


@dataclass(slots=True)
class GiftRecord:
    id: int
    token: str
    from_user_id: int
    to_user_id: int | None
    to_username: str | None
    plan: str
    days: int
    status: str
    created_at: str
    activated_at: str | None


@dataclass(slots=True)
class AudioPlaylistItem:
    id: int
    user_id: int
    track_key: str
    title: str
    artist: str
    duration: int | None
    file_id: str | None
    source_url: str | None
    lyrics_cached: str | None
    created_at: str


@dataclass(slots=True)
class VideoPlaylistItem:
    id: int
    user_id: int
    platform: str
    title: str
    source_url: str
    file_id: str | None
    media_type: str
    created_at: str


@dataclass(slots=True)
class MediaCacheItem:
    cache_key: str
    platform: str
    url: str
    quality: str
    file_id: str
    media_type: str
    title: str
    created_at: str


@dataclass(slots=True)
class DailyUsage:
    user_id: int
    usage_date: str
    downloads_count: int = 0
    shazam_count: int = 0


@dataclass(slots=True)
class GroupSettings:
    chat_id: int
    auto_download: bool = True
    auto_shazam: bool = False
    language: str = "ru"
    updated_at: str = ""
