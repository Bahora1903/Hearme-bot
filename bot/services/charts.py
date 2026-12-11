"""TOP and NEW Popular Songs charts service with SQLite TTL caching."""

from __future__ import annotations

import json
import logging
from dataclasses import asdict
from datetime import datetime, timezone
from typing import Literal

import aiohttp

from bot.db.repositories import DatabaseRepository
from bot.services.base import ChartTrack

logger = logging.getLogger(__name__)

_FALLBACK_TOP: tuple[tuple[str, str], ...] = (
    ("APT.", "ROSÉ & Bruno Mars"),
    ("Die With A Smile", "Lady Gaga & Bruno Mars"),
    ("Birds of a Feather", "Billie Eilish"),
    ("Espresso", "Sabrina Carpenter"),
    ("Blinding Lights", "The Weeknd"),
    ("Lose Control", "Teddy Swims"),
    ("Beautiful Things", "Benson Boone"),
    ("As It Was", "Harry Styles"),
    ("Flowers", "Miley Cyrus"),
    ("Starboy", "The Weeknd ft. Daft Punk"),
)

_FALLBACK_NEW: tuple[tuple[str, str], ...] = (
    ("Timeless", "The Weeknd & Playboi Carti"),
    ("Taste", "Sabrina Carpenter"),
    ("Luther", "Kendrick Lamar & SZA"),
    ("That's So True", "Gracie Abrams"),
    ("Messy", "Lola Young"),
    ("Sailor Song", "Gigi Perez"),
    ("Good Luck, Babe!", "Chappell Roan"),
    ("Abracadabra", "Lady Gaga"),
    ("Who", "Jimin"),
    ("Too Sweet", "Hozier"),
)


class ChartsService:
    """Provides TOP and NEW popular song charts with TTL caching."""

    def __init__(
        self,
        repo: DatabaseRepository,
        session: aiohttp.ClientSession,
        cache_ttl_sec: int = 3600,
    ) -> None:
        self._repo = repo
        self._session = session
        self._cache_ttl_sec = cache_ttl_sec

    async def get_chart(self, chart_type: Literal["top", "new"]) -> list[ChartTrack]:
        """Return cached chart if fresh, otherwise fetch online with safe fallback."""
        cached = await self._repo.get_charts_cache(chart_type)
        if cached is not None:
            payload_json, updated_at_str = cached
            try:
                updated_at = datetime.fromisoformat(updated_at_str)
                if updated_at.tzinfo is None:
                    updated_at = updated_at.replace(tzinfo=timezone.utc)
                age = (datetime.now(timezone.utc) - updated_at).total_seconds()
                if age < self._cache_ttl_sec:
                    raw_items = json.loads(payload_json)
                    return [ChartTrack(**item) for item in raw_items]
            except Exception as exc:
                logger.debug("Invalid chart cache for %s: %s", chart_type, exc)

        tracks = await self._fetch_apple_rss(chart_type)
        if not tracks:
            tracks = self._build_fallback(chart_type)

        await self._repo.save_charts_cache(
            chart_type,
            json.dumps([asdict(track) for track in tracks], ensure_ascii=False),
        )
        return tracks

    async def _fetch_apple_rss(self, chart_type: Literal["top", "new"]) -> list[ChartTrack]:
        feed = "most-played" if chart_type == "top" else "most-played"
        country = "us" if chart_type == "top" else "gb"
        url = f"https://rss.marketingtools.apple.com/api/v2/{country}/music/{feed}/25/songs.json"
        try:
            async with self._session.get(
                url, timeout=aiohttp.ClientTimeout(total=10)
            ) as resp:
                if resp.status != 200:
                    return []
                data = await resp.json(content_type=None)
        except Exception as exc:
            logger.info("Apple RSS chart fetch failed (%s): %s", chart_type, exc)
            return []

        results = ((data or {}).get("feed") or {}).get("results") or []
        tracks: list[ChartTrack] = []
        for idx, item in enumerate(results, start=1):
            title = item.get("name")
            artist = item.get("artistName")
            if not title or not artist:
                continue
            track_id = str(item.get("id") or f"{chart_type}_{idx}")
            tracks.append(
                ChartTrack(
                    rank=idx,
                    track_key=f"chart_{track_id}",
                    title=str(title),
                    artist=str(artist),
                    cover_url=item.get("artworkUrl100"),
                )
            )
        return tracks

    @staticmethod
    def _build_fallback(chart_type: Literal["top", "new"]) -> list[ChartTrack]:
        source = _FALLBACK_TOP if chart_type == "top" else _FALLBACK_NEW
        return [
            ChartTrack(
                rank=idx,
                track_key=f"fallback_{chart_type}_{idx}",
                title=title,
                artist=artist,
            )
            for idx, (title, artist) in enumerate(source, start=1)
        ]
