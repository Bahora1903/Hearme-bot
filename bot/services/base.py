"""Service layer interfaces, DTOs, and domain exceptions."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, Protocol

from bot.utils.url_parser import Platform


class DownloadError(Exception):
    """Base error during media download."""


class PrivateMediaError(DownloadError):
    """Raised when media is private, deleted, or requires authentication."""


class FileTooLargeError(DownloadError):
    """Raised when media exceeds Telegram upload limits."""

    def __init__(self, size_bytes: int, limit_bytes: int) -> None:
        self.size_bytes = size_bytes
        self.limit_bytes = limit_bytes
        super().__init__(f"File size {size_bytes} exceeds limit {limit_bytes}")


class FFmpegMissingError(RuntimeError):
    """Raised when ffmpeg binary is not available."""


class FFmpegProcessError(RuntimeError):
    """Raised when an ffmpeg command fails or times out."""


@dataclass(slots=True)
class MediaItem:
    file_path: Path
    media_type: Literal["video", "photo", "audio"]
    title: str = "Media"
    duration: int | None = None
    width: int | None = None
    height: int | None = None


@dataclass(slots=True)
class DownloadResult:
    platform: Platform
    source_url: str
    title: str
    items: list[MediaItem] = field(default_factory=list)
    audio_path: Path | None = None


@dataclass(slots=True)
class TrackInfo:
    track_key: str
    title: str
    artist: str
    album: str | None = None
    duration: int | None = None
    cover_url: str | None = None
    preview_url: str | None = None
    lyrics: str | None = None
    shazam_url: str | None = None


@dataclass(slots=True)
class ChartTrack:
    rank: int
    track_key: str
    title: str
    artist: str
    cover_url: str | None = None
    preview_url: str | None = None


@dataclass(frozen=True, slots=True)
class PlanOption:
    code: str
    days: int
    stars: int


class DownloaderProtocol(Protocol):
    async def download_media(
        self,
        url: str,
        platform: Platform,
        dest_dir: Path,
        *,
        quality: str = "best",
        include_audio: bool = False,
    ) -> DownloadResult: ...

    async def download_audio_from_url(
        self, url: str, platform: Platform, dest_dir: Path
    ) -> MediaItem: ...

    async def download_track_audio(
        self, query: str, dest_dir: Path
    ) -> MediaItem | None: ...


class MusicRecognizerProtocol(Protocol):
    async def recognize_file(self, audio_path: Path) -> TrackInfo | None: ...

    async def search_tracks(self, query: str, limit: int = 8) -> list[TrackInfo]: ...

    async def get_lyrics(
        self, artist: str, title: str, track_key: str | None = None
    ) -> str | None: ...


class ChartsProviderProtocol(Protocol):
    async def get_chart(self, chart_type: Literal["top", "new"]) -> list[ChartTrack]: ...
