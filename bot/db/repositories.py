"""Async repository layer for all database operations."""

from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone

from bot.db.database import Database
from bot.db.models import (
    AudioPlaylistItem,
    DailyUsage,
    GiftRecord,
    GroupSettings,
    MediaCacheItem,
    Subscription,
    UserRecord,
    UserSettings,
    VideoPlaylistItem,
)

SUPPORTED_LANGS = {"ru", "uz", "en"}


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _utc_iso() -> str:
    return _utc_now().isoformat()


def _today_str() -> str:
    return _utc_now().date().isoformat()


class DatabaseRepository:
    """Data access layer encapsulating SQL queries over aiosqlite."""

    def __init__(self, db: Database) -> None:
        self._db = db

    async def upsert_user(
        self,
        user_id: int,
        username: str | None,
        full_name: str,
        language_code: str | None,
    ) -> tuple[UserRecord, UserSettings]:
        """Insert or update a Telegram user and ensure default settings/subscription exist."""
        now = _utc_iso()
        clean_username = username.lower().lstrip("@") if username else None
        default_lang = language_code[:2].lower() if language_code else "ru"
        if default_lang not in SUPPORTED_LANGS:
            default_lang = "ru"

        conn = self._db.conn
        await conn.execute(
            """
            INSERT INTO users (user_id, username, full_name, language_code, created_at, last_active_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                username = excluded.username,
                full_name = excluded.full_name,
                language_code = excluded.language_code,
                last_active_at = excluded.last_active_at
            """,
            (user_id, clean_username, full_name, language_code, now, now),
        )
        await conn.execute(
            """
            INSERT OR IGNORE INTO user_settings (user_id, language, video_quality, auto_audio, notifications_enabled)
            VALUES (?, ?, 'best', 0, 1)
            """,
            (user_id, default_lang),
        )
        await conn.execute(
            """
            INSERT OR IGNORE INTO subscriptions (user_id, plan, expires_at, updated_at)
            VALUES (?, 'free', NULL, ?)
            """,
            (user_id, now),
        )
        await conn.commit()

        user = await self.get_user(user_id)
        settings = await self.get_user_settings(user_id)
        assert user is not None
        return user, settings

    async def get_user(self, user_id: int) -> UserRecord | None:
        async with self._db.conn.execute(
            "SELECT * FROM users WHERE user_id = ?", (user_id,)
        ) as cur:
            row = await cur.fetchone()
        if row is None:
            return None
        return UserRecord(
            user_id=row["user_id"],
            username=row["username"],
            full_name=row["full_name"],
            language_code=row["language_code"],
            created_at=row["created_at"],
            last_active_at=row["last_active_at"],
        )

    async def get_user_by_username(self, username: str) -> UserRecord | None:
        clean = username.lower().lstrip("@")
        async with self._db.conn.execute(
            "SELECT * FROM users WHERE username = ?", (clean,)
        ) as cur:
            row = await cur.fetchone()
        if row is None:
            return None
        return UserRecord(
            user_id=row["user_id"],
            username=row["username"],
            full_name=row["full_name"],
            language_code=row["language_code"],
            created_at=row["created_at"],
            last_active_at=row["last_active_at"],
        )

    async def get_user_settings(self, user_id: int) -> UserSettings:
        async with self._db.conn.execute(
            "SELECT * FROM user_settings WHERE user_id = ?", (user_id,)
        ) as cur:
            row = await cur.fetchone()
        if row is None:
            return UserSettings(user_id=user_id)
        return UserSettings(
            user_id=row["user_id"],
            language=row["language"],
            video_quality=row["video_quality"],
            auto_audio=bool(row["auto_audio"]),
            notifications_enabled=bool(row["notifications_enabled"]),
        )

    async def update_user_settings(
        self,
        user_id: int,
        *,
        language: str | None = None,
        video_quality: str | None = None,
        auto_audio: bool | None = None,
        notifications_enabled: bool | None = None,
    ) -> UserSettings:
        current = await self.get_user_settings(user_id)
        new_lang = language if language in SUPPORTED_LANGS else current.language
        new_quality = video_quality if video_quality is not None else current.video_quality
        new_auto_audio = current.auto_audio if auto_audio is None else auto_audio
        new_notif = (
            current.notifications_enabled
            if notifications_enabled is None
            else notifications_enabled
        )

        await self._db.conn.execute(
            """
            INSERT INTO user_settings (user_id, language, video_quality, auto_audio, notifications_enabled)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                language = excluded.language,
                video_quality = excluded.video_quality,
                auto_audio = excluded.auto_audio,
                notifications_enabled = excluded.notifications_enabled
            """,
            (user_id, new_lang, new_quality, int(new_auto_audio), int(new_notif)),
        )
        await self._db.conn.commit()
        return await self.get_user_settings(user_id)

    async def get_subscription(self, user_id: int) -> Subscription:
        async with self._db.conn.execute(
            "SELECT * FROM subscriptions WHERE user_id = ?", (user_id,)
        ) as cur:
            row = await cur.fetchone()
        if row is None:
            return Subscription(user_id=user_id)
        return Subscription(
            user_id=row["user_id"],
            plan=row["plan"],
            expires_at=row["expires_at"],
            updated_at=row["updated_at"],
        )

    async def activate_plus(self, user_id: int, days: int) -> Subscription:
        """Activate or extend Plus subscription by the given number of days."""
        current = await self.get_subscription(user_id)
        now = _utc_now()
        base = now
        if current.is_plus and current.expires_at:
            existing = datetime.fromisoformat(current.expires_at)
            if existing.tzinfo is None:
                existing = existing.replace(tzinfo=timezone.utc)
            if existing > now:
                base = existing

        new_expiry = (base + timedelta(days=days)).isoformat()
        now_iso = now.isoformat()
        await self._db.conn.execute(
            """
            INSERT INTO subscriptions (user_id, plan, expires_at, updated_at)
            VALUES (?, 'plus', ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                plan = 'plus',
                expires_at = excluded.expires_at,
                updated_at = excluded.updated_at
            """,
            (user_id, new_expiry, now_iso),
        )
        await self._db.conn.commit()
        return await self.get_subscription(user_id)

    async def create_gift(
        self,
        from_user_id: int,
        days: int,
        *,
        to_user_id: int | None = None,
        to_username: str | None = None,
        activate_immediately: bool = False,
    ) -> GiftRecord:
        """Create a gift record and optionally activate it immediately for known recipient."""
        token = secrets.token_urlsafe(12)
        now = _utc_iso()
        clean_username = to_username.lower().lstrip("@") if to_username else None
        status = "pending"
        activated_at = None

        if activate_immediately and to_user_id is not None:
            await self.activate_plus(to_user_id, days)
            status = "activated"
            activated_at = now

        cur = await self._db.conn.execute(
            """
            INSERT INTO gifts (token, from_user_id, to_user_id, to_username, plan, days, status, created_at, activated_at)
            VALUES (?, ?, ?, ?, 'plus', ?, ?, ?, ?)
            """,
            (token, from_user_id, to_user_id, clean_username, days, status, now, activated_at),
        )
        await self._db.conn.commit()
        gift_id = cur.lastrowid
        assert gift_id is not None
        gift = await self.get_gift_by_token(token)
        assert gift is not None
        return gift

    async def get_gift_by_token(self, token: str) -> GiftRecord | None:
        async with self._db.conn.execute(
            "SELECT * FROM gifts WHERE token = ?", (token,)
        ) as cur:
            row = await cur.fetchone()
        if row is None:
            return None
        return GiftRecord(
            id=row["id"],
            token=row["token"],
            from_user_id=row["from_user_id"],
            to_user_id=row["to_user_id"],
            to_username=row["to_username"],
            plan=row["plan"],
            days=row["days"],
            status=row["status"],
            created_at=row["created_at"],
            activated_at=row["activated_at"],
        )

    async def claim_gift(self, token: str, user_id: int) -> tuple[bool, GiftRecord | None]:
        """Atomically claim a pending gift token and grant Plus days to user_id."""
        now = _utc_iso()
        cur = await self._db.conn.execute(
            """
            UPDATE gifts
            SET status = 'activated', to_user_id = ?, activated_at = ?
            WHERE token = ? AND status = 'pending'
            """,
            (user_id, now, token),
        )
        if cur.rowcount == 0:
            await self._db.conn.commit()
            return False, await self.get_gift_by_token(token)

        await self._db.conn.commit()
        gift = await self.get_gift_by_token(token)
        if gift is None:
            return False, None
        await self.activate_plus(user_id, gift.days)
        return True, gift

    async def add_audio_track(
        self,
        user_id: int,
        track_key: str,
        title: str,
        artist: str,
        *,
        duration: int | None = None,
        file_id: str | None = None,
        source_url: str | None = None,
        lyrics_cached: str | None = None,
    ) -> AudioPlaylistItem:
        now = _utc_iso()
        await self._db.conn.execute(
            """
            INSERT INTO audio_playlist (user_id, track_key, title, artist, duration, file_id, source_url, lyrics_cached, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id, track_key) DO UPDATE SET
                file_id = COALESCE(excluded.file_id, audio_playlist.file_id),
                source_url = COALESCE(excluded.source_url, audio_playlist.source_url),
                lyrics_cached = COALESCE(excluded.lyrics_cached, audio_playlist.lyrics_cached)
            """,
            (user_id, track_key, title, artist, duration, file_id, source_url, lyrics_cached, now),
        )
        await self._db.conn.commit()
        async with self._db.conn.execute(
            "SELECT * FROM audio_playlist WHERE user_id = ? AND track_key = ?",
            (user_id, track_key),
        ) as cur:
            row = await cur.fetchone()
        assert row is not None
        return self._row_to_audio_item(row)

    async def list_audio_playlist(
        self, user_id: int, limit: int = 8, offset: int = 0
    ) -> list[AudioPlaylistItem]:
        async with self._db.conn.execute(
            """
            SELECT * FROM audio_playlist
            WHERE user_id = ?
            ORDER BY id DESC
            LIMIT ? OFFSET ?
            """,
            (user_id, limit, offset),
        ) as cur:
            rows = await cur.fetchall()
        return [self._row_to_audio_item(r) for r in rows]

    async def count_audio_playlist(self, user_id: int) -> int:
        async with self._db.conn.execute(
            "SELECT COUNT(*) AS cnt FROM audio_playlist WHERE user_id = ?", (user_id,)
        ) as cur:
            row = await cur.fetchone()
        return int(row["cnt"]) if row else 0

    async def get_audio_track(self, item_id: int, user_id: int) -> AudioPlaylistItem | None:
        async with self._db.conn.execute(
            "SELECT * FROM audio_playlist WHERE id = ? AND user_id = ?",
            (item_id, user_id),
        ) as cur:
            row = await cur.fetchone()
        return self._row_to_audio_item(row) if row else None

    async def update_audio_file_id(self, item_id: int, file_id: str) -> None:
        await self._db.conn.execute(
            "UPDATE audio_playlist SET file_id = ? WHERE id = ?", (file_id, item_id)
        )
        await self._db.conn.commit()

    async def delete_audio_track(self, item_id: int, user_id: int) -> bool:
        cur = await self._db.conn.execute(
            "DELETE FROM audio_playlist WHERE id = ? AND user_id = ?",
            (item_id, user_id),
        )
        await self._db.conn.commit()
        return cur.rowcount > 0

    async def add_video_item(
        self,
        user_id: int,
        platform: str,
        title: str,
        source_url: str,
        *,
        file_id: str | None = None,
        media_type: str = "video",
    ) -> VideoPlaylistItem:
        now = _utc_iso()
        await self._db.conn.execute(
            """
            INSERT INTO video_playlist (user_id, platform, title, source_url, file_id, media_type, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id, source_url) DO UPDATE SET
                file_id = COALESCE(excluded.file_id, video_playlist.file_id),
                title = excluded.title
            """,
            (user_id, platform, title, source_url, file_id, media_type, now),
        )
        await self._db.conn.commit()
        async with self._db.conn.execute(
            "SELECT * FROM video_playlist WHERE user_id = ? AND source_url = ?",
            (user_id, source_url),
        ) as cur:
            row = await cur.fetchone()
        assert row is not None
        return self._row_to_video_item(row)

    async def list_video_playlist(
        self, user_id: int, limit: int = 8, offset: int = 0
    ) -> list[VideoPlaylistItem]:
        async with self._db.conn.execute(
            """
            SELECT * FROM video_playlist
            WHERE user_id = ?
            ORDER BY id DESC
            LIMIT ? OFFSET ?
            """,
            (user_id, limit, offset),
        ) as cur:
            rows = await cur.fetchall()
        return [self._row_to_video_item(r) for r in rows]

    async def count_video_playlist(self, user_id: int) -> int:
        async with self._db.conn.execute(
            "SELECT COUNT(*) AS cnt FROM video_playlist WHERE user_id = ?", (user_id,)
        ) as cur:
            row = await cur.fetchone()
        return int(row["cnt"]) if row else 0

    async def get_video_item(self, item_id: int, user_id: int) -> VideoPlaylistItem | None:
        async with self._db.conn.execute(
            "SELECT * FROM video_playlist WHERE id = ? AND user_id = ?",
            (item_id, user_id),
        ) as cur:
            row = await cur.fetchone()
        return self._row_to_video_item(row) if row else None

    async def delete_video_item(self, item_id: int, user_id: int) -> bool:
        cur = await self._db.conn.execute(
            "DELETE FROM video_playlist WHERE id = ? AND user_id = ?",
            (item_id, user_id),
        )
        await self._db.conn.commit()
        return cur.rowcount > 0

    async def get_media_cache(self, cache_key: str) -> MediaCacheItem | None:
        async with self._db.conn.execute(
            "SELECT * FROM media_cache WHERE cache_key = ?", (cache_key,)
        ) as cur:
            row = await cur.fetchone()
        if row is None:
            return None
        return MediaCacheItem(
            cache_key=row["cache_key"],
            platform=row["platform"],
            url=row["url"],
            quality=row["quality"],
            file_id=row["file_id"],
            media_type=row["media_type"],
            title=row["title"],
            created_at=row["created_at"],
        )

    async def save_media_cache(
        self,
        cache_key: str,
        platform: str,
        url: str,
        quality: str,
        file_id: str,
        media_type: str,
        title: str,
    ) -> None:
        now = _utc_iso()
        await self._db.conn.execute(
            """
            INSERT INTO media_cache (cache_key, platform, url, quality, file_id, media_type, title, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(cache_key) DO UPDATE SET
                file_id = excluded.file_id,
                media_type = excluded.media_type,
                title = excluded.title,
                created_at = excluded.created_at
            """,
            (cache_key, platform, url, quality, file_id, media_type, title, now),
        )
        await self._db.conn.commit()

    async def get_daily_usage(self, user_id: int) -> DailyUsage:
        today = _today_str()
        async with self._db.conn.execute(
            "SELECT * FROM daily_usage WHERE user_id = ? AND usage_date = ?",
            (user_id, today),
        ) as cur:
            row = await cur.fetchone()
        if row is None:
            return DailyUsage(user_id=user_id, usage_date=today)
        return DailyUsage(
            user_id=row["user_id"],
            usage_date=row["usage_date"],
            downloads_count=row["downloads_count"],
            shazam_count=row["shazam_count"],
        )

    async def increment_usage(
        self, user_id: int, *, downloads: int = 0, shazam: int = 0
    ) -> DailyUsage:
        today = _today_str()
        await self._db.conn.execute(
            """
            INSERT INTO daily_usage (user_id, usage_date, downloads_count, shazam_count)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(user_id, usage_date) DO UPDATE SET
                downloads_count = daily_usage.downloads_count + excluded.downloads_count,
                shazam_count = daily_usage.shazam_count + excluded.shazam_count
            """,
            (user_id, today, downloads, shazam),
        )
        await self._db.conn.commit()
        return await self.get_daily_usage(user_id)

    async def get_charts_cache(self, chart_type: str) -> tuple[str, str] | None:
        async with self._db.conn.execute(
            "SELECT payload_json, updated_at FROM charts_cache WHERE chart_type = ?",
            (chart_type,),
        ) as cur:
            row = await cur.fetchone()
        if row is None:
            return None
        return str(row["payload_json"]), str(row["updated_at"])

    async def save_charts_cache(self, chart_type: str, payload_json: str) -> None:
        now = _utc_iso()
        await self._db.conn.execute(
            """
            INSERT INTO charts_cache (chart_type, payload_json, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(chart_type) DO UPDATE SET
                payload_json = excluded.payload_json,
                updated_at = excluded.updated_at
            """,
            (chart_type, payload_json, now),
        )
        await self._db.conn.commit()

    async def get_group_settings(self, chat_id: int) -> GroupSettings:
        async with self._db.conn.execute(
            "SELECT * FROM group_settings WHERE chat_id = ?", (chat_id,)
        ) as cur:
            row = await cur.fetchone()
        if row is None:
            return GroupSettings(chat_id=chat_id)
        return GroupSettings(
            chat_id=row["chat_id"],
            auto_download=bool(row["auto_download"]),
            auto_shazam=bool(row["auto_shazam"]),
            language=row["language"],
            updated_at=row["updated_at"],
        )

    async def update_group_settings(
        self,
        chat_id: int,
        *,
        auto_download: bool | None = None,
        auto_shazam: bool | None = None,
        language: str | None = None,
    ) -> GroupSettings:
        current = await self.get_group_settings(chat_id)
        new_dl = current.auto_download if auto_download is None else auto_download
        new_shazam = current.auto_shazam if auto_shazam is None else auto_shazam
        new_lang = language if language in SUPPORTED_LANGS else current.language
        now = _utc_iso()
        await self._db.conn.execute(
            """
            INSERT INTO group_settings (chat_id, auto_download, auto_shazam, language, updated_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(chat_id) DO UPDATE SET
                auto_download = excluded.auto_download,
                auto_shazam = excluded.auto_shazam,
                language = excluded.language,
                updated_at = excluded.updated_at
            """,
            (chat_id, int(new_dl), int(new_shazam), new_lang, now),
        )
        await self._db.conn.commit()
        return await self.get_group_settings(chat_id)

    async def get_app_config(self, key: str) -> str | None:
        async with self._db.conn.execute(
            "SELECT value FROM app_config WHERE key = ?", (key,)
        ) as cur:
            row = await cur.fetchone()
        return str(row["value"]) if row else None

    async def set_app_config(self, key: str, value: str | None) -> None:
        if not value:
            await self._db.conn.execute("DELETE FROM app_config WHERE key = ?", (key,))
            await self._db.conn.commit()
            return
        now = _utc_iso()
        await self._db.conn.execute(
            """
            INSERT INTO app_config (key, value, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(key) DO UPDATE SET
                value = excluded.value,
                updated_at = excluded.updated_at
            """,
            (key, value, now),
        )
        await self._db.conn.commit()

    @staticmethod
    def _row_to_audio_item(row: object) -> AudioPlaylistItem:
        return AudioPlaylistItem(
            id=row["id"],
            user_id=row["user_id"],
            track_key=row["track_key"],
            title=row["title"],
            artist=row["artist"],
            duration=row["duration"],
            file_id=row["file_id"],
            source_url=row["source_url"],
            lyrics_cached=row["lyrics_cached"],
            created_at=row["created_at"],
        )

    @staticmethod
    def _row_to_video_item(row: object) -> VideoPlaylistItem:
        return VideoPlaylistItem(
            id=row["id"],
            user_id=row["user_id"],
            platform=row["platform"],
            title=row["title"],
            source_url=row["source_url"],
            file_id=row["file_id"],
            media_type=row["media_type"],
            created_at=row["created_at"],
        )
