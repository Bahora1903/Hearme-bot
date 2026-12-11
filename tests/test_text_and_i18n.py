"""Tests for text helpers and i18n key parity across ru, uz, en."""

from __future__ import annotations

from bot.locales.en import STRINGS as EN_STRINGS
from bot.locales.i18n import t
from bot.locales.ru import STRINGS as RU_STRINGS
from bot.locales.uz import STRINGS as UZ_STRINGS
from bot.utils.text import escape_html, format_duration, split_text_chunks


def test_locale_keys_match() -> None:
    ru_keys = set(RU_STRINGS.keys())
    uz_keys = set(UZ_STRINGS.keys())
    en_keys = set(EN_STRINGS.keys())

    assert ru_keys == uz_keys
    assert ru_keys == en_keys


def test_translation_formatting() -> None:
    msg = t("ru", "welcome", bot_username="TinglaBot")
    assert "@TinglaBot" in msg
    assert "TikTok" in msg
    assert "Instagram" in msg


def test_split_text_chunks() -> None:
    text = "\n".join(f"Line {i} " + ("x" * 100) for i in range(60))
    chunks = split_text_chunks(text, max_length=1000)
    assert len(chunks) > 1
    assert all(len(c) <= 1000 for c in chunks)
    assert "\n".join(chunks) == text


def test_escape_and_duration() -> None:
    assert escape_html("<b>Rock & Roll</b>") == "&lt;b&gt;Rock &amp; Roll&lt;/b&gt;"
    assert format_duration(125) == "2:05"
    assert format_duration(3661) == "1:01:01"
