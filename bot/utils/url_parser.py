"""URL parsing and platform detection for social networks and direct video links."""

from __future__ import annotations

import ipaddress
import re
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any
from urllib.parse import urlparse


class Platform(StrEnum):
    INSTAGRAM = "Instagram"
    TIKTOK = "TikTok"
    YOUTUBE = "YouTube"
    SNAPCHAT = "Snapchat"
    LIKEE = "Likee"
    PINTEREST = "Pinterest"
    THREADS = "Threads"
    TWITTER = "X"
    VK = "VK"
    REDDIT = "Reddit"
    FACEBOOK = "Facebook"
    VIMEO = "Vimeo"
    TWITCH = "Twitch"
    DIRECT = "Direct"
    WEB = "Web"


@dataclass(frozen=True, slots=True)
class ParsedMediaUrl:
    platform: Platform
    url: str


_URL_RE = re.compile(r"https?://[^\s<>\"']+", re.IGNORECASE)

_CORE_DOMAIN_PLATFORM_MAP: tuple[tuple[tuple[str, ...], Platform], ...] = (
    (("instagram.com", "instagr.am", "ddinstagram.com"), Platform.INSTAGRAM),
    (("tiktok.com", "vt.tiktok.com", "vm.tiktok.com"), Platform.TIKTOK),
    (("youtube.com", "youtu.be", "music.youtube.com"), Platform.YOUTUBE),
    (("snapchat.com", "t.snapchat.com", "story.snapchat.com"), Platform.SNAPCHAT),
    (("likee.video", "l.likee.video", "like.video"), Platform.LIKEE),
    (("pinterest.com", "pinterest.ru", "pin.it"), Platform.PINTEREST),
    (("threads.net", "threads.com"), Platform.THREADS),
)

_EXTRA_DOMAIN_PLATFORM_MAP: tuple[tuple[tuple[str, ...], Platform], ...] = (
    (("x.com", "twitter.com", "fxtwitter.com", "vxtwitter.com"), Platform.TWITTER),
    (("vk.com", "vkvideo.ru", "vk.ru"), Platform.VK),
    (("reddit.com", "redd.it", "v.redd.it"), Platform.REDDIT),
    (("facebook.com", "fb.watch", "fb.com"), Platform.FACEBOOK),
    (("vimeo.com", "player.vimeo.com"), Platform.VIMEO),
    (("twitch.tv", "clips.twitch.tv"), Platform.TWITCH),
)

_DIRECT_VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".webm", ".mkv", ".avi"}


def _clean_url(raw_url: str) -> str:
    return raw_url.rstrip(".,;:!?)\"]'")


def _extract_host(url: str) -> str | None:
    try:
        host = (urlparse(url).hostname or "").lower()
    except ValueError:
        return None
    if not host:
        return None
    if host.startswith("www."):
        host = host[4:]
    return host


def is_public_http_url(url: str) -> bool:
    """Validate HTTP(S) URL and reject localhost / private network addresses."""
    try:
        parsed = urlparse(url)
    except ValueError:
        return False
    if parsed.scheme.lower() not in {"http", "https"}:
        return False
    host = (parsed.hostname or "").lower()
    if not host or host == "localhost" or host.endswith(".local"):
        return False
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            return False
    except ValueError:
        if "." not in host:
            return False
    return True


def _match_domains(
    host: str, domain_map: tuple[tuple[tuple[str, ...], Platform], ...]
) -> Platform | None:
    for domains, platform in domain_map:
        for domain in domains:
            if host == domain or host.endswith(f".{domain}"):
                return platform
    return None


def detect_platform(url: str) -> Platform | None:
    """Identify one of the 7 core social platforms from a URL host."""
    host = _extract_host(url)
    if not host:
        return None
    return _match_domains(host, _CORE_DOMAIN_PLATFORM_MAP)


def detect_any_platform(url: str) -> Platform | None:
    """Identify core platforms, extra video networks, direct video files, or generic web URLs."""
    if not is_public_http_url(url):
        return None
    host = _extract_host(url)
    if not host:
        return None
    core = _match_domains(host, _CORE_DOMAIN_PLATFORM_MAP)
    if core is not None:
        return core
    extra = _match_domains(host, _EXTRA_DOMAIN_PLATFORM_MAP)
    if extra is not None:
        return extra
    suffix = Path(urlparse(url).path).suffix.lower()
    if suffix in _DIRECT_VIDEO_EXTS:
        return Platform.DIRECT
    return Platform.WEB


def extract_supported_url(text: str) -> ParsedMediaUrl | None:
    """Return the first supported core social media URL found in text, or None."""
    if not text:
        return None
    for match in _URL_RE.finditer(text):
        candidate = _clean_url(match.group(0))
        platform = detect_platform(candidate)
        if platform is not None:
            return ParsedMediaUrl(platform=platform, url=candidate)
    return None


def extract_any_media_url(text: str) -> ParsedMediaUrl | None:
    """Return the first public media/video URL (social, direct file, or web) in text."""
    if not text:
        return None
    for match in _URL_RE.finditer(text):
        candidate = _clean_url(match.group(0))
        platform = detect_any_platform(candidate)
        if platform is not None:
            return ParsedMediaUrl(platform=platform, url=candidate)
    return None


def extract_media_url_from_text_and_entities(
    text: str | None, entities: Sequence[Any] | None = None
) -> ParsedMediaUrl | None:
    """Extract a public media URL from plain text or Telegram text_link entities."""
    if text:
        found = extract_any_media_url(text)
        if found is not None:
            return found

    if not entities:
        return None

    for entity in entities:
        etype = getattr(entity, "type", None)
        if etype == "text_link":
            raw_url = getattr(entity, "url", None)
            if not raw_url:
                continue
            candidate = _clean_url(str(raw_url).strip())
            platform = detect_any_platform(candidate)
            if platform is not None:
                return ParsedMediaUrl(platform=platform, url=candidate)
    return None


def extract_media_url_from_message(message: Any) -> ParsedMediaUrl | None:
    """Extract a media URL from a Telegram message's text, caption, or hyperlink entities."""
    if message is None:
        return None
    found = extract_media_url_from_text_and_entities(
        getattr(message, "text", None),
        getattr(message, "entities", None),
    )
    if found is not None:
        return found
    return extract_media_url_from_text_and_entities(
        getattr(message, "caption", None),
        getattr(message, "caption_entities", None),
    )
