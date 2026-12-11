"""URL parsing and platform detection for supported social media networks."""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum
from urllib.parse import urlparse


class Platform(StrEnum):
    INSTAGRAM = "Instagram"
    TIKTOK = "TikTok"
    YOUTUBE = "YouTube"
    SNAPCHAT = "Snapchat"
    LIKEE = "Likee"
    PINTEREST = "Pinterest"
    THREADS = "Threads"


@dataclass(frozen=True, slots=True)
class ParsedMediaUrl:
    platform: Platform
    url: str


_URL_RE = re.compile(r"https?://[^\s<>\"']+", re.IGNORECASE)

_DOMAIN_PLATFORM_MAP: tuple[tuple[tuple[str, ...], Platform], ...] = (
    (("instagram.com", "instagr.am", "ddinstagram.com"), Platform.INSTAGRAM),
    (("tiktok.com", "vt.tiktok.com", "vm.tiktok.com"), Platform.TIKTOK),
    (("youtube.com", "youtu.be", "music.youtube.com"), Platform.YOUTUBE),
    (("snapchat.com", "t.snapchat.com", "story.snapchat.com"), Platform.SNAPCHAT),
    (("likee.video", "l.likee.video", "like.video"), Platform.LIKEE),
    (("pinterest.com", "pinterest.ru", "pin.it"), Platform.PINTEREST),
    (("threads.net", "threads.com"), Platform.THREADS),
)


def _clean_url(raw_url: str) -> str:
    return raw_url.rstrip(".,;:!?)\"]'")


def detect_platform(url: str) -> Platform | None:
    """Identify the social platform from a URL host."""
    try:
        host = (urlparse(url).hostname or "").lower()
    except ValueError:
        return None
    if not host:
        return None
    if host.startswith("www."):
        host = host[4:]

    for domains, platform in _DOMAIN_PLATFORM_MAP:
        for domain in domains:
            if host == domain or host.endswith(f".{domain}"):
                return platform
    return None


def extract_supported_url(text: str) -> ParsedMediaUrl | None:
    """Return the first supported social media URL found in text, or None."""
    if not text:
        return None
    for match in _URL_RE.finditer(text):
        candidate = _clean_url(match.group(0))
        platform = detect_platform(candidate)
        if platform is not None:
            return ParsedMediaUrl(platform=platform, url=candidate)
    return None
