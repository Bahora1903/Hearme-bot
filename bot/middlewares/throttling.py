"""Simple in-memory per-user anti-spam throttling middleware."""

from __future__ import annotations

import time
from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject

from bot.locales import t


class ThrottlingMiddleware(BaseMiddleware):
    """Rate-limit bursts of messages/callbacks from the same user."""

    def __init__(self, message_cooldown: float = 0.7, callback_cooldown: float = 0.3) -> None:
        self._message_cooldown = message_cooldown
        self._callback_cooldown = callback_cooldown
        self._last_seen: dict[tuple[int, str], float] = {}

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        if isinstance(event, Message):
            if event.successful_payment is not None:
                return await handler(event, data)
            kind = "msg"
            cooldown = self._message_cooldown
            user_id = event.from_user.id if event.from_user else None
        elif isinstance(event, CallbackQuery):
            kind = "cb"
            cooldown = self._callback_cooldown
            user_id = event.from_user.id if event.from_user else None
        else:
            return await handler(event, data)

        if user_id is None:
            return await handler(event, data)

        now = time.monotonic()
        key = (user_id, kind)
        prev = self._last_seen.get(key, 0.0)
        if now - prev < cooldown:
            lang = str(data.get("lang") or "ru")
            if isinstance(event, CallbackQuery):
                await event.answer(t(lang, "rate_limit"), show_alert=False)
            return None

        self._last_seen[key] = now
        if len(self._last_seen) > 10000:
            cutoff = now - 60.0
            self._last_seen = {k: v for k, v in self._last_seen.items() if v > cutoff}

        return await handler(event, data)
