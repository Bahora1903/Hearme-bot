"""Utility helpers."""

from bot.utils.loading import LoadingIndicator, loading_indicator, safe_edit_or_answer
from bot.utils.temp_files import temp_task_dir
from bot.utils.text import (
    escape_html,
    format_duration,
    format_platform_badge,
    split_text_chunks,
    truncate_text,
)
from bot.utils.url_parser import (
    Platform,
    ParsedMediaUrl,
    extract_any_media_url,
    extract_media_url_from_message,
    extract_media_url_from_text_and_entities,
    extract_supported_url,
)

__all__ = [
    "LoadingIndicator",
    "ParsedMediaUrl",
    "Platform",
    "escape_html",
    "extract_any_media_url",
    "extract_media_url_from_message",
    "extract_media_url_from_text_and_entities",
    "extract_supported_url",
    "format_duration",
    "format_platform_badge",
    "loading_indicator",
    "safe_edit_or_answer",
    "split_text_chunks",
    "temp_task_dir",
    "truncate_text",
]
