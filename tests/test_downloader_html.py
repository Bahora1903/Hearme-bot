"""Tests for HTML video link parsing, streaming fallback, and SupportedUrlFilter."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from aiogram.enums import ChatType

from bot.config import Settings
from bot.routers.downloader import SupportedUrlFilter
from bot.services.base import DownloadError, FileTooLargeError, MediaItem, PrivateMediaError
from bot.services.downloader import MediaDownloader, _HtmlMediaParser
from bot.services.ffmpeg_tools import FFmpegTools
from bot.utils.url_parser import Platform


class _FakeContent:
    def __init__(self, data: bytes) -> None:
        self._data = data

    async def read(self, n: int = -1) -> bytes:
        return self._data if n < 0 else self._data[:n]

    async def iter_chunked(self, size: int):
        for start in range(0, len(self._data), size):
            yield self._data[start : start + size]


class _FakeResponse:
    def __init__(
        self,
        url: str,
        body: bytes,
        *,
        status: int = 200,
        content_type: str = "text/html",
        content_length: int | None = None,
    ) -> None:
        self.url = url
        self.status = status
        self.headers = {"Content-Type": content_type}
        self.content_length = content_length if content_length is not None else len(body)
        self.charset = "utf-8"
        self.content = _FakeContent(body)

    async def __aenter__(self) -> _FakeResponse:
        return self

    async def __aexit__(self, *args: object) -> None:
        return None


def test_html_media_parser_extracts_reversed_meta_video_sources_and_json_ld() -> None:
    html_doc = """
    <html>
      <head>
        <title>Page Fallback Title</title>
        <meta content="Sample Video Title" property="og:title">
        <meta content="https://example.com/embed/player" property="og:video">
        <meta content="/cdn/clip.mp4" property="og:video:secure_url">
        <meta name="twitter:player:stream" content="https://cdn.example.com/stream.mp4">
        <meta content="http://127.0.0.1/blocked.mp4" property="og:video">
        <script type="application/ld+json">
          {"@type": "VideoObject", "contentUrl": "https://cdn.example.com/ld.mp4"}
        </script>
      </head>
      <body>
        <video src="/assets/inline.mp4">
          <source src="/assets/source.webm" type="video/webm">
        </video>
      </body>
    </html>
    """
    parser = _HtmlMediaParser("https://example.com/watch/123")
    parser.feed(html_doc)
    parser.close()

    assert parser.title == "Sample Video Title"
    assert "https://example.com/cdn/clip.mp4" in parser.video_urls
    assert "https://cdn.example.com/stream.mp4" in parser.video_urls
    assert "https://cdn.example.com/ld.mp4" in parser.video_urls
    assert "https://example.com/assets/inline.mp4" in parser.video_urls
    assert "https://example.com/assets/source.webm" in parser.video_urls
    assert all("127.0.0.1" not in u for u in parser.video_urls)


async def test_opengraph_fallback_skips_html_embed_and_downloads_video(
    tmp_path: Path,
) -> None:
    page_html = b"""
    <html>
      <head>
        <meta content="Cool Web Video" property="og:title">
        <meta property="og:video" content="https://example.com/embed/1">
        <meta property="og:image" content="https://example.com/thumb.jpg">
      </head>
      <body>
        <video><source src="/media/real.mp4" type="video/mp4"></video>
      </body>
    </html>
    """
    responses = {
        "https://example.com/post/1": _FakeResponse(
            "https://example.com/post/1", page_html, content_type="text/html; charset=utf-8"
        ),
        "https://example.com/embed/1": _FakeResponse(
            "https://example.com/embed/1", b"<html>player</html>", content_type="text/html"
        ),
        "https://example.com/media/real.mp4": _FakeResponse(
            "https://example.com/media/real.mp4", b"FAKE_MP4_BYTES", content_type="video/mp4"
        ),
    }

    fake_session = SimpleNamespace(
        get=lambda url, **kwargs: responses[url],
    )
    downloader = MediaDownloader(Settings(), fake_session, FFmpegTools())  # type: ignore[arg-type]
    downloader._try_ytdlp_download = AsyncMock(return_value=(None, [], None))  # type: ignore[method-assign]

    res = await downloader.download_media("https://example.com/post/1", Platform.WEB, tmp_path)
    assert res.title == "Cool Web Video"
    assert len(res.items) == 1
    assert res.items[0].media_type == "video"
    assert res.items[0].file_path.read_bytes() == b"FAKE_MP4_BYTES"


async def test_opengraph_fallback_handles_octet_stream_without_extension(
    tmp_path: Path,
) -> None:
    page_html = b'<html><body><video src="https://cdn.example.com/stream?id=99"></video></body></html>'
    responses = {
        "https://example.com/stream-page": _FakeResponse(
            "https://example.com/stream-page", page_html, content_type="text/html"
        ),
        "https://cdn.example.com/stream?id=99": _FakeResponse(
            "https://cdn.example.com/stream?id=99",
            b"OCTET_VIDEO",
            content_type="application/octet-stream",
        ),
    }
    fake_session = SimpleNamespace(get=lambda url, **kwargs: responses[url])
    downloader = MediaDownloader(Settings(), fake_session, FFmpegTools())  # type: ignore[arg-type]
    downloader._try_ytdlp_download = AsyncMock(return_value=(None, [], None))  # type: ignore[method-assign]

    res = await downloader.download_media("https://example.com/stream-page", Platform.WEB, tmp_path)
    assert len(res.items) == 1
    assert res.items[0].media_type == "video"
    assert res.items[0].file_path.suffix == ".mp4"


async def test_opengraph_fallback_enforces_size_limit(tmp_path: Path) -> None:
    page_html = b'<html><body><video src="https://cdn.example.com/huge.mp4"></video></body></html>'
    responses = {
        "https://example.com/huge": _FakeResponse(
            "https://example.com/huge", page_html, content_type="text/html"
        ),
        "https://cdn.example.com/huge.mp4": _FakeResponse(
            "https://cdn.example.com/huge.mp4",
            b"x" * 1024,
            content_type="video/mp4",
            content_length=100 * 1024 * 1024,
        ),
    }
    fake_session = SimpleNamespace(get=lambda url, **kwargs: responses[url])
    downloader = MediaDownloader(
        Settings(max_file_size_mb=49), fake_session, FFmpegTools()  # type: ignore[arg-type]
    )
    downloader._try_ytdlp_download = AsyncMock(return_value=(None, [], None))  # type: ignore[method-assign]

    with pytest.raises(FileTooLargeError):
        await downloader.download_media("https://example.com/huge", Platform.WEB, tmp_path)


async def test_supported_url_filter_private_group_and_text_link() -> None:
    flt = SupportedUrlFilter()
    cfg = Settings(bot_username="TinglaBot")

    private_web = SimpleNamespace(
        chat=SimpleNamespace(type=ChatType.PRIVATE),
        text="https://example.org/article-with-video",
        entities=None,
        caption=None,
        caption_entities=None,
        reply_to_message=None,
    )
    assert await flt(private_web, cfg) == {
        "parsed_url": pytest.importorskip("bot.utils.url_parser").ParsedMediaUrl(
            platform=Platform.WEB, url="https://example.org/article-with-video"
        )
    }

    group_web_unprompted = SimpleNamespace(
        chat=SimpleNamespace(type=ChatType.GROUP),
        text="https://example.org/article",
        entities=None,
        caption=None,
        caption_entities=None,
        reply_to_message=None,
    )
    assert await flt(group_web_unprompted, cfg) is False

    group_web_mentioned = SimpleNamespace(
        chat=SimpleNamespace(type=ChatType.SUPERGROUP),
        text="@TinglaBot https://example.org/video-page",
        entities=None,
        caption=None,
        caption_entities=None,
        reply_to_message=None,
    )
    matched = await flt(group_web_mentioned, cfg)
    assert isinstance(matched, dict)
    assert matched["parsed_url"].platform == Platform.WEB

    private_text_link = SimpleNamespace(
        chat=SimpleNamespace(type=ChatType.PRIVATE),
        text="Download clip",
        entities=[SimpleNamespace(type="text_link", url="https://cdn.example.com/video.mp4")],
        caption=None,
        caption_entities=None,
        reply_to_message=None,
    )
    matched_tl = await flt(private_text_link, cfg)
    assert isinstance(matched_tl, dict)
    assert matched_tl["parsed_url"].platform == Platform.DIRECT


def test_classify_ydl_error_distinguishes_format_and_403_from_private() -> None:
    fmt_err = MediaDownloader._classify_ydl_error(
        Exception("ERROR: [youtube] abc: Requested format is not available. Use --list-formats")
    )
    assert type(fmt_err) is DownloadError

    err_403 = MediaDownloader._classify_ydl_error(
        Exception("ERROR: unable to download video data: HTTP Error 403: Forbidden")
    )
    assert type(err_403) is DownloadError

    priv_err = MediaDownloader._classify_ydl_error(
        Exception("ERROR: [youtube] abc: Private video. Sign in if you've been granted access")
    )
    assert type(priv_err) is PrivateMediaError

    unavail_err = MediaDownloader._classify_ydl_error(
        Exception("ERROR: [youtube] abc: Video unavailable")
    )
    assert type(unavail_err) is PrivateMediaError

    err_404 = MediaDownloader._classify_ydl_error(Exception("ERROR: HTTP Error 404: Not Found"))
    assert type(err_404) is PrivateMediaError

    bot_err = MediaDownloader._classify_ydl_error(
        Exception("ERROR: [youtube] abc: Sign in to confirm you're not a bot")
    )
    assert type(bot_err) is PrivateMediaError


def test_build_ydl_opts_playlist_detection_and_no_forced_ua(tmp_path: Path, monkeypatch) -> None:
    assert MediaDownloader._is_playlist_url("https://www.youtube.com/watch?v=abc&list=PL123") is False
    assert MediaDownloader._is_playlist_url("https://www.youtube.com/playlist?list=PL123") is True

    monkeypatch.setattr("bot.services.downloader.shutil.which", lambda name: "/usr/bin/node" if name == "node" else None)
    downloader = MediaDownloader(Settings(), SimpleNamespace(), FFmpegTools())  # type: ignore[arg-type]
    opts = downloader._build_ydl_opts(tmp_path, format_spec="best")
    assert "http_headers" not in opts
    assert opts["noplaylist"] is True
    assert opts["js_runtimes"] == {"node": {"path": "/usr/bin/node"}}
    assert opts["remote_components"] == ["ejs:github"]


async def test_youtube_download_retries_android_client_and_lower_quality(tmp_path: Path) -> None:
    downloader = MediaDownloader(
        Settings(max_file_size_mb=1),
        SimpleNamespace(get=lambda *a, **kw: None),  # type: ignore[arg-type]
        FFmpegTools(),
    )
    calls: list[tuple[str, dict | None]] = []

    async def _fake_try(
        url: str, dest_dir: Path, quality: str, *, extractor_args=None
    ) -> tuple[str | None, list[MediaItem], Exception | None]:
        calls.append((quality, extractor_args))
        if extractor_args is None:
            return None, [], PrivateMediaError("Sign in to confirm you're not a bot")
        if quality == "best":
            big = dest_dir / "big.mp4"
            big.write_bytes(b"x" * (2 * 1024 * 1024))
            return "Big Trailer", [MediaItem(file_path=big, media_type="video")], None
        small = dest_dir / "small.mp4"
        small.write_bytes(b"ok")
        return "Trailer 720p", [MediaItem(file_path=small, media_type="video")], None

    downloader._try_ytdlp_download = _fake_try  # type: ignore[method-assign]
    res = await downloader.download_media(
        "https://www.youtube.com/watch?v=YoHD9XEInc0",
        Platform.YOUTUBE,
        tmp_path,
        quality="best",
    )
    assert res.title == "Trailer 720p"
    assert len(res.items) == 1
    assert res.items[0].file_path.name == "small.mp4"
    assert calls == [
        ("best", None),
        ("best", {"youtube": {"player_client": ["android_vr"]}}),
        ("720", {"youtube": {"player_client": ["android_vr"]}}),
    ]


def test_collect_media_items_ignores_unmerged_split_fragments(tmp_path: Path) -> None:
    (tmp_path / "01_abc.f140.m4a").write_bytes(b"audio-frag")
    (tmp_path / "01_abc.f140-7.m4a").write_bytes(b"audio-frag2")
    (tmp_path / "01_abc.mp4").write_bytes(b"merged-video")

    downloader = MediaDownloader(Settings(), SimpleNamespace(), FFmpegTools())  # type: ignore[arg-type]
    items = downloader._collect_media_items(tmp_path, "Trailer")
    assert [i.file_path.name for i in items] == ["01_abc.mp4"]
