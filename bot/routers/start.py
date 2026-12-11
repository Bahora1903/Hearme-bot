"""Start command, deep-link gift claim, and main navigation callbacks."""

from __future__ import annotations

from datetime import datetime

from aiogram import Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from bot.config import Settings
from bot.db.models import Subscription, UserSettings
from bot.db.repositories import DatabaseRepository
from bot.keyboards import NavMenuCb, start_keyboard
from bot.locales import t
from bot.routers.charts import send_chart_page
from bot.routers.playlists import send_audio_playlist, send_video_playlist
from bot.routers.settings import send_settings_menu
from bot.routers.subscription import send_gift_menu, send_plus_menu
from bot.services import ChartsService
from bot.utils.loading import safe_edit_or_answer

router = Router(name="start")


def _format_expiry(expires_at: str | None) -> str:
    if not expires_at:
        return "-"
    try:
        return datetime.fromisoformat(expires_at).strftime("%Y-%m-%d")
    except ValueError:
        return expires_at


@router.message(CommandStart())
async def cmd_start(
    message: Message,
    command: CommandObject,
    state: FSMContext,
    repo: DatabaseRepository,
    settings: Settings,
    lang: str = "ru",
) -> None:
    await state.clear()

    if command.args and command.args.startswith("gift_"):
        token = command.args.removeprefix("gift_").strip()
        if message.from_user and token:
            ok, gift = await repo.claim_gift(token, message.from_user.id)
            if ok and gift is not None:
                sub = await repo.get_subscription(message.from_user.id)
                await message.answer(
                    t(
                        lang,
                        "gift_claimed_ok",
                        days=gift.days,
                        expires=_format_expiry(sub.expires_at),
                    ),
                    parse_mode="HTML",
                )
            else:
                await message.answer(t(lang, "gift_claim_failed"), parse_mode="HTML")

    await message.answer(
        t(lang, "welcome", bot_username=settings.bot_username.lstrip("@")),
        reply_markup=start_keyboard(lang, settings.bot_username),
        parse_mode="HTML",
    )


@router.message(Command("help"))
async def cmd_help(message: Message, settings: Settings, lang: str = "ru") -> None:
    await message.answer(
        t(lang, "welcome", bot_username=settings.bot_username.lstrip("@")),
        reply_markup=start_keyboard(lang, settings.bot_username),
        parse_mode="HTML",
    )


@router.callback_query(NavMenuCb.filter())
async def on_nav_menu(
    callback: CallbackQuery,
    callback_data: NavMenuCb,
    state: FSMContext,
    repo: DatabaseRepository,
    charts_service: ChartsService,
    settings: Settings,
    user_settings: UserSettings,
    subscription: Subscription,
    lang: str = "ru",
) -> None:
    await callback.answer()
    if callback.message is None or callback.from_user is None:
        return

    target = callback_data.target
    if target == "noop":
        return

    if target == "home":
        await state.clear()
        await safe_edit_or_answer(
            callback.message,
            t(lang, "welcome", bot_username=settings.bot_username.lstrip("@")),
            reply_markup=start_keyboard(lang, settings.bot_username),
            edit=True,
        )
        return

    if target in ("top", "new"):
        await send_chart_page(
            callback.message, charts_service, kind=target, page=1, lang=lang, edit=True
        )
    elif target == "my":
        await send_audio_playlist(
            callback.message, repo, callback.from_user.id, page=1, lang=lang, edit=True
        )
    elif target == "playlist":
        await send_video_playlist(
            callback.message, repo, callback.from_user.id, page=1, lang=lang, edit=True
        )
    elif target == "settings":
        await send_settings_menu(callback.message, user_settings, edit=True)
    elif target == "plus":
        await send_plus_menu(
            callback.message,
            repo,
            settings,
            subscription,
            callback.from_user.id,
            lang,
            edit=True,
        )
    elif target == "gift":
        await send_gift_menu(callback.message, state, settings, lang, edit=True)
