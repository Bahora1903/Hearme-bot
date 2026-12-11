"""Subscription plans, Telegram Stars invoices, and gift link helpers."""

from __future__ import annotations

from bot.config import Settings
from bot.services.base import PlanOption


def get_plus_plans(settings: Settings) -> dict[str, PlanOption]:
    """Return available Plus subscription plans keyed by plan code."""
    return {
        "1m": PlanOption(code="1m", days=30, stars=settings.plus_price_1m_stars),
        "3m": PlanOption(code="3m", days=90, stars=settings.plus_price_3m_stars),
        "12m": PlanOption(code="12m", days=365, stars=settings.plus_price_12m_stars),
    }


def build_gift_link(bot_username: str, token: str) -> str:
    """Build a Telegram deep-link to claim a gifted Plus subscription."""
    clean_username = bot_username.lstrip("@")
    return f"https://t.me/{clean_username}?start=gift_{token}"
