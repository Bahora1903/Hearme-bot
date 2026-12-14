"""User settings router (/settings)."""

from __future__ import annotations

from aiogram import Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from bot.db.models import UserSettings
from bot.db.repositories import DatabaseRepository
from bot.keyboards import SettingsCb, settings_keyboard
from bot.locales import SUPPORTED_LANGUAGES, t
from bot.utils.loading import safe_edit_or_answer

router = Router(name="settings")


def _format_quality_label(lang: str, quality: str) -> str:
    if quality == "best":
        return t(lang, "quality_best")
    return f"{quality}p"


def _render_settings_text(user_settings: UserSettings) -> str:
    lang = user_settings.language
    return t(
        lang,
        "settings_title",
        lang_label=SUPPORTED_LANGUAGES.get(lang, lang),
        quality=_format_quality_label(lang, user_settings.video_quality),
        auto_audio=t(lang, "on" if user_settings.auto_audio else "off"),
        notifications=t(lang, "on" if user_settings.notifications_enabled else "off"),
    )


async def send_settings_menu(
    message: Message, user_settings: UserSettings, *, edit: bool = False
) -> None:
    await safe_edit_or_answer(
        message,
        _render_settings_text(user_settings),
        reply_markup=settings_keyboard(user_settings),
        edit=edit,
    )


@router.message(Command("settings"))
async def cmd_settings(
    message: Message, state: FSMContext, user_settings: UserSettings
) -> None:
    await state.clear()
    await send_settings_menu(message, user_settings)


@router.callback_query(SettingsCb.filter())
async def on_setting_change(
    callback: CallbackQuery,
    callback_data: SettingsCb,
    repo: DatabaseRepository,
) -> None:
    if callback.from_user is None or callback.message is None:
        await callback.answer()
        return

    uid = callback.from_user.id
    if callback_data.field == "lang":
        updated = await repo.update_user_settings(uid, language=callback_data.value)
    elif callback_data.field == "qual":
        updated = await repo.update_user_settings(uid, video_quality=callback_data.value)
    elif callback_data.field == "auto_audio":
        updated = await repo.update_user_settings(
            uid, auto_audio=callback_data.value == "1"
        )
    elif callback_data.field == "notif":
        updated = await repo.update_user_settings(
            uid, notifications_enabled=callback_data.value == "1"
        )
    else:
        await callback.answer()
        return

    await safe_edit_or_answer(
        callback.message,
        _render_settings_text(updated),
        reply_markup=settings_keyboard(updated),
        edit=True,
    )
    await callback.answer(t(updated.language, "settings_saved"))
