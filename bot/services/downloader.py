"""Social media downloader service using yt-dlp and aiohttp fallbacks."""

from __future__ import annotations

import asyncio
import html
import json
import logging
import re
import shutil
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlparse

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
from bot.utils.url_parser import Platform, is_public_http_url

logger = logging.getLogger(__name__)

_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
_VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".m4v", ".avi"}
_AUDIO_EXTS = {".mp3", ".m4a", ".ogg", ".opus", ".wav"}
_HLS_CONTENT_TYPES = {
    "application/vnd.apple.mpegurl",
    "application/x-mpegurl",
    "audio/mpegurl",
}
_MAX_HTML_BYTES = 2 * 1024 * 1024

_BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}


class _HtmlMediaParser(HTMLParser):
    """Extract title, video candidates, and image candidates from HTML pages."""

    _VIDEO_META_KEYS = frozenset(
        {"og:video", "og:video:url", "og:video:secure_url", "twitter:player:stream"}
    )
    _IMAGE_META_KEYS = frozenset(
        {"og:image", "og:image:secure_url", "twitter:image", "twitter:image:src"}
    )
    _TITLE_META_KEYS = frozenset({"og:title", "twitter:title"})

    def __init__(self, base_url: str) -> None:
        super().__init__(convert_charrefs=True)
        self._base_url = base_url
        self.meta_title: str | None = None
        self._in_title = False
        self._title_parts: list[str] = []
        self._in_ld_json = False
        self._ld_parts: list[str] = []
        self.video_urls: list[str] = []
        self.image_urls: list[str] = []
        self._seen_videos: set[str] = set()
        self._seen_images: set[str] = set()

    @property
    def title(self) -> str:
        if self.meta_title:
            return self.meta_title
        raw_title = " ".join("".join(self._title_parts).split())
        return raw_title or "Media"

    def _add_candidate(self, raw_url: str | None, *, is_video: bool) -> None:
        if not raw_url:
            return
        cleaned = html.unescape(raw_url).strip()
        if not cleaned or cleaned.startswith(("data:", "blob:", "javascript:")):
            return
        resolved = urljoin(self._base_url, cleaned)
        if not is_public_http_url(resolved):
            return
        if is_video:
            if resolved not in self._seen_videos:
                self._seen_videos.add(resolved)
                self.video_urls.append(resolved)
        else:
            if resolved not in self._seen_images:
                self._seen_images.add(resolved)
                self.image_urls.append(resolved)

    def _walk_ld_json(self, node: Any) -> None:
        if isinstance(node, list):
            for item in node:
                self._walk_ld_json(item)
            return
        if not isinstance(node, dict):
            return
        content_url = node.get("contentUrl")
        if isinstance(content_url, str):
            node_type = str(node.get("@type") or "").lower()
            suffix = Path(urlparse(content_url).path).suffix.lower()
            if "image" not in node_type or suffix in _VIDEO_EXTS or suffix == ".m3u8":
                self._add_candidate(content_url, is_video=True)
        for value in node.values():
            if isinstance(value, (dict, list)):
                self._walk_ld_json(value)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag_l = tag.lower()
        attr_map = {k.lower(): (v or "") for k, v in attrs}

        if tag_l == "title":
            self._in_title = True
            return

        if tag_l == "script" and "ld+json" in attr_map.get("type", "").lower():
            self._in_ld_json = True
            self._ld_parts = []
            return

        if tag_l == "meta":
            content = attr_map.get("content", "").strip()
            if not content:
                return
            key = (
                attr_map.get("property")
                or attr_map.get("name")
                or attr_map.get("itemprop")
                or ""
            ).strip().lower()
            if key in self._TITLE_META_KEYS and not self.meta_title:
                self.meta_title = content
            elif key in self._VIDEO_META_KEYS:
                self._add_candidate(content, is_video=True)
            elif key == "contenturl":
                suffix = Path(urlparse(content).path).suffix.lower()
                self._add_candidate(content, is_video=(suffix not in _IMAGE_EXTS))
            elif key in self._IMAGE_META_KEYS:
                self._add_candidate(content, is_video=False)
            return

        if tag_l == "link":
            if attr_map.get("itemprop", "").strip().lower() == "contenturl":
                self._add_candidate(attr_map.get("href"), is_video=True)
            return

        if tag_l == "video":
            self._add_candidate(
                attr_map.get("src") or attr_map.get("data-src"), is_video=True
            )
            return

        if tag_l == "source":
            src_type = attr_map.get("type", "").strip().lower()
            if not src_type or src_type.startswith("video/") or src_type in _HLS_CONTENT_TYPES:
                self._add_candidate(
                    attr_map.get("src") or attr_map.get("data-src"), is_video=True
                )

    def handle_endtag(self, tag: str) -> None:
        tag_l = tag.lower()
        if tag_l == "title":
            self._in_title = False
        elif tag_l == "script" and self._in_ld_json:
            self._in_ld_json = False
            raw_json = "".join(self._ld_parts).strip()
            self._ld_parts = []
            if raw_json:
                try:
                    self._walk_ld_json(json.loads(raw_json))
                except Exception:
                    pass

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self._title_parts.append(data)
        elif self._in_ld_json:
            self._ld_parts.append(data)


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

    @staticmethod
    def _resolve_js_runtimes() -> dict[str, dict[str, str]]:
        runtimes: dict[str, dict[str, str]] = {}
        for name in ("deno", "node", "bun", "quickjs"):
            exe = shutil.which(name)
            if exe:
                runtimes[name] = {"path": exe}
        return runtimes

    @staticmethod
    def _is_playlist_url(url: str) -> bool:
        path = urlparse(url).path.lower()
        return "/playlist" in path or "/sets/" in path or "/album/" in path

    def _build_ydl_opts(
        self,
        dest_dir: Path,
        *,
        format_spec: str,
        extract_audio: bool = False,
        noplaylist: bool = True,
        extractor_args: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        opts: dict[str, Any] = {
            "outtmpl": str(dest_dir / "%(autonumber)02d_%(id)s.%(ext)s"),
            "format": format_spec,
            "quiet": True,
            "no_warnings": True,
            "noprogress": True,
            "noplaylist": noplaylist,
            "playlist_items": "1" if noplaylist else "1-10",
            "socket_timeout": 25,
            "retries": 2,
            "max_filesize": self._settings.max_file_size_bytes * 2,
        }
        js_runtimes = self._resolve_js_runtimes()
        if js_runtimes:
            opts["js_runtimes"] = js_runtimes
            opts["remote_components"] = ["ejs:github"]
        if extractor_args:
            opts["extractor_args"] = extractor_args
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
        if (
            "requested format is not available" in msg
            or "format is not available" in msg
            or "no video formats found" in msg
        ):
            return DownloadError(str(exc))

        private_markers = (
            "private video",
            "this video is private",
            "is private",
            "private account",
            "login required",
            "log in to",
            "authentication required",
            "please sign in",
            "sign in to view",
            "sign in to confirm your age",
            "confirm your age",
            "age-restricted",
            "members-only",
            "subscribers only",
            "video is unavailable",
            "this video is unavailable",
            "video unavailable",
            "post is unavailable",
            "has been removed",
            "has been deleted",
            "account has been terminated",
            "http error 401",
            "http error 404",
        )
        if any(marker in msg for marker in private_markers):
            return PrivateMediaError(str(exc))
        if "sign in" in msg and ("bot" in msg or "cookies" in msg):
            return PrivateMediaError(str(exc))
        return DownloadError(str(exc))

    def _collect_media_items(self, dest_dir: Path, fallback_title: str) -> list[MediaItem]:
        items: list[MediaItem] = []
        for path in sorted(dest_dir.iterdir()):
            if not path.is_file():
                continue
            # Ignore unmerged split-stream fragments left when one stream was skipped (e.g. max_filesize).
            if re.search(r"\.f\d+(?:-\d+)?$", path.stem):
                continue
            ext = path.suffix.lower()
            if ext in _VIDEO_EXTS:
                items.append(MediaItem(file_path=path, media_type="video", title=fallback_title))
            elif ext in _IMAGE_EXTS:
                items.append(MediaItem(file_path=path, media_type="photo", title=fallback_title))
            elif ext in _AUDIO_EXTS:
                items.append(MediaItem(file_path=path, media_type="audio", title=fallback_title))
        return items

    @staticmethod
    def _infer_media_from_response(
        ctype: str, suffix: str, *, expected_type: str | None = None
    ) -> tuple[str | None, str]:
        if ctype.startswith("video/"):
            return "video", suffix if suffix in _VIDEO_EXTS else ".mp4"
        if ctype.startswith("audio/"):
            return "audio", suffix if suffix in _AUDIO_EXTS else ".mp3"
        if ctype.startswith("image/"):
            return "photo", suffix if suffix in _IMAGE_EXTS else ".jpg"
        if ctype in ("", "application/octet-stream", "binary/octet-stream"):
            if suffix in _VIDEO_EXTS:
                return "video", suffix
            if suffix in _AUDIO_EXTS:
                return "audio", suffix
            if suffix in _IMAGE_EXTS:
                return "photo", suffix
            if expected_type == "video":
                return "video", ".mp4"
            if expected_type == "photo":
                return "photo", ".jpg"
        return None, suffix

    async def _stream_download_url(
        self,
        url: str,
        out_stem: str,
        dest_dir: Path,
        *,
        expected_type: str | None = None,
        skip_non_media: bool = False,
        fallback_title: str = "Video",
    ) -> tuple[str, MediaItem | None, bool]:
        """Stream-download a single media URL within size limits.

        Returns (title, item_or_none, is_hls).
        """
        if not is_public_http_url(url):
            return fallback_title, None, False

        limit = self._settings.max_file_size_bytes
        timeout = aiohttp.ClientTimeout(total=self._settings.download_timeout_sec)
        async with self._session.get(
            url, headers=_BROWSER_HEADERS, timeout=timeout, allow_redirects=True
        ) as resp:
            if not is_public_http_url(str(resp.url)):
                return fallback_title, None, False
            if resp.status in (401, 404):
                if skip_non_media:
                    return fallback_title, None, False
                raise PrivateMediaError(f"HTTP {resp.status}")
            if resp.status >= 400:
                if skip_non_media:
                    return fallback_title, None, False
                raise DownloadError(f"HTTP {resp.status}")

            ctype = (resp.headers.get("Content-Type") or "").split(";")[0].strip().lower()
            url_path = Path(urlparse(str(resp.url)).path)
            suffix = url_path.suffix.lower()

            if ctype in _HLS_CONTENT_TYPES or suffix == ".m3u8":
                return fallback_title, None, True

            media_type, suffix = self._infer_media_from_response(
                ctype, suffix, expected_type=expected_type
            )
            if media_type is None:
                return fallback_title, None, False

            if resp.content_length and resp.content_length > limit:
                raise FileTooLargeError(resp.content_length, limit)

            raw_name = url_path.stem.strip()
            title = html.unescape(raw_name)[:180] if raw_name else fallback_title
            out_path = dest_dir / f"{out_stem}{suffix}"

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
                return title, None, False

            return title, MediaItem(file_path=out_path, media_type=media_type, title=title), False

    async def _try_ytdlp_download(
        self,
        url: str,
        dest_dir: Path,
        quality: str,
        *,
        extractor_args: dict[str, Any] | None = None,
    ) -> tuple[str | None, list[MediaItem], Exception | None]:
        ydl_opts = self._build_ydl_opts(
            dest_dir,
            format_spec=self._select_video_format(quality),
            noplaylist=not self._is_playlist_url(url),
            extractor_args=extractor_args,
        )
        title: str | None = None
        err: Exception | None = None
        try:
            info = await asyncio.wait_for(
                asyncio.to_thread(self._run_ytdlp_sync, url, ydl_opts),
                timeout=self._settings.download_timeout_sec,
            )
            if info.get("title"):
                title = str(info["title"])[:180]
        except asyncio.TimeoutError as exc:
            err = DownloadError("Download timed out")
            logger.warning("yt-dlp timeout for %s: %s", url, exc)
        except Exception as exc:
            err = self._classify_ydl_error(exc)
            logger.info("yt-dlp failed for %s: %s", url, exc)

        items = self._collect_media_items(dest_dir, title or "Media")
        return title, items, err

    @staticmethod
    def _clear_dir_files(dest_dir: Path) -> None:
        for path in list(dest_dir.iterdir()):
            if path.is_file():
                path.unlink(missing_ok=True)

    async def _fallback_direct_media_download(
        self, url: str, dest_dir: Path, *, quality: str = "best"
    ) -> tuple[str, list[MediaItem]]:
        """Stream-download a direct media file URL (e.g., .mp4/.mov/.webm) within size limit."""
        title, item, is_hls = await self._stream_download_url(
            url, "direct_01", dest_dir, skip_non_media=False, fallback_title="Video"
        )
        if is_hls:
            ydl_title, ydl_items, _ = await self._try_ytdlp_download(url, dest_dir, quality)
            if ydl_items:
                return ydl_title or title, ydl_items
            return title, []
        if item is None:
            return "", []
        return title, [item]

    async def _fallback_opengraph_download(
        self, url: str, dest_dir: Path, *, quality: str = "best"
    ) -> tuple[str, list[MediaItem]]:
        """Extract video/image URLs from HTML metadata, <video>/<source> tags, or JSON-LD."""
        async with self._session.get(
            url, headers=_BROWSER_HEADERS, timeout=aiohttp.ClientTimeout(total=20)
        ) as resp:
            if resp.status in (401, 404):
                raise PrivateMediaError(f"HTTP {resp.status}")
            if resp.status >= 400:
                raise DownloadError(f"HTTP {resp.status}")
            ctype = (resp.headers.get("Content-Type") or "").lower()
            if "html" not in ctype and "xml" not in ctype and ctype:
                return "Media", []
            final_url = str(resp.url)
            raw_bytes = await resp.content.read(_MAX_HTML_BYTES)
            charset = resp.charset or "utf-8"
            page_html = raw_bytes.decode(charset, errors="ignore")

        parser = _HtmlMediaParser(final_url)
        parser.feed(page_html)
        parser.close()
        title = parser.title[:180]

        items: list[MediaItem] = []
        too_large_err: FileTooLargeError | None = None

        for idx, video_url in enumerate(parser.video_urls[:5], start=1):
            if Path(urlparse(video_url).path).suffix.lower() == ".m3u8":
                _, hls_items, _ = await self._try_ytdlp_download(video_url, dest_dir, quality)
                if hls_items:
                    for it in hls_items:
                        it.title = title
                    return title, hls_items
                continue

            try:
                _, item, is_hls = await self._stream_download_url(
                    video_url,
                    f"og_{idx:02d}",
                    dest_dir,
                    expected_type="video",
                    skip_non_media=True,
                    fallback_title=title,
                )
            except FileTooLargeError as exc:
                too_large_err = exc
                continue
            except Exception as exc:
                logger.debug("HTML video candidate failed (%s): %s", video_url, exc)
                continue

            if is_hls:
                _, hls_items, _ = await self._try_ytdlp_download(video_url, dest_dir, quality)
                if hls_items:
                    for it in hls_items:
                        it.title = title
                    return title, hls_items
                continue

            if item is not None:
                item.title = title
                items.append(item)

        if items:
            return title, items
        if too_large_err is not None:
            raise too_large_err

        for idx, image_url in enumerate(parser.image_urls[:5], start=1):
            try:
                _, item, _ = await self._stream_download_url(
                    image_url,
                    f"og_img_{idx:02d}",
                    dest_dir,
                    expected_type="photo",
                    skip_non_media=True,
                    fallback_title=title,
                )
            except Exception:
                continue
            if item is not None:
                item.title = title
                items.append(item)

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
                        url, dest_dir, quality=quality
                    )
                    if direct_items:
                        title = direct_title[:180]
                        items = direct_items
                except FileTooLargeError:
                    raise
                except Exception as exc:
                    ydl_error = exc
                    logger.debug("Direct download failed for %s: %s", url, exc)

            limit = self._settings.max_file_size_bytes
            max_oversized_bytes = 0

            if not items:
                quality_order = [quality]
                if quality in ("best", "1080", "720"):
                    for fallback_q in ("720", "480"):
                        if fallback_q not in quality_order:
                            quality_order.append(fallback_q)

                client_attempts: list[dict[str, Any] | None] = [None]
                if platform == Platform.YOUTUBE:
                    client_attempts.append({"youtube": {"player_client": ["android_vr"]}})

                for ext_args in client_attempts:
                    for q_try in quality_order:
                        self._clear_dir_files(dest_dir)
                        ydl_title, ydl_items, ydl_error = await self._try_ytdlp_download(
                            url, dest_dir, q_try, extractor_args=ext_args
                        )
                        if ydl_title:
                            title = ydl_title
                        if ydl_items:
                            for it in ydl_items:
                                it.title = title
                            sizes = [it.file_path.stat().st_size for it in ydl_items]
                            if any(sz <= limit for sz in sizes):
                                items = ydl_items
                                break
                            max_oversized_bytes = max(max_oversized_bytes, max(sizes))
                            continue
                        if ydl_error is not None:
                            err_l = str(ydl_error).lower()
                            if "format" in err_l or "file" in err_l:
                                continue
                            break
                    if items:
                        break

            if not items and platform != Platform.DIRECT:
                try:
                    direct_title, direct_items = await self._fallback_direct_media_download(
                        url, dest_dir, quality=quality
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
                    og_title, og_items = await self._fallback_opengraph_download(
                        url, dest_dir, quality=quality
                    )
                    if og_items:
                        title = og_title[:180]
                        items = og_items
                except FileTooLargeError:
                    raise
                except Exception as og_exc:
                    logger.debug("OpenGraph fallback failed for %s: %s", url, og_exc)

            if not items:
                if max_oversized_bytes > 0:
                    raise FileTooLargeError(max_oversized_bytes, limit)
                if ydl_error is not None:
                    raise ydl_error
                raise DownloadError("No downloadable media found")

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
                format_spec="bestaudio/best[acodec!=none]/best",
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

    @staticmethod
    def _search_track_candidates_sync(query: str, limit: int = 5) -> list[str]:
        opts: dict[str, Any] = {
            "quiet": True,
            "no_warnings": True,
            "skip_download": True,
            "extract_flat": True,
            "noplaylist": True,
            "socket_timeout": 12,
        }
        urls: list[str] = []
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(f"ytsearch{limit}:{query}", download=False) or {}
        for entry in info.get("entries") or []:
            if not isinstance(entry, dict):
                continue
            dur = entry.get("duration")
            if isinstance(dur, (int, float)) and dur > 900:
                continue
            if entry.get("is_live"):
                continue
            vid_id = str(entry.get("id") or "")
            cand = entry.get("webpage_url") or entry.get("url")
            if not cand and vid_id:
                cand = f"https://www.youtube.com/watch?v={vid_id}"
            if cand and str(cand) not in urls:
                urls.append(str(cand))
        return urls

    async def download_track_audio(
        self, query: str, dest_dir: Path, *, url: str | None = None
    ) -> MediaItem | None:
        """Download a track audio file by direct URL or YouTube search via yt-dlp."""
        async with self._semaphore:
            opts = self._build_ydl_opts(
                dest_dir,
                format_spec="bestaudio/best[acodec!=none]/best",
                extract_audio=True,
            )
            opts["noplaylist"] = True
            opts["playlist_items"] = "1"

            targets: list[str] = [url] if url else []
            searched = False
            if not targets:
                searched = True
                try:
                    targets.extend(
                        await asyncio.wait_for(
                            asyncio.to_thread(self._search_track_candidates_sync, query, 5),
                            timeout=20,
                        )
                    )
                except Exception as exc:
                    logger.debug("Track candidate search failed for '%s': %s", query, exc)

            if not targets:
                targets.append(f"ytsearch1:{query}")

            info: dict[str, Any] = {}
            idx = 0
            while idx < len(targets) and idx < 5:
                target = targets[idx]
                idx += 1
                try:
                    info = await asyncio.wait_for(
                        asyncio.to_thread(self._run_ytdlp_sync, target, opts),
                        timeout=self._settings.download_timeout_sec,
                    )
                    produced = [
                        p
                        for p in sorted(dest_dir.iterdir())
                        if p.is_file()
                        and p.suffix.lower() in _AUDIO_EXTS | _VIDEO_EXTS
                        and p.stat().st_size <= self._settings.max_file_size_bytes
                    ]
                    if produced:
                        break
                    for p in list(dest_dir.iterdir()):
                        if p.is_file():
                            p.unlink(missing_ok=True)
                except Exception as exc:
                    logger.warning(
                        "Track audio search/download failed for '%s' (%s): %s",
                        query,
                        target,
                        exc,
                    )
                    for p in list(dest_dir.iterdir()):
                        if p.is_file() and p.suffix.lower() in {".part", ".ytdl"}:
                            p.unlink(missing_ok=True)
                    info = {}
                    if not searched:
                        searched = True
                        try:
                            more = await asyncio.wait_for(
                                asyncio.to_thread(self._search_track_candidates_sync, query, 5),
                                timeout=20,
                            )
                            for cand in more:
                                if cand not in targets:
                                    targets.append(cand)
                        except Exception:
                            pass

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
