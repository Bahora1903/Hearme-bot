"""Bounded in-memory store mapping short callback tokens to URLs and TrackInfo payloads."""

from __future__ import annotations

import secrets
from collections import OrderedDict
from typing import Any


class ActionStore:
    """LRU-bounded store keeping callback_data well under Telegram's 64-byte limit."""

    def __init__(self, max_items: int = 4000) -> None:
        self._max_items = max_items
        self._data: OrderedDict[str, Any] = OrderedDict()

    def put(self, payload: Any) -> str:
        token = secrets.token_urlsafe(6)
        self._data[token] = payload
        self._data.move_to_end(token)
        while len(self._data) > self._max_items:
            self._data.popitem(last=False)
        return token

    def get(self, token: str) -> Any | None:
        value = self._data.get(token)
        if value is not None:
            self._data.move_to_end(token)
        return value
