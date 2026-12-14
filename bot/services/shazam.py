"""Music recognition (Shazam), song search, and lyrics service."""

from __future__ import annotations

import asyncio
import logging
import re
from pathlib import Path
from typing import Any
from urllib.parse import quote

import aiohttp
import yt_dlp

from bot.services.base import TrackInfo

logger = logging.getLogger(__name__)

_CYRILLIC_RE = re.compile(r"[а-яА-ЯёЁ]")
_TITLE_NOISE_RE = re.compile(
    r"\s*[\(\[]\s*(?:official\s*(?:music\s*)?(?:video|audio|lyric(?:s)?(?:\s*video)?)|"
    r"mood\s*video|lyric(?:s)?|audio|hd|4k|hq|mv|prod\.?[^\)\]]*)\s*[\)\]]",
    re.IGNORECASE,
)


def _split_artist_title(raw_title: str, uploader: str | None) -> tuple[str, str]:
    cleaned = _TITLE_NOISE_RE.sub("", raw_title).strip(" -–—|")
    for sep in (" — ", " - ", " – "):
        if sep in cleaned:
            artist, _, title = cleaned.partition(sep)
            a_clean = artist.strip()
            t_clean = title.strip()
            if a_clean and t_clean:
                return a_clean[:80], t_clean[:120]
    fallback_artist = (uploader or "YouTube Music").replace(" - Topic", "").strip()
    return fallback_artist[:80] or "Music", (cleaned or raw_title)[:120]


class ShazamService:
    """Async music recognizer using shazamio with iTunes/lyrics.ovh HTTP fallbacks."""

    def __init__(self, session: aiohttp.ClientSession) -> None:
        self._session = session
        self._shazam: Any = None
        self._shazam_unavailable = False

    def _get_shazam(self) -> Any | None:
        if self._shazam_unavailable:
            return None
        if self._shazam is None:
            try:
                from shazamio import Shazam  # type: ignore import-untyped

                self._shazam = Shazam()
            except Exception as exc:
                logger.warning("shazamio could not be initialized: %s", exc)
                self._shazam_unavailable = True
                return None
        return self._shazam

    @staticmethod
    def _extract_lyrics_from_shazam_track(track_data: dict[str, Any]) -> str | None:
        sections = track_data.get("sections") or []
        for section in sections:
            if section.get("type") == "LYRICS" and isinstance(section.get("text"), list):
                text = "\n".join(str(line) for line in section["text"]).strip()
                if text:
                    return text
        return None

    @classmethod
    def _parse_shazam_track(cls, track: dict[str, Any]) -> TrackInfo | None:
        title = track.get("title")
        artist = track.get("subtitle")
        if not title or not artist:
            return None
        key = str(track.get("key") or f"{artist}:{title}")
        images = track.get("images") or {}
        cover_url = images.get("coverarthq") or images.get("coverart")

        album = None
        for section in track.get("sections") or []:
            if section.get("type") == "SONG":
                for meta in section.get("metadata") or []:
                    if str(meta.get("title", "")).lower() == "album":
                        album = str(meta.get("text"))
                        break

        preview_url = None
        hub = track.get("hub") or {}
        for action in hub.get("actions") or []:
            if action.get("type") == "uri" and action.get("uri"):
                preview_url = str(action["uri"])
                break

        return TrackInfo(
            track_key=key,
            title=str(title),
            artist=str(artist),
            album=album,
            cover_url=cover_url,
            preview_url=preview_url,
            lyrics=cls._extract_lyrics_from_shazam_track(track),
            shazam_url=track.get("url"),
        )

    async def recognize_file(self, audio_path: Path) -> TrackInfo | None:
        """Identify a song from an audio file or extracted snippet."""
        shazam = self._get_shazam()
        if shazam is None:
            return None
        try:
            result = await shazam.recognize(str(audio_path))
        except Exception as exc:
            logger.warning("Shazam recognize error: %s", exc)
            return None

        if not isinstance(result, dict):
            return None
        track = result.get("track")
        if not isinstance(track, dict):
            return None
        return self._parse_shazam_track(track)

    async def close(self) -> None:
        """Close internal shazamio HTTP client session if initialized."""
        if self._shazam is not None:
            client = getattr(self._shazam, "http_client", None)
            if client is not None and hasattr(client, "close"):
                try:
                    await client.close()
                except Exception:
                    pass
            if hasattr(self._shazam, "close"):
                try:
                    await self._shazam.close()
                except Exception:
                    pass

    @staticmethod
    def _ytdlp_search_sync(query: str, limit: int) -> list[dict[str, Any]]:
        opts: dict[str, Any] = {
            "quiet": True,
            "no_warnings": True,
            "skip_download": True,
            "extract_flat": True,
            "noplaylist": True,
            "socket_timeout": 12,
        }
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(f"ytsearch{limit}:{query}", download=False) or {}
        entries = info.get("entries") or []
        return [e for e in entries if isinstance(e, dict)]

    async def _search_youtube_tracks(self, query: str, limit: int) -> list[TrackInfo]:
        try:
            entries = await asyncio.wait_for(
                asyncio.to_thread(self._ytdlp_search_sync, query, limit),
                timeout=15,
            )
        except Exception as exc:
            logger.info("YouTube track search fallback error for '%s': %s", query, exc)
            return []

        tracks: list[TrackInfo] = []
        for entry in entries:
            raw_title = str(entry.get("title") or "").strip()
            if not raw_title:
                continue
            dur = entry.get("duration")
            if isinstance(dur, (int, float)) and dur > 900:
                continue
            vid_id = str(entry.get("id") or "")
            yt_url = entry.get("webpage_url") or entry.get("url")
            if not yt_url and vid_id:
                yt_url = f"https://www.youtube.com/watch?v={vid_id}"
            if not yt_url:
                continue

            artist, title = _split_artist_title(
                raw_title, entry.get("channel") or entry.get("uploader")
            )
            thumbs = entry.get("thumbnails") or []
            cover = entry.get("thumbnail")
            if not cover and isinstance(thumbs, list) and thumbs:
                last_t = thumbs[-1]
                if isinstance(last_t, dict):
                    cover = last_t.get("url")

            tracks.append(
                TrackInfo(
                    track_key=f"yt_{vid_id or abs(hash(yt_url))}",
                    title=title,
                    artist=artist,
                    duration=int(dur) if isinstance(dur, (int, float)) and dur > 0 else None,
                    cover_url=str(cover) if cover else None,
                    audio_url=str(yt_url),
                )
            )
            if len(tracks) >= limit:
                break
        return tracks

    async def search_tracks(self, query: str, limit: int = 8) -> list[TrackInfo]:
        """Search songs by title, artist, or lyrics snippet (YouTube + iTunes fallback)."""
        clean_query = query.strip()
        if not clean_query:
            return []

        results = await self._search_youtube_tracks(clean_query, limit)
        if results:
            return results[:limit]

        # iTunes Search API fallback via aiohttp
        country = "RU" if _CYRILLIC_RE.search(clean_query) else "US"
        try:
            url = (
                f"https://itunes.apple.com/search?term={quote(clean_query)}"
                f"&media=music&entity=song&limit={limit}&country={country}"
            )
            async with self._session.get(
                url, timeout=aiohttp.ClientTimeout(total=12)
            ) as resp:
                if resp.status == 200:
                    payload = await resp.json(content_type=None)
                    for item in payload.get("results") or []:
                        track_name = item.get("trackName")
                        artist_name = item.get("artistName")
                        if not track_name or not artist_name:
                            continue
                        track_id = str(item.get("trackId") or f"{artist_name}:{track_name}")
                        ms = item.get("trackTimeMillis")
                        results.append(
                            TrackInfo(
                                track_key=f"itunes_{track_id}",
                                title=str(track_name),
                                artist=str(artist_name),
                                album=item.get("collectionName"),
                                duration=int(ms // 1000) if ms else None,
                                cover_url=item.get("artworkUrl100"),
                                preview_url=item.get("previewUrl"),
                            )
                        )
        except Exception as exc:
            logger.warning("iTunes search error for '%s': %s", query, exc)

        return results[:limit]

    async def get_lyrics(
        self, artist: str, title: str, track_key: str | None = None
    ) -> str | None:
        """Fetch song lyrics via Shazam about_track or lyrics.ovh fallback."""
        shazam = self._get_shazam()
        if shazam is not None and track_key and track_key.isdigit():
            try:
                info = await shazam.track_about(track_id=int(track_key))
                if isinstance(info, dict):
                    lyrics = self._extract_lyrics_from_shazam_track(info)
                    if lyrics:
                        return lyrics
            except Exception as exc:
                logger.debug("Shazam track_about failed for %s: %s", track_key, exc)

        try:
            url = f"https://api.lyrics.ovh/v1/{quote(artist)}/{quote(title)}"
            async with self._session.get(
                url, timeout=aiohttp.ClientTimeout(total=10)
            ) as resp:
                if resp.status == 200:
                    data = await resp.json(content_type=None)
                    text = str(data.get("lyrics") or "").strip()
                    if text:
                        return text
        except Exception as exc:
            logger.debug("lyrics.ovh error for %s - %s: %s", artist, title, exc)

        return None
