"""Tests for music track search (YouTube + iTunes fallback) and audio download."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from bot.config import Settings
from bot.services.downloader import MediaDownloader
from bot.services.ffmpeg_tools import FFmpegTools
from bot.services.shazam import ShazamService, _split_artist_title


class _FakeJsonResp:
    def __init__(self, payload: object, status: int = 200) -> None:
        self._payload = payload
        self.status = status

    async def json(self, content_type=None) -> object:
        return self._payload

    async def __aenter__(self) -> _FakeJsonResp:
        return self

    async def __aexit__(self, *args: object) -> None:
        return None


def test_split_artist_title_cleans_noise() -> None:
    artist, title = _split_artist_title(
        "Miyagi & Andy Panda - Minor (Official Audio) [Lyrics]",
        "MiyagiChannel",
    )
    assert artist == "Miyagi & Andy Panda"
    assert title == "Minor"


async def test_search_tracks_uses_youtube_and_sets_audio_url() -> None:
    fake_entries = [
        {
            "id": "ZZMj3GjGTVU",
            "title": "Miyagi & Andy Panda - Minor (Official Audio)",
            "duration": 176,
            "webpage_url": "https://www.youtube.com/watch?v=ZZMj3GjGTVU",
            "thumbnails": [{"url": "https://i.ytimg.com/vi/ZZMj3GjGTVU/hqdefault.jpg"}],
        },
        {
            "id": "too_long",
            "title": "2 Hour Mix",
            "duration": 7200,
            "webpage_url": "https://www.youtube.com/watch?v=too_long",
        },
    ]
    session = SimpleNamespace(get=lambda *a, **kw: _FakeJsonResp({}))
    service = ShazamService(session)  # type: ignore[arg-type]

    with patch.object(ShazamService, "_ytdlp_search_sync", return_value=fake_entries):
        tracks = await service.search_tracks("Miyagi Minor", limit=5)

    assert len(tracks) == 1
    assert tracks[0].artist == "Miyagi & Andy Panda"
    assert tracks[0].title == "Minor"
    assert tracks[0].audio_url == "https://www.youtube.com/watch?v=ZZMj3GjGTVU"
    assert tracks[0].duration == 176


async def test_search_tracks_falls_back_to_itunes_when_youtube_empty() -> None:
    itunes_payload = {
        "results": [
            {
                "trackId": 12345,
                "trackName": "Blinding Lights",
                "artistName": "The Weeknd",
                "collectionName": "After Hours",
                "trackTimeMillis": 200000,
                "artworkUrl100": "https://is1-ssl.mzstatic.com/cover.jpg",
            }
        ]
    }
    session = SimpleNamespace(get=lambda *a, **kw: _FakeJsonResp(itunes_payload))
    service = ShazamService(session)  # type: ignore[arg-type]

    with patch.object(ShazamService, "_ytdlp_search_sync", return_value=[]):
        tracks = await service.search_tracks("Blinding Lights", limit=5)

    assert len(tracks) == 1
    assert tracks[0].title == "Blinding Lights"
    assert tracks[0].artist == "The Weeknd"
    assert tracks[0].track_key == "itunes_12345"


async def test_download_track_audio_prefers_direct_url(tmp_path: Path) -> None:
    seen_targets: list[str] = []

    def _fake_ydl_sync(target: str, opts: dict) -> dict:
        seen_targets.append(target)
        (tmp_path / "01_track.mp3").write_bytes(b"MP3DATA")
        return {"title": "Exact Song", "duration": 180}

    session = SimpleNamespace(get=lambda *a, **kw: _FakeJsonResp({}))
    downloader = MediaDownloader(Settings(), session, FFmpegTools())  # type: ignore[arg-type]

    with patch.object(MediaDownloader, "_run_ytdlp_sync", side_effect=_fake_ydl_sync):
        item = await downloader.download_track_audio(
            "Miyagi - Minor",
            tmp_path,
            url="https://www.youtube.com/watch?v=ZZMj3GjGTVU",
        )

    assert item is not None
    assert item.media_type == "audio"
    assert seen_targets == ["https://www.youtube.com/watch?v=ZZMj3GjGTVU"]


async def test_download_track_audio_falls_back_across_candidates_on_403(
    tmp_path: Path,
) -> None:
    attempted: list[str] = []

    def _fake_ydl_sync(target: str, opts: dict) -> dict:
        attempted.append(target)
        assert "ext=m4a" not in opts["format"]
        if "bad_403" in target:
            raise RuntimeError("HTTP Error 403: Forbidden")
        (tmp_path / "01_ok.mp3").write_bytes(b"OK_MP3")
        return {"title": "APT.", "duration": 173}

    session = SimpleNamespace(get=lambda *a, **kw: _FakeJsonResp({}))
    downloader = MediaDownloader(Settings(), session, FFmpegTools())  # type: ignore[arg-type]

    with (
        patch.object(
            MediaDownloader,
            "_search_track_candidates_sync",
            return_value=[
                "https://www.youtube.com/watch?v=bad_403",
                "https://www.youtube.com/watch?v=ekr2nIex040",
            ],
        ),
        patch.object(MediaDownloader, "_run_ytdlp_sync", side_effect=_fake_ydl_sync),
    ):
        item = await downloader.download_track_audio("ROSÉ & Bruno Mars - APT.", tmp_path)

    assert item is not None
    assert item.file_path.name == "01_ok.mp3"
    assert attempted == [
        "https://www.youtube.com/watch?v=bad_403",
        "https://www.youtube.com/watch?v=ekr2nIex040",
    ]

