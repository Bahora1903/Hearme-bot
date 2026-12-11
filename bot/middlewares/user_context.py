"""Middleware to upsert Telegram users and inject settings/subscription context."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject

from bot.db.repositories import DatabaseRepository


class UserContextMiddleware(BaseMiddleware):
    """Ensure user exists in SQLite and inject user_settings, subscription, and lang."""

    def __init__(self, repo: DatabaseRepository) -> None:
        self._repo = repo

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        from_user = None
        if isinstance(event, (Message, CallbackQuery)):
            from_user = event.from_user
        else:
            from_user = data.get("event_from_user")

        if from_user is not None and not from_user.is_bot:
            _, user_settings = await self._repo.upsert_user(
                user_id=from_user.id,
                username=from_user.username,
                full_name=from_user.full_name,
                language_code=from_user.language_code,
            )
            subscription = await self._repo.get_subscription(from_user.id)
            data["user_settings"] = user_settings
            data["subscription"] = subscription
            data["lang"] = user_settings.language
        else:
            from bot.db.models import Subscription, UserSettings

            data.setdefault("user_settings", UserSettings(user_id=0))
            data.setdefault("subscription", Subscription(user_id=0))
            data.setdefault("lang", "ru")

        return await handler(event, data)
