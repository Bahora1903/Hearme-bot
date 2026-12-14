"""Tests for social media URL parsing and platform detection."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from bot.utils.url_parser import (
    Platform,
    extract_any_media_url,
    extract_media_url_from_message,
    extract_supported_url,
    is_public_http_url,
)


@pytest.mark.parametrize(
    ("text", "expected_platform", "expected_url"),
    [
        (
            "Check this reel: https://www.instagram.com/reel/ABC123/?igsh=xyz!",
            Platform.INSTAGRAM,
            "https://www.instagram.com/reel/ABC123/?igsh=xyz",
        ),
        (
            "https://vm.tiktok.com/ZM6abc123/",
            Platform.TIKTOK,
            "https://vm.tiktok.com/ZM6abc123/",
        ),
        (
            "https://youtube.com/shorts/dQw4w9WgXcQ?feature=share.",
            Platform.YOUTUBE,
            "https://youtube.com/shorts/dQw4w9WgXcQ?feature=share",
        ),
        (
            "https://youtu.be/dQw4w9WgXcQ",
            Platform.YOUTUBE,
            "https://youtu.be/dQw4w9WgXcQ",
        ),
        (
            "https://t.snapchat.com/abcd1234",
            Platform.SNAPCHAT,
            "https://t.snapchat.com/abcd1234",
        ),
        (
            "https://l.likee.video/v/xyz999",
            Platform.LIKEE,
            "https://l.likee.video/v/xyz999",
        ),
        (
            "https://pin.it/1a2b3c4d",
            Platform.PINTEREST,
            "https://pin.it/1a2b3c4d",
        ),
        (
            "https://www.threads.net/@user/post/C12345",
            Platform.THREADS,
            "https://www.threads.net/@user/post/C12345",
        ),
        (
            "https://threads.com/@user/post/C12345",
            Platform.THREADS,
            "https://threads.com/@user/post/C12345",
        ),
    ],
)
def test_extract_supported_url(
    text: str, expected_platform: Platform, expected_url: str
) -> None:
    parsed = extract_supported_url(text)
    assert parsed is not None
    assert parsed.platform == expected_platform
    assert parsed.url == expected_url


def test_extract_unsupported_url_returns_none() -> None:
    assert extract_supported_url("https://example.com/video.mp4") is None
    assert extract_supported_url("just a song title") is None
    assert extract_supported_url("") is None


def test_extract_any_media_url_and_ssrf_guard() -> None:
    direct = extract_any_media_url("Watch https://cdn.example.com/clips/demo.mp4?token=1")
    assert direct is not None
    assert direct.platform == Platform.DIRECT
    assert direct.url == "https://cdn.example.com/clips/demo.mp4?token=1"

    x_post = extract_any_media_url("https://x.com/user/status/123456")
    assert x_post is not None
    assert x_post.platform == Platform.TWITTER

    vk_vid = extract_any_media_url("https://vk.com/video-123_456")
    assert vk_vid is not None
    assert vk_vid.platform == Platform.VK

    web_vid = extract_any_media_url("https://example.org/watch/123")
    assert web_vid is not None
    assert web_vid.platform == Platform.WEB

    assert extract_any_media_url("http://127.0.0.1/video.mp4") is None
    assert extract_any_media_url("http://localhost:8080/test.mp4") is None
    assert not is_public_http_url("http://192.168.1.1/file.mp4")
    assert extract_any_media_url("just a song title") is None


def test_extract_media_url_from_text_link_entities() -> None:
    msg_text_link = SimpleNamespace(
        text="Watch this cool clip",
        entities=[SimpleNamespace(type="text_link", url="https://cdn.example.com/clip.mp4")],
        caption=None,
        caption_entities=None,
    )
    parsed = extract_media_url_from_message(msg_text_link)
    assert parsed is not None
    assert parsed.platform == Platform.DIRECT
    assert parsed.url == "https://cdn.example.com/clip.mp4"

    msg_caption_link = SimpleNamespace(
        text=None,
        entities=None,
        caption="Open video",
        caption_entities=[
            SimpleNamespace(type="text_link", url="https://example.org/watch/42")
        ],
    )
    parsed_cap = extract_media_url_from_message(msg_caption_link)
    assert parsed_cap is not None
    assert parsed_cap.platform == Platform.WEB
    assert parsed_cap.url == "https://example.org/watch/42"

    msg_private_ssrf = SimpleNamespace(
        text="Internal",
        entities=[SimpleNamespace(type="text_link", url="http://127.0.0.1/secret.mp4")],
        caption=None,
        caption_entities=None,
    )
    assert extract_media_url_from_message(msg_private_ssrf) is None
