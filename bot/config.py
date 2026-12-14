"""Application configuration loaded from environment variables."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed runtime settings for TinglaBot."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    bot_token: str = ""
    bot_username: str = "TinglaBot"
    admin_ids: list[int] = Field(default_factory=list)

    run_mode: Literal["polling", "webhook"] = "polling"
    webhook_base_url: str = ""
    webhook_path: str = "/webhook"
    webhook_secret: str = ""
    webhook_host: str = "0.0.0.0"
    webhook_port: int = 8080

    database_path: str = "data/tinglabot.db"
    temp_dir: str = "temp"

    ffmpeg_path: str = "ffmpeg"
    ffprobe_path: str = "ffprobe"
    ytdlp_cookies_file: str = ""
    proxy_url: str = ""
    local_bot_api_url: str = ""

    kinopoisk_api_key: str = ""
    tmdb_api_key: str = ""
    omdb_api_key: str = ""

    max_file_size_mb: int = 49
    free_daily_downloads: int = 15
    free_daily_shazam: int = 15
    max_concurrent_downloads: int = 5
    max_concurrent_ffmpeg: int = 3
    download_timeout_sec: int = 120
    ffmpeg_timeout_sec: int = 90
    charts_cache_ttl_sec: int = 3600

    enable_test_payments: bool = True
    plus_price_1m_stars: int = 100
    plus_price_3m_stars: int = 250
    plus_price_12m_stars: int = 800

    log_level: str = "INFO"

    @field_validator("admin_ids", mode="before")
    @classmethod
    def _parse_admin_ids(cls, value: object) -> list[int]:
        if value is None or value == "":
            return []
        if isinstance(value, int):
            return [value]
        if isinstance(value, str):
            return [int(item.strip()) for item in value.split(",") if item.strip()]
        if isinstance(value, list):
            return [int(item) for item in value]
        return []

    @property
    def max_file_size_bytes(self) -> int:
        return self.max_file_size_mb * 1024 * 1024

    @property
    def temp_path(self) -> Path:
        return Path(self.temp_dir)

    @property
    def db_path(self) -> Path:
        return Path(self.database_path)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
