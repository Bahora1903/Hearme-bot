"""Social media downloader service using yt-dlp and aiohttp fallbacks."""

from __future__ import annotations

import asyncio
import html
import logging
import re
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import aiohttp
import yt_dlp

from bot.config import Settings
from bot.services.base import (
    DownloadError,
    DownloadResult,
    FileTooLargeError,
    MediaItem,
    PrivateMediaError,
)
from bot.services.ffmpeg_tools import FFmpegTools
from bot.utils.url_parser import Platform

logger = logging.getLogger(__name__)

_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
_VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".m4v", ".avi"}
_AUDIO_EXTS = {".mp3", ".m4a", ".ogg", ".opus", ".wav"}

_OG_VIDEO_RE = re.compile(
    r'<meta[^>]+property=["\']og:video(?::url)?["\'][^>]+content=["\']([^"\']+)["\']',
    re.IGNORECASE,
)
_OG_IMAGE_RE = re.compile(
    r'<meta[^>]+(?:property|name)=["\'](?:og:image|twitter:image)["\'][^>]+content=["\']([^"\']+)["\']',
    re.IGNORECASE,
)
_OG_TITLE_RE = re.compile(
    r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']+)["\']',
    re.IGNORECASE,
)

_BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}


class MediaDownloader:
    """Downloads videos, images, and audio from supported social platforms."""

    def __init__(
        self,
        settings: Settings,
        session: aiohttp.ClientSession,
        ffmpeg: FFmpegTools,
    ) -> None:
        self._settings = settings
        self._session = session
        self._ffmpeg = ffmpeg
        self._semaphore = asyncio.Semaphore(max(1, settings.max_concurrent_downloads))

    def _build_ydl_opts(
        self,
        dest_dir: Path,
        *,
        format_spec: str,
        extract_audio: bool = False,
    ) -> dict[str, Any]:
        opts: dict[str, Any] = {
            "outtmpl": str(dest_dir / "%(autonumber)02d_%(id)s.%(ext)s"),
            "format": format_spec,
            "quiet": True,
            "no_warnings": True,
            "noprogress": True,
            "noplaylist": False,
            "playlist_items": "1-10",
            "socket_timeout": 25,
            "retries": 2,
            "max_filesize": self._settings.max_file_size_bytes * 2,
            "http_headers": _BROWSER_HEADERS,
        }
        if self._ffmpeg.is_available():
            ffmpeg_bin = self._ffmpeg.resolve_ffmpeg()
            if ffmpeg_bin:
                opts["ffmpeg_location"] = str(Path(ffmpeg_bin).parent)
            if extract_audio:
                opts["postprocessors"] = [
                    {
                        "key": "FFmpegExtractAudio",
                        "preferredcodec": "mp3",
                        "preferredquality": "192",
                    }
                ]
            else:
                opts["merge_output_format"] = "mp4"
        if self._settings.ytdlp_cookies_file:
            cookies = Path(self._settings.ytdlp_cookies_file)
            if cookies.is_file():
                opts["cookiefile"] = str(cookies)
        if self._settings.proxy_url:
            opts["proxy"] = self._settings.proxy_url
        return opts

    def _select_video_format(self, quality: str) -> str:
        has_ffmpeg = self._ffmpeg.is_available()
        height_map = {"1080": 1080, "720": 720, "480": 480}
        max_h = height_map.get(quality)

        if has_ffmpeg:
            if max_h:
                return (
                    f"bestvideo[height<={max_h}][ext=mp4]+bestaudio[ext=m4a]/"
                    f"best[height<={max_h}][ext=mp4]/best[height<={max_h}]/best"
                )
            return "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best"

        if max_h:
            return f"best[height<={max_h}][ext=mp4]/best[ext=mp4]/best"
        return "best[ext=mp4]/best"

    @staticmethod
    def _run_ytdlp_sync(target: str, opts: dict[str, Any]) -> dict[str, Any]:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(target, download=True)
            return info or {}

    @staticmethod
    def _classify_ydl_error(exc: Exception) -> Exception:
        msg = str(exc).lower()
        private_markers = (
            "private",
            "login required",
            "sign in",
            "cookies",
            "not available",
            "unavailable",
            "deleted",
            "404",
            "403",
        )
        if any(marker in msg for marker in private_markers):
            return PrivateMediaError(str(exc))
        return DownloadError(str(exc))

    def _collect_media_items(self, dest_dir: Path, fallback_title: str) -> list[MediaItem]:
        items: list[MediaItem] = []
        for path in sorted(dest_dir.iterdir()):
            if not path.is_file():
                continue
            ext = path.suffix.lower()
            if ext in _VIDEO_EXTS:
                items.append(MediaItem(file_path=path, media_type="video", title=fallback_title))
            elif ext in _IMAGE_EXTS:
                items.append(MediaItem(file_path=path, media_type="photo", title=fallback_title))
            elif ext in _AUDIO_EXTS:
                items.append(MediaItem(file_path=path, media_type="audio", title=fallback_title))
        return items

    async def _fallback_direct_media_download(
        self, url: str, dest_dir: Path
    ) -> tuple[str, list[MediaItem]]:
        """Stream-download a direct media file URL (e.g., .mp4/.mov/.webm) within size limit."""
        limit = self._settings.max_file_size_bytes
        timeout = aiohttp.ClientTimeout(total=self._settings.download_timeout_sec)
        async with self._session.get(
            url, headers=_BROWSER_HEADERS, timeout=timeout, allow_redirects=True
        ) as resp:
            if resp.status in (401, 403, 404):
                raise PrivateMediaError(f"HTTP {resp.status}")
            if resp.status >= 400:
                raise DownloadError(f"HTTP {resp.status}")

            ctype = (resp.headers.get("Content-Type") or "").split(";")[0].strip().lower()
            url_path = Path(urlparse(str(resp.url)).path)
            suffix = url_path.suffix.lower()

            media_type: str | None = None
            if ctype.startswith("video/"):
                media_type = "video"
                if suffix not in _VIDEO_EXTS:
                    suffix = ".mp4"
            elif ctype.startswith("audio/"):
                media_type = "audio"
                if suffix not in _AUDIO_EXTS:
                    suffix = ".mp3"
            elif ctype.startswith("image/"):
                media_type = "photo"
                if suffix not in _IMAGE_EXTS:
                    suffix = ".jpg"
            elif ctype in ("", "application/octet-stream", "binary/octet-stream"):
                if suffix in _VIDEO_EXTS:
                    media_type = "video"
                elif suffix in _AUDIO_EXTS:
                    media_type = "audio"
                elif suffix in _IMAGE_EXTS:
                    media_type = "photo"

            if media_type is None:
                return "", []

            if resp.content_length and resp.content_length > limit:
                raise FileTooLargeError(resp.content_length, limit)

            raw_name = url_path.stem.strip()
            title = html.unescape(raw_name)[:180] if raw_name else "Video"
            out_path = dest_dir / f"direct_01{suffix}"

            total_bytes = 0
            try:
                with out_path.open("wb") as fh:
                    async for chunk in resp.content.iter_chunked(65536):
                        total_bytes += len(chunk)
                        if total_bytes > limit:
                            raise FileTooLargeError(total_bytes, limit)
                        fh.write(chunk)
            except FileTooLargeError:
                out_path.unlink(missing_ok=True)
                raise

            if total_bytes == 0:
                out_path.unlink(missing_ok=True)
                return "", []

            return title, [MediaItem(file_path=out_path, media_type=media_type, title=title)]

    async def _fallback_opengraph_download(
        self, url: str, dest_dir: Path
    ) -> tuple[str, list[MediaItem]]:
        """Extract og:video / og:image from HTML for photo posts (e.g., Pinterest/Threads)."""
        async with self._session.get(
            url, headers=_BROWSER_HEADERS, timeout=aiohttp.ClientTimeout(total=20)
        ) as resp:
            if resp.status in (401, 403, 404):
                raise PrivateMediaError(f"HTTP {resp.status}")
            if resp.status >= 400:
                raise DownloadError(f"HTTP {resp.status}")
            ctype = (resp.headers.get("Content-Type") or "").lower()
            if "html" not in ctype and "xml" not in ctype and ctype:
                return "Media", []
            page_html = await resp.text(errors="ignore")

        title_match = _OG_TITLE_RE.search(page_html)
        title = html.unescape(title_match.group(1)).strip() if title_match else "Media"

        video_urls = [html.unescape(m.group(1)) for m in _OG_VIDEO_RE.finditer(page_html)]
        image_urls = [html.unescape(m.group(1)) for m in _OG_IMAGE_RE.finditer(page_html)]

        items: list[MediaItem] = []
        candidates: list[tuple[str, str]] = [(u, "video") for u in video_urls[:3]]
        if not candidates:
            candidates = [(u, "photo") for u in image_urls[:5]]

        for idx, (media_url, media_type) in enumerate(candidates, start=1):
            parsed = urlparse(media_url)
            suffix = Path(parsed.path).suffix.lower()
            if media_type == "video" and suffix not in _VIDEO_EXTS:
                suffix = ".mp4"
            elif media_type == "photo" and suffix not in _IMAGE_EXTS:
                suffix = ".jpg"
            out_path = dest_dir / f"og_{idx:02d}{suffix}"
            async with self._session.get(
                media_url, headers=_BROWSER_HEADERS, timeout=aiohttp.ClientTimeout(total=30)
            ) as media_resp:
                if media_resp.status != 200:
                    continue
                content = await media_resp.read()
                if not content:
                    continue
                out_path.write_bytes(content)
                items.append(MediaItem(file_path=out_path, media_type=media_type, title=title))
        return title, items

    async def download_media(
        self,
        url: str,
        platform: Platform,
        dest_dir: Path,
        *,
        quality: str = "best",
        include_audio: bool = False,
    ) -> DownloadResult:
        """Download video/photo(s) from the given platform or direct URL."""
        async with self._semaphore:
            title = f"{platform.value} Media"
            items: list[MediaItem] = []
            ydl_error: Exception | None = None

            if platform == Platform.DIRECT:
                try:
                    direct_title, direct_items = await self._fallback_direct_media_download(
                        url, dest_dir
                    )
                    if direct_items:
                        title = direct_title[:180]
                        items = direct_items
                except FileTooLargeError:
                    raise
                except Exception as exc:
                    ydl_error = exc
                    logger.debug("Direct download failed for %s: %s", url, exc)

            if not items:
                ydl_opts = self._build_ydl_opts(
                    dest_dir, format_spec=self._select_video_format(quality)
                )
                try:
                    info = await asyncio.wait_for(
                        asyncio.to_thread(self._run_ytdlp_sync, url, ydl_opts),
                        timeout=self._settings.download_timeout_sec,
                    )
                    title = str(info.get("title") or title)[:180]
                except asyncio.TimeoutError as exc:
                    ydl_error = DownloadError("Download timed out")
                    logger.warning("yt-dlp timeout for %s: %s", url, exc)
                except Exception as exc:
                    ydl_error = self._classify_ydl_error(exc)
                    logger.info("yt-dlp failed for %s (%s): %s", platform, url, exc)

                items = self._collect_media_items(dest_dir, title)

            if not items and platform != Platform.DIRECT:
                try:
                    direct_title, direct_items = await self._fallback_direct_media_download(
                        url, dest_dir
                    )
                    if direct_items:
                        title = direct_title[:180]
                        items = direct_items
                except FileTooLargeError:
                    raise
                except Exception as dir_exc:
                    logger.debug("Direct fallback failed for %s: %s", url, dir_exc)

            if not items:
                try:
                    og_title, og_items = await self._fallback_opengraph_download(url, dest_dir)
                    if og_items:
                        title = og_title[:180]
                        items = og_items
                except Exception as og_exc:
                    logger.debug("OpenGraph fallback failed for %s: %s", url, og_exc)

            if not items:
                if ydl_error is not None:
                    raise ydl_error
                raise DownloadError("No downloadable media found")

            limit = self._settings.max_file_size_bytes
            valid_items: list[MediaItem] = []
            max_seen_size = 0
            for item in items:
                size = item.file_path.stat().st_size
                max_seen_size = max(max_seen_size, size)
                if size <= limit:
                    if item.media_type == "video" and (item.width is None or item.height is None):
                        w, h, dur = await self._ffmpeg.probe_video_metadata(item.file_path)
                        item.width = w
                        item.height = h
                        if dur is not None:
                            item.duration = dur
                    valid_items.append(item)

            if not valid_items:
                raise FileTooLargeError(max_seen_size, limit)

            audio_path: Path | None = None
            if include_audio and self._ffmpeg.is_available():
                first_video = next((i for i in valid_items if i.media_type == "video"), None)
                if first_video is not None:
                    candidate_audio = dest_dir / "extracted_audio.mp3"
                    try:
                        audio_path = await self._ffmpeg.extract_full_audio(
                            first_video.file_path, candidate_audio
                        )
                    except Exception as exc:
                        logger.warning("Audio extraction failed: %s", exc)

            return DownloadResult(
                platform=platform,
                source_url=url,
                title=title,
                items=valid_items,
                audio_path=audio_path,
            )

    async def download_audio_from_url(
        self, url: str, platform: Platform, dest_dir: Path
    ) -> MediaItem:
        """Download audio stream directly from a social URL."""
        async with self._semaphore:
            opts = self._build_ydl_opts(
                dest_dir,
                format_spec="bestaudio/best",
                extract_audio=True,
            )
            try:
                info = await asyncio.wait_for(
                    asyncio.to_thread(self._run_ytdlp_sync, url, opts),
                    timeout=self._settings.download_timeout_sec,
                )
            except asyncio.TimeoutError as exc:
                raise DownloadError("Audio download timed out") from exc
            except Exception as exc:
                raise self._classify_ydl_error(exc) from exc

            title = str(info.get("title") or f"{platform.value} Audio")[:180]
            for path in sorted(dest_dir.iterdir()):
                if path.is_file() and path.suffix.lower() in _AUDIO_EXTS | _VIDEO_EXTS:
                    if path.stat().st_size > self._settings.max_file_size_bytes:
                        raise FileTooLargeError(
                            path.stat().st_size, self._settings.max_file_size_bytes
                        )
                    return MediaItem(file_path=path, media_type="audio", title=title)
            raise DownloadError("No audio file produced")

    async def download_track_audio(self, query: str, dest_dir: Path) -> MediaItem | None:
        """Search YouTube via yt-dlp for a song query and download an audio file."""
        async with self._semaphore:
            opts = self._build_ydl_opts(
                dest_dir,
                format_spec="bestaudio[ext=m4a]/bestaudio/best",
                extract_audio=True,
            )
            opts["noplaylist"] = True
            opts["playlist_items"] = "1"
            try:
                info = await asyncio.wait_for(
                    asyncio.to_thread(self._run_ytdlp_sync, f"ytsearch1:{query} audio", opts),
                    timeout=self._settings.download_timeout_sec,
                )
            except Exception as exc:
                logger.warning("Track audio search/download failed for '%s': %s", query, exc)
                return None

            entries = info.get("entries") if isinstance(info, dict) else None
            entry = entries[0] if entries else info
            title = str((entry or {}).get("title") or query)[:180]
            duration = (entry or {}).get("duration")

            for path in sorted(dest_dir.iterdir()):
                if path.is_file() and path.suffix.lower() in _AUDIO_EXTS | _VIDEO_EXTS:
                    if path.stat().st_size <= self._settings.max_file_size_bytes:
                        return MediaItem(
                            file_path=path,
                            media_type="audio",
                            title=title,
                            duration=int(duration) if duration else None,
                        )
            return None
