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
    audio_url: str | None = None


@dataclass(slots=True)
class ChartTrack:
    rank: int
    track_key: str
    title: str
    artist: str
    cover_url: str | None = None
    preview_url: str | None = None


@dataclass(slots=True)
class MovieInfo:
    movie_key: str
    title: str
    original_title: str | None = None
    year: str | None = None
    kind: str | None = None
    genres: list[str] = field(default_factory=list)
    director: str | None = None
    actors: list[str] = field(default_factory=list)
    rating_kp: str | None = None
    rating_imdb: str | None = None
    rating_tmdb: str | None = None
    duration_min: int | None = None
    countries: list[str] = field(default_factory=list)
    description: str | None = None
    poster_url: str | None = None
    imdb_id: str | None = None
    kp_id: str | None = None
    tmdb_id: str | None = None
    kinopoisk_url: str | None = None
    imdb_url: str | None = None
    trailer_url: str | None = None
    source: str = "imdb"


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
        self, query: str, dest_dir: Path, *, url: str | None = None
    ) -> MediaItem | None: ...


class MusicRecognizerProtocol(Protocol):
    async def recognize_file(self, audio_path: Path) -> TrackInfo | None: ...

    async def search_tracks(self, query: str, limit: int = 8) -> list[TrackInfo]: ...

    async def get_lyrics(
        self, artist: str, title: str, track_key: str | None = None
    ) -> str | None: ...


class ChartsProviderProtocol(Protocol):
    async def get_chart(self, chart_type: Literal["top", "new"]) -> list[ChartTrack]: ...
