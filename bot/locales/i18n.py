"""Simple dictionary-based i18n helper."""

from __future__ import annotations

from bot.locales.en import STRINGS as EN_STRINGS
from bot.locales.ru import STRINGS as RU_STRINGS
from bot.locales.uz import STRINGS as UZ_STRINGS

SUPPORTED_LANGUAGES: dict[str, str] = {
    "ru": "🇷🇺 Русский",
    "uz": "🇺🇿 O'zbekcha",
    "en": "🇺🇸 English",
}

_LOCALES: dict[str, dict[str, str]] = {
    "ru": RU_STRINGS,
    "uz": UZ_STRINGS,
    "en": EN_STRINGS,
}


def t(lang: str, key: str, **kwargs: object) -> str:
    """Translate a message key in the requested language with safe fallback to Russian."""
    table = _LOCALES.get(lang, RU_STRINGS)
    template = table.get(key) or RU_STRINGS.get(key) or key
    if kwargs:
        try:
            return template.format(**kwargs)
        except KeyError:
            return template
    return template
