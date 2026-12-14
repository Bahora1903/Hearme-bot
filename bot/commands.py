"""Bot command menu registration across languages."""

from __future__ import annotations

import logging

from aiogram import Bot
from aiogram.types import BotCommand, BotCommandScopeDefault

logger = logging.getLogger(__name__)

_COMMANDS_BY_LANG: dict[str, list[tuple[str, str]]] = {
    "ru": [
        ("start", "Главное меню и возможности бота"),
        ("movies", "Поиск фильмов и сериалов (КП / IMDb)"),
        ("video", "Скачать видео по ссылке"),
        ("round", "Конвертировать видео в кружок — ответьте на видео"),
        ("top", "TOP Popular Songs"),
        ("new", "NEW Popular Songs"),
        ("settings", "Настройки"),
        ("plus", "Plus подписка"),
        ("gift", "Подарить Plus подписку"),
        ("my", "Мой музыкальный плейлист"),
        ("playlist", "Мой видео-плейлист"),
    ],
    "uz": [
        ("start", "Asosiy menyu va bot imkoniyatlari"),
        ("movies", "Film va seriallar qidiruvi (KP / IMDb)"),
        ("video", "Havola orqali video yuklash"),
        ("round", "Videoni dumaloq (circle) formatga aylantirish — videoga reply qilib yuboring"),
        ("top", "TOP Popular Songs"),
        ("new", "NEW Popular Songs"),
        ("settings", "Settings"),
        ("plus", "Plus obuna"),
        ("gift", "Plus obunani hadya qilish"),
        ("my", "List your playlist"),
        ("playlist", "List your video playlist"),
    ],
    "en": [
        ("start", "Main menu & bot features"),
        ("movies", "Search movies & series (KP / IMDb)"),
        ("video", "Download video from a link"),
        ("round", "Convert video to round note — reply to a video"),
        ("top", "TOP Popular Songs"),
        ("new", "NEW Popular Songs"),
        ("settings", "Settings"),
        ("plus", "Plus subscription"),
        ("gift", "Gift Plus subscription"),
        ("my", "List your playlist"),
        ("playlist", "List your video playlist"),
    ],
}


async def register_bot_commands(bot: Bot) -> None:
    """Register localized Telegram command menus for default, ru, uz, and en."""
    default_cmds = [
        BotCommand(command=cmd, description=desc) for cmd, desc in _COMMANDS_BY_LANG["en"]
    ]
    await bot.set_my_commands(default_cmds, scope=BotCommandScopeDefault())

    for lang_code, pairs in _COMMANDS_BY_LANG.items():
        cmds = [BotCommand(command=cmd, description=desc) for cmd, desc in pairs]
        await bot.set_my_commands(
            cmds, scope=BotCommandScopeDefault(), language_code=lang_code
        )
    logger.info("Registered localized bot commands for default, ru, uz, en")
