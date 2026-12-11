"""Text formatting, escaping, and message splitting helpers."""

from __future__ import annotations

import html


def escape_html(value: str) -> str:
    """Escape HTML special characters for Telegram HTML parse mode."""
    return html.escape(value, quote=False)


def truncate_text(value: str, max_length: int = 60) -> str:
    """Collapse whitespace/newlines and truncate cleanly with an ellipsis."""
    cleaned = " ".join(value.split())
    if len(cleaned) <= max_length:
        return cleaned
    if max_length <= 1:
        return cleaned[:max_length]
    return cleaned[: max_length - 1].rstrip() + "…"


_PLATFORM_LABELS: dict[str, str] = {
    "instagram": "📸 Instagram",
    "tiktok": "🎵 TikTok",
    "youtube": "▶️ YouTube",
    "snapchat": "👻 Snapchat",
    "likee": "✨ Likee",
    "pinterest": "📌 Pinterest",
    "threads": "🧵 Threads",
    "x": "𝕏 X (Twitter)",
    "vk": "🎬 VK",
    "reddit": "🟠 Reddit",
    "facebook": "📘 Facebook",
    "vimeo": "🎞 Vimeo",
    "twitch": "💜 Twitch",
    "direct": "🎞 Direct Video",
    "web": "🌐 Web",
}


def format_platform_badge(platform: str) -> str:
    """Format a social platform slug into a readable badge with icon."""
    return _PLATFORM_LABELS.get(platform.lower(), platform.capitalize())


def format_duration(seconds: int | None) -> str:
    """Format seconds into MM:SS."""
    if not seconds or seconds <= 0:
        return "0:00"
    mins, secs = divmod(int(seconds), 60)
    hours, mins = divmod(mins, 60)
    if hours:
        return f"{hours}:{mins:02d}:{secs:02d}"
    return f"{mins}:{secs:02d}"


def split_text_chunks(text: str, max_length: int = 3900) -> list[str]:
    """Split long text (e.g., song lyrics) cleanly along line boundaries."""
    if len(text) <= max_length:
        return [text]

    chunks: list[str] = []
    current_lines: list[str] = []
    current_len = 0

    for line in text.splitlines():
        line_len = len(line) + 1
        if current_len + line_len > max_length and current_lines:
            chunks.append("\n".join(current_lines))
            current_lines = []
            current_len = 0

        if len(line) > max_length:
            for start in range(0, len(line), max_length):
                chunks.append(line[start : start + max_length])
        else:
            current_lines.append(line)
            current_len += line_len

    if current_lines:
        chunks.append("\n".join(current_lines))
    return chunks
