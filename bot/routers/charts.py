"""TOP and NEW Popular Songs charts router (/top, /new)."""

from __future__ import annotations

from contextlib import suppress
from typing import Literal

from aiogram import Router
from aiogram.enums import ChatAction
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, FSInputFile, Message

from bot.config import Settings
from bot.keyboards import (
    ChartPageCb,
    ChartPickCb,
    charts_keyboard,
    menu_back_keyboard,
    track_result_keyboard,
)
from bot.locales import t
from bot.services import ActionStore, ChartsService, MediaDownloader, TrackInfo
from bot.utils.loading import loading_indicator, safe_edit_or_answer
from bot.utils.temp_files import temp_task_dir
from bot.utils.text import escape_html

router = Router(name="charts")
_PER_PAGE = 8


async def send_chart_page(
    message: Message,
    charts_service: ChartsService,
    *,
    kind: Literal["top", "new"],
    page: int = 1,
    lang: str = "ru",
    edit: bool = False,
) -> None:
    if message.bot is not None:
        with suppress(Exception):
            await message.bot.send_chat_action(
                chat_id=message.chat.id,
                action=ChatAction.TYPING,
                message_thread_id=message.message_thread_id,
            )

    tracks = await charts_service.get_chart(kind)
    if not tracks:
        await safe_edit_or_answer(
            message,
            t(lang, "charts_empty"),
            reply_markup=menu_back_keyboard(lang) if edit else None,
            edit=edit,
        )
        return

    total_pages = max(1, (len(tracks) + _PER_PAGE - 1) // _PER_PAGE)
    page = max(1, min(page, total_pages))
    title_key = "charts_top_title" if kind == "top" else "charts_new_title"
    text = t(lang, title_key)
    markup = charts_keyboard(lang, kind, tracks, page=page, per_page=_PER_PAGE)

    await safe_edit_or_answer(message, text, reply_markup=markup, edit=edit)


@router.message(Command("top"))
async def cmd_top(
    message: Message, state: FSMContext, charts_service: ChartsService, lang: str = "ru"
) -> None:
    await state.clear()
    await send_chart_page(message, charts_service, kind="top", page=1, lang=lang)


@router.message(Command("new"))
async def cmd_new(
    message: Message, state: FSMContext, charts_service: ChartsService, lang: str = "ru"
) -> None:
    await state.clear()
    await send_chart_page(message, charts_service, kind="new", page=1, lang=lang)


@router.callback_query(ChartPageCb.filter())
async def on_chart_page(
    callback: CallbackQuery,
    callback_data: ChartPageCb,
    charts_service: ChartsService,
    lang: str = "ru",
) -> None:
    await callback.answer()
    if callback.message is None:
        return
    kind: Literal["top", "new"] = "top" if callback_data.kind == "top" else "new"
    await send_chart_page(
        callback.message,
        charts_service,
        kind=kind,
        page=callback_data.page,
        lang=lang,
        edit=True,
    )


@router.callback_query(ChartPickCb.filter())
async def on_chart_pick(
    callback: CallbackQuery,
    callback_data: ChartPickCb,
    charts_service: ChartsService,
    downloader: MediaDownloader,
    action_store: ActionStore,
    settings: Settings,
    lang: str = "ru",
) -> None:
    if callback.message is None:
        await callback.answer()
        return

    kind: Literal["top", "new"] = "top" if callback_data.kind == "top" else "new"
    tracks = await charts_service.get_chart(kind)
    if callback_data.index < 0 or callback_data.index >= len(tracks):
        await callback.answer(t(lang, "item_not_found"), show_alert=True)
        return

    chart_track = tracks[callback_data.index]
    await callback.answer()

    track_info = TrackInfo(
        track_key=chart_track.track_key,
        title=chart_track.title,
        artist=chart_track.artist,
        cover_url=chart_track.cover_url,
        preview_url=chart_track.preview_url,
    )
    token = action_store.put(track_info)
    caption = t(
        lang,
        "shazam_result",
        artist=escape_html(track_info.artist),
        title=escape_html(track_info.title),
        extra="",
    )

    async with loading_indicator(
        bot=callback.message.bot,
        chat_id=callback.message.chat.id,
        message_thread_id=callback.message.message_thread_id,
        title=t(lang, "downloading_track"),
        subtitle=f"{escape_html(track_info.artist)} — {escape_html(track_info.title)}",
        chat_action=ChatAction.UPLOAD_VOICE,
    ) as loader:
        async with temp_task_dir(settings.temp_path) as tmp_dir:
            media = await downloader.download_track_audio(
                f"{track_info.artist} - {track_info.title}", tmp_dir
            )
            if media is not None:
                await loader.set_stage(3, t(lang, "loading_step_uploading"))
                await callback.message.answer_audio(
                    FSInputFile(media.file_path),
                    title=track_info.title,
                    performer=track_info.artist,
                    duration=media.duration,
                    caption=caption,
                    reply_markup=track_result_keyboard(lang, token, show_download=False),
                    parse_mode="HTML",
                )
                return

        if track_info.cover_url:
            try:
                await loader.dismiss()
                await callback.message.answer_photo(
                    track_info.cover_url,
                    caption=caption,
                    reply_markup=track_result_keyboard(lang, token, show_download=True),
                    parse_mode="HTML",
                )
                return
            except Exception:
                pass

        await loader.finish_with_text(
            caption,
            reply_markup=track_result_keyboard(lang, token, show_download=True),
        )
