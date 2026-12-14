"""Entrypoint for TinglaBot (supports polling and webhook modes)."""

from __future__ import annotations

import asyncio
import logging
import os
import ssl
import sys

import aiohttp
import certifi
from aiohttp import web
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.client.telegram import TelegramAPIServer
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.webhook.aiohttp_server import SimpleRequestHandler, setup_application

from bot.commands import register_bot_commands
from bot.config import Settings, get_settings
from bot.db import Database, DatabaseRepository
from bot.middlewares import ThrottlingMiddleware, UserContextMiddleware
from bot.routers import register_routers
from bot.services import (
    ActionStore,
    ChartsService,
    FFmpegTools,
    MediaDownloader,
    MovieService,
    ShazamService,
)


def _setup_logging(level: str) -> None:
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        stream=sys.stdout,
    )


def _build_bot(settings: Settings) -> Bot:
    session: AiohttpSession | None = None
    if settings.local_bot_api_url:
        api = TelegramAPIServer.from_base(settings.local_bot_api_url)
        session = AiohttpSession(api=api)

    return Bot(
        token=settings.bot_token,
        session=session,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )


async def run() -> None:
    os.environ.setdefault("SSL_CERT_FILE", certifi.where())
    os.environ.setdefault("REQUESTS_CA_BUNDLE", certifi.where())
    settings = get_settings()
    _setup_logging(settings.log_level)
    logger = logging.getLogger("tinglabot")

    if not settings.bot_token or "YOUR_TELEGRAM_BOT_TOKEN" in settings.bot_token:
        logger.error("BOT_TOKEN is not configured. Copy .env.example to .env and set BOT_TOKEN.")
        sys.exit(1)

    db = Database(settings.db_path)
    await db.connect()
    repo = DatabaseRepository(db)

    ssl_ctx = ssl.create_default_context(cafile=certifi.where())
    http_session = aiohttp.ClientSession(connector=aiohttp.TCPConnector(ssl=ssl_ctx))
    ffmpeg = FFmpegTools(
        ffmpeg_path=settings.ffmpeg_path,
        ffprobe_path=settings.ffprobe_path,
        max_concurrent=settings.max_concurrent_ffmpeg,
        timeout_sec=settings.ffmpeg_timeout_sec,
    )
    if not ffmpeg.is_available():
        logger.warning(
            "ffmpeg not found at '%s'. /round and audio extraction will not work until ffmpeg is installed.",
            settings.ffmpeg_path,
        )

    downloader = MediaDownloader(settings=settings, session=http_session, ffmpeg=ffmpeg)
    shazam_service = ShazamService(session=http_session)
    charts_service = ChartsService(
        repo=repo, session=http_session, cache_ttl_sec=settings.charts_cache_ttl_sec
    )
    movie_service = MovieService(settings=settings, session=http_session, repo=repo)
    action_store = ActionStore()

    bot = _build_bot(settings)
    dp = Dispatcher(storage=MemoryStorage())

    # Dependency injection into handlers
    dp["settings"] = settings
    dp["db"] = db
    dp["repo"] = repo
    dp["ffmpeg"] = ffmpeg
    dp["downloader"] = downloader
    dp["shazam_service"] = shazam_service
    dp["charts_service"] = charts_service
    dp["movie_service"] = movie_service
    dp["action_store"] = action_store

    user_ctx_mw = UserContextMiddleware(repo)
    throttling_mw = ThrottlingMiddleware()
    dp.message.middleware(user_ctx_mw)
    dp.callback_query.middleware(user_ctx_mw)
    dp.inline_query.middleware(user_ctx_mw)
    dp.message.middleware(throttling_mw)
    dp.callback_query.middleware(throttling_mw)

    register_routers(dp)

    async def on_startup(bot: Bot) -> None:
        me = await bot.get_me()
        if me.username:
            settings.bot_username = me.username
        await register_bot_commands(bot)
        if settings.run_mode == "webhook":
            if not settings.webhook_base_url:
                raise RuntimeError("WEBHOOK_BASE_URL must be set when RUN_MODE=webhook")
            webhook_url = f"{settings.webhook_base_url.rstrip('/')}{settings.webhook_path}"
            await bot.set_webhook(
                url=webhook_url,
                secret_token=settings.webhook_secret or None,
                drop_pending_updates=False,
            )
            logger.info("Webhook configured at %s", webhook_url)

    async def on_shutdown() -> None:
        await shazam_service.close()
        await http_session.close()
        await db.close()
        await bot.session.close()

    dp.startup.register(on_startup)

    try:
        if settings.run_mode == "webhook":
            app = web.Application()
            handler = SimpleRequestHandler(
                dispatcher=dp,
                bot=bot,
                secret_token=settings.webhook_secret or None,
            )
            handler.register(app, path=settings.webhook_path)
            setup_application(app, dp, bot=bot)

            runner = web.AppRunner(app)
            await runner.setup()
            site = web.TCPSite(
                runner, host=settings.webhook_host, port=settings.webhook_port
            )
            await site.start()
            logger.info(
                "Webhook server listening on http://%s:%s%s",
                settings.webhook_host,
                settings.webhook_port,
                settings.webhook_path,
            )
            await asyncio.Event().wait()
        else:
            await bot.delete_webhook(drop_pending_updates=False)
            logger.info("Starting @%s in polling mode...", settings.bot_username)
            await dp.start_polling(bot)
    finally:
        await on_shutdown()


if __name__ == "__main__":
    try:
        asyncio.run(run())
    except (KeyboardInterrupt, SystemExit):
        pass
