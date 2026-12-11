"""Tests for social media URL parsing and platform detection."""

from __future__ import annotations

import pytest

from bot.utils.url_parser import Platform, extract_supported_url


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
