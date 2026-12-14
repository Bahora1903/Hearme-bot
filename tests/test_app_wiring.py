"""Smoke tests for app wiring, ActionStore, and ChartsService offline fallback."""

from __future__ import annotations

import aiohttp
from aiogram import Dispatcher

from bot.config import Settings
from bot.db import Database, DatabaseRepository
from bot.routers import register_routers
from bot.services import ActionStore, ChartsService, FFmpegTools


def test_ffmpeg_tools_detects_local_binary() -> None:
    tools = FFmpegTools()
    assert tools.is_available() is True
    assert tools.resolve_ffmpeg() is not None
    assert tools.resolve_ffprobe() is not None


def test_routers_register_cleanly() -> None:
    dp = Dispatcher()
    register_routers(dp)
    assert len(dp.sub_routers) == 9


def test_action_store_lru() -> None:
    store = ActionStore(max_items=2)
    t1 = store.put("one")
    t2 = store.put("two")
    t3 = store.put("three")
    assert store.get(t1) is None
    assert store.get(t2) == "two"
    assert store.get(t3) == "three"


def test_settings_defaults() -> None:
    cfg = Settings()
    assert cfg.run_mode == "polling"
    assert cfg.max_file_size_mb == 49
    assert cfg.free_daily_downloads == 15


async def test_charts_fallback_and_cache() -> None:
    db = Database(":memory:")
    await db.connect()
    try:
        repo = DatabaseRepository(db)
        async with aiohttp.ClientSession() as session:
            service = ChartsService(repo, session, cache_ttl_sec=3600)
            top = await service.get_chart("top")
            new = await service.get_chart("new")
            assert len(top) >= 10
            assert len(new) >= 10
    finally:
        await db.close()
