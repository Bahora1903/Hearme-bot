"""Media tools router: /round video-to-circle converter (supports video files and URLs)."""

from __future__ import annotations

import logging
from pathlib import Path

from aiogram import Bot, F, Router
from aiogram.enums import ChatAction
from aiogram.filters import Command, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, FSInputFile, Message

from bot.config import Settings
from bot.keyboards import (
    MediaActionCb,
    RoundActionCb,
    menu_back_keyboard,
    round_cancel_keyboard,
)
from bot.locales import t
from bot.services import (
    ActionStore,
    DownloadError,
    FFmpegMissingError,
    FFmpegTools,
    FileTooLargeError,
    MediaDownloader,
    PrivateMediaError,
)
from bot.utils.loading import loading_indicator, safe_edit_or_answer
from bot.utils.temp_files import temp_task_dir
from bot.utils.text import format_platform_badge
from bot.utils.url_parser import (
    ParsedMediaUrl,
    Platform,
    extract_any_media_url,
    extract_media_url_from_message,
)

logger = logging.getLogger(__name__)
router = Router(name="media_tools")


class RoundState(StatesGroup):
    waiting_video = State()


def _extract_video_file_id(msg: Message) -> str | None:
    if msg.video:
        return msg.video.file_id
    if msg.animation:
        return msg.animation.file_id
    if msg.video_note:
        return msg.video_note.file_id
    if msg.document and msg.document.mime_type and msg.document.mime_type.startswith("video/"):
        return msg.document.file_id
    return None


async def _convert_and_send_round(
    message: Message,
    bot: Bot,
    ffmpeg: FFmpegTools,
    settings: Settings,
    file_id: str,
    lang: str,
) -> None:
    if not ffmpeg.is_available():
        await message.reply(t(lang, "round_ffmpeg_missing"), parse_mode="HTML")
        return

    async with loading_indicator(
        bot=bot,
        chat_id=message.chat.id,
        title=t(lang, "converting_round"),
        subtitle=t(lang, "loading_step_fetching"),
        chat_action=ChatAction.UPLOAD_VIDEO_NOTE,
        reply_to_message=message,
    ) as loader:
        async with temp_task_dir(settings.temp_path) as tmp_dir:
            try:
                input_path = tmp_dir / "input.mp4"
                output_path = tmp_dir / "video_note.mp4"
                await bot.download(file_id, destination=input_path)
                await loader.set_stage(2, t(lang, "loading_step_round_encode"))
                await ffmpeg.convert_to_video_note(input_path, output_path)
                if output_path.stat().st_size > settings.max_file_size_bytes:
                    await loader.fail(
                        t(
                            lang,
                            "download_error_too_large",
                            size_mb=output_path.stat().st_size / (1024 * 1024),
                            limit_mb=settings.max_file_size_mb,
                        )
                    )
                    return
                await loader.set_stage(3, t(lang, "loading_step_uploading"))
                await message.reply_video_note(FSInputFile(output_path))
            except FFmpegMissingError:
                await loader.fail(t(lang, "round_ffmpeg_missing"))
            except Exception as exc:
                logger.warning("Failed to convert video note: %s", exc)
                await loader.fail(t(lang, "round_failed"))


async def _convert_url_to_round(
    message: Message,
    parsed: ParsedMediaUrl,
    ffmpeg: FFmpegTools,
    downloader: MediaDownloader,
    settings: Settings,
    lang: str,
) -> None:
    if not ffmpeg.is_available():
        await message.reply(t(lang, "round_ffmpeg_missing"), parse_mode="HTML")
        return

    badge = format_platform_badge(parsed.platform.value)
    async with loading_indicator(
        bot=message.bot,
        chat_id=message.chat.id,
        title=t(lang, "converting_round"),
        subtitle=t(lang, "loading_step_fetching"),
        chat_action=ChatAction.UPLOAD_VIDEO_NOTE,
        reply_to_message=message,
    ) as loader:
        async with temp_task_dir(settings.temp_path) as tmp_dir:
            try:
                res = await downloader.download_media(parsed.url, parsed.platform, tmp_dir)
                video_item = next((i for i in res.items if i.media_type == "video"), None)
                if video_item is None:
                    await loader.fail(t(lang, "round_no_video"))
                    return
                await loader.set_stage(2, t(lang, "loading_step_round_encode"))
                out_path = tmp_dir / "video_note.mp4"
                await ffmpeg.convert_to_video_note(video_item.file_path, out_path)
                if out_path.stat().st_size > settings.max_file_size_bytes:
                    await loader.fail(
                        t(
                            lang,
                            "download_error_too_large",
                            size_mb=out_path.stat().st_size / (1024 * 1024),
                            limit_mb=settings.max_file_size_mb,
                        )
                    )
                    return
                await loader.set_stage(3, t(lang, "loading_step_uploading"))
                await message.reply_video_note(FSInputFile(out_path))
            except PrivateMediaError:
                await loader.fail(t(lang, "download_error_private"))
            except FileTooLargeError as exc:
                await loader.fail(
                    t(
                        lang,
                        "download_error_too_large",
                        size_mb=exc.size_bytes / (1024 * 1024),
                        limit_mb=settings.max_file_size_mb,
                    )
                )
            except DownloadError:
                await loader.fail(t(lang, "download_error_generic", platform=badge))
            except FFmpegMissingError:
                await loader.fail(t(lang, "round_ffmpeg_missing"))
            except Exception as exc:
                logger.warning("Failed to convert URL to round: %s", exc)
                await loader.fail(t(lang, "round_failed"))


@router.message(Command("round"))
async def cmd_round(
    message: Message,
    command: CommandObject,
    state: FSMContext,
    bot: Bot,
    ffmpeg: FFmpegTools,
    downloader: MediaDownloader,
    settings: Settings,
    lang: str = "ru",
) -> None:
    if message.reply_to_message is not None:
        file_id = _extract_video_file_id(message.reply_to_message)
        if file_id:
            await state.clear()
            await _convert_and_send_round(message, bot, ffmpeg, settings, file_id, lang)
            return
        parsed_rep = extract_media_url_from_message(message.reply_to_message)
        if parsed_rep is not None:
            await state.clear()
            await _convert_url_to_round(
                message, parsed_rep, ffmpeg, downloader, settings, lang
            )
            return
        await message.reply(t(lang, "round_no_video"), parse_mode="HTML")
        return

    file_id = _extract_video_file_id(message)
    if file_id:
        await state.clear()
        await _convert_and_send_round(message, bot, ffmpeg, settings, file_id, lang)
        return

    if command.args:
        parsed_arg = extract_any_media_url(command.args) or extract_media_url_from_message(
            message
        )
        if parsed_arg is not None:
            await state.clear()
            await _convert_url_to_round(
                message, parsed_arg, ffmpeg, downloader, settings, lang
            )
            return

    await state.set_state(RoundState.waiting_video)
    await message.reply(
        t(lang, "round_prompt"),
        reply_markup=round_cancel_keyboard(lang),
        parse_mode="HTML",
    )


@router.callback_query(RoundActionCb.filter())
async def on_round_cancel(
    callback: CallbackQuery, state: FSMContext, lang: str = "ru"
) -> None:
    await state.clear()
    await callback.answer()
    if callback.message:
        await safe_edit_or_answer(
            callback.message,
            t(lang, "round_cancelled"),
            reply_markup=menu_back_keyboard(lang),
            edit=True,
        )


@router.message(RoundState.waiting_video)
async def on_round_waiting_video(
    message: Message,
    state: FSMContext,
    bot: Bot,
    ffmpeg: FFmpegTools,
    downloader: MediaDownloader,
    settings: Settings,
    lang: str = "ru",
) -> None:
    file_id = _extract_video_file_id(message)
    if file_id:
        await state.clear()
        await _convert_and_send_round(message, bot, ffmpeg, settings, file_id, lang)
        return

    parsed = extract_media_url_from_message(message)
    if parsed is not None:
        await state.clear()
        await _convert_url_to_round(message, parsed, ffmpeg, downloader, settings, lang)
        return

    await message.reply(t(lang, "round_no_video"), parse_mode="HTML")


@router.callback_query(MediaActionCb.filter(F.action == "rnd"))
async def on_media_make_round(
    callback: CallbackQuery,
    callback_data: MediaActionCb,
    bot: Bot,
    ffmpeg: FFmpegTools,
    downloader: MediaDownloader,
    action_store: ActionStore,
    settings: Settings,
    lang: str = "ru",
) -> None:
    if callback.message is None:
        await callback.answer()
        return

    if not ffmpeg.is_available():
        await callback.answer()
        await callback.message.answer(t(lang, "round_ffmpeg_missing"), parse_mode="HTML")
        return

    # Prefer the attached video message directly if available
    if callback.message.video:
        await callback.answer()
        await _convert_and_send_round(
            callback.message, bot, ffmpeg, settings, callback.message.video.file_id, lang
        )
        return

    payload = action_store.get(callback_data.token)
    if not isinstance(payload, dict) or "url" not in payload:
        await callback.answer(t(lang, "item_not_found"), show_alert=True)
        return

    await callback.answer()
    async with loading_indicator(
        bot=bot,
        chat_id=callback.message.chat.id,
        message_thread_id=callback.message.message_thread_id,
        title=t(lang, "converting_round"),
        subtitle=t(lang, "loading_step_fetching"),
        chat_action=ChatAction.UPLOAD_VIDEO_NOTE,
    ) as loader:
        async with temp_task_dir(settings.temp_path) as tmp_dir:
            try:
                platform = Platform(payload["platform"])
                res = await downloader.download_media(payload["url"], platform, tmp_dir)
                video_item = next((i for i in res.items if i.media_type == "video"), None)
                if video_item is None:
                    await loader.fail(t(lang, "round_no_video"))
                    return
                await loader.set_stage(2, t(lang, "loading_step_round_encode"))
                out_path: Path = tmp_dir / "note.mp4"
                await ffmpeg.convert_to_video_note(video_item.file_path, out_path)
                if out_path.stat().st_size > settings.max_file_size_bytes:
                    await loader.fail(
                        t(
                            lang,
                            "download_error_too_large",
                            size_mb=out_path.stat().st_size / (1024 * 1024),
                            limit_mb=settings.max_file_size_mb,
                        )
                    )
                    return
                await loader.set_stage(3, t(lang, "loading_step_uploading"))
                await callback.message.answer_video_note(FSInputFile(out_path))
            except Exception as exc:
                logger.warning("Round from downloaded URL failed: %s", exc)
                await loader.fail(t(lang, "round_failed"))
