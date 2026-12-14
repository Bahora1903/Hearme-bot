"""Personal audio (/my) and video (/playlist) playlists router."""

from __future__ import annotations

import logging
from contextlib import suppress

from aiogram import Bot, Router
from aiogram.enums import ChatAction
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, FSInputFile, Message

from bot.config import Settings
from bot.db.models import AudioPlaylistItem, VideoPlaylistItem
from bot.db.repositories import DatabaseRepository
from bot.keyboards import (
    PlaylistItemCb,
    PlaylistPageCb,
    audio_playlist_keyboard,
    empty_playlist_keyboard,
    video_playlist_keyboard,
)
from bot.locales import t
from bot.services import (
    FFmpegMissingError,
    FFmpegTools,
    MediaDownloader,
    ShazamService,
)
from bot.utils.loading import loading_indicator, safe_edit_or_answer
from bot.utils.temp_files import temp_task_dir
from bot.utils.text import (
    escape_html,
    format_duration,
    format_platform_badge,
    split_text_chunks,
    truncate_text,
)
from bot.utils.url_parser import extract_any_media_url

logger = logging.getLogger(__name__)
router = Router(name="playlists")
_PER_PAGE = 8


def _format_audio_list(items: list[AudioPlaylistItem], start_num: int) -> str:
    lines: list[str] = []
    for idx, item in enumerate(items, start=start_num):
        dur = f" <i>({format_duration(item.duration)})</i>" if item.duration else ""
        lines.append(
            f"{idx}. <b>{escape_html(item.artist)}</b> — {escape_html(item.title)}{dur}"
        )
    return "\n".join(lines)


def _format_video_list(items: list[VideoPlaylistItem], start_num: int) -> str:
    lines: list[str] = []
    for idx, item in enumerate(items, start=start_num):
        badge = format_platform_badge(item.platform)
        title = escape_html(truncate_text(item.title, 48))
        lines.append(f"{idx}. <b>{title}</b> <i>({badge})</i>")
    return "\n".join(lines)


async def send_audio_playlist(
    message: Message,
    repo: DatabaseRepository,
    user_id: int,
    *,
    page: int = 1,
    lang: str = "ru",
    edit: bool = False,
) -> None:
    total = await repo.count_audio_playlist(user_id)
    if total == 0:
        await safe_edit_or_answer(
            message,
            t(lang, "my_playlist_empty"),
            reply_markup=empty_playlist_keyboard(lang),
            edit=edit,
        )
        return

    total_pages = max(1, (total + _PER_PAGE - 1) // _PER_PAGE)
    page = max(1, min(page, total_pages))
    items = await repo.list_audio_playlist(
        user_id, limit=_PER_PAGE, offset=(page - 1) * _PER_PAGE
    )
    header = t(lang, "my_playlist_title", total=total)
    body = _format_audio_list(items, (page - 1) * _PER_PAGE + 1)
    text = f"{header}\n\n{body}"
    markup = audio_playlist_keyboard(lang, items, page, total_pages, per_page=_PER_PAGE)
    await safe_edit_or_answer(message, text, reply_markup=markup, edit=edit)


async def send_video_playlist(
    message: Message,
    repo: DatabaseRepository,
    user_id: int,
    *,
    page: int = 1,
    lang: str = "ru",
    edit: bool = False,
) -> None:
    total = await repo.count_video_playlist(user_id)
    if total == 0:
        await safe_edit_or_answer(
            message,
            t(lang, "video_playlist_empty"),
            reply_markup=empty_playlist_keyboard(lang),
            edit=edit,
        )
        return

    total_pages = max(1, (total + _PER_PAGE - 1) // _PER_PAGE)
    page = max(1, min(page, total_pages))
    items = await repo.list_video_playlist(
        user_id, limit=_PER_PAGE, offset=(page - 1) * _PER_PAGE
    )
    header = t(lang, "video_playlist_title", total=total)
    body = _format_video_list(items, (page - 1) * _PER_PAGE + 1)
    text = f"{header}\n\n{body}"
    markup = video_playlist_keyboard(lang, items, page, total_pages, per_page=_PER_PAGE)
    await safe_edit_or_answer(message, text, reply_markup=markup, edit=edit)


@router.message(Command("my"))
async def cmd_my(
    message: Message, state: FSMContext, repo: DatabaseRepository, lang: str = "ru"
) -> None:
    if message.from_user is None:
        return
    await state.clear()
    await send_audio_playlist(message, repo, message.from_user.id, page=1, lang=lang)


@router.message(Command("playlist"))
async def cmd_playlist(
    message: Message, state: FSMContext, repo: DatabaseRepository, lang: str = "ru"
) -> None:
    if message.from_user is None:
        return
    await state.clear()
    await send_video_playlist(message, repo, message.from_user.id, page=1, lang=lang)


@router.callback_query(PlaylistPageCb.filter())
async def on_playlist_page(
    callback: CallbackQuery,
    callback_data: PlaylistPageCb,
    repo: DatabaseRepository,
    lang: str = "ru",
) -> None:
    await callback.answer()
    if callback.message is None or callback.from_user is None:
        return
    if callback_data.kind == "aud":
        await send_audio_playlist(
            callback.message,
            repo,
            callback.from_user.id,
            page=callback_data.page,
            lang=lang,
            edit=True,
        )
    else:
        await send_video_playlist(
            callback.message,
            repo,
            callback.from_user.id,
            page=callback_data.page,
            lang=lang,
            edit=True,
        )


@router.callback_query(PlaylistItemCb.filter())
async def on_playlist_item(
    callback: CallbackQuery,
    callback_data: PlaylistItemCb,
    bot: Bot,
    repo: DatabaseRepository,
    downloader: MediaDownloader,
    shazam_service: ShazamService,
    ffmpeg: FFmpegTools,
    settings: Settings,
    lang: str = "ru",
) -> None:
    if callback.message is None or callback.from_user is None:
        await callback.answer()
        return

    uid = callback.from_user.id
    action = callback_data.action
    current_page = max(1, callback_data.page)

    if callback_data.kind == "aud":
        item = await repo.get_audio_track(callback_data.item_id, uid)
        if item is None:
            await callback.answer(t(lang, "item_not_found"), show_alert=True)
            return

        if action == "del":
            await repo.delete_audio_track(item.id, uid)
            await callback.answer(t(lang, "deleted_ok"))
            await send_audio_playlist(
                callback.message, repo, uid, page=current_page, lang=lang, edit=True
            )
            return

        if action == "lyr":
            await callback.answer()
            lyrics = item.lyrics_cached
            if not lyrics:
                async with loading_indicator(
                    bot=bot,
                    chat_id=callback.message.chat.id,
                    message_thread_id=callback.message.message_thread_id,
                    title=t(lang, "loading_lyrics"),
                    subtitle=f"{escape_html(item.artist)} — {escape_html(item.title)}",
                    chat_action=ChatAction.TYPING,
                ):
                    lyrics = await shazam_service.get_lyrics(
                        item.artist, item.title, item.track_key
                    )
            if not lyrics:
                await callback.message.answer(
                    t(
                        lang,
                        "lyrics_not_found",
                        artist=escape_html(item.artist),
                        title=escape_html(item.title),
                    ),
                    parse_mode="HTML",
                )
                return
            header = t(
                lang,
                "lyrics_header",
                artist=escape_html(item.artist),
                title=escape_html(item.title),
            )
            for idx, chunk in enumerate(split_text_chunks(lyrics)):
                prefix = header if idx == 0 else ""
                await callback.message.answer(
                    f"{prefix}{escape_html(chunk)}", parse_mode="HTML"
                )
            return

        # play
        await callback.answer()
        caption = f"🎵 <b>{escape_html(item.artist)} — {escape_html(item.title)}</b>"
        if item.file_id:
            with suppress(Exception):
                await bot.send_chat_action(
                    chat_id=callback.message.chat.id,
                    action=ChatAction.UPLOAD_VOICE,
                    message_thread_id=callback.message.message_thread_id,
                )
            await callback.message.answer_audio(
                item.file_id, caption=caption, parse_mode="HTML"
            )
            return

        async with loading_indicator(
            bot=bot,
            chat_id=callback.message.chat.id,
            message_thread_id=callback.message.message_thread_id,
            title=t(lang, "downloading_track"),
            subtitle=f"{escape_html(item.artist)} — {escape_html(item.title)}",
            chat_action=ChatAction.UPLOAD_VOICE,
        ) as loader:
            async with temp_task_dir(settings.temp_path) as tmp_dir:
                media = await downloader.download_track_audio(
                    f"{item.artist} - {item.title}", tmp_dir
                )
                if media is None:
                    await loader.fail(t(lang, "track_not_found"))
                    return
                await loader.set_stage(3, t(lang, "loading_step_uploading"))
                sent = await callback.message.answer_audio(
                    FSInputFile(media.file_path),
                    title=item.title,
                    performer=item.artist,
                    caption=caption,
                    parse_mode="HTML",
                )
                if sent.audio:
                    await repo.update_audio_file_id(item.id, sent.audio.file_id)
        return

    # Video playlist actions
    vitem = await repo.get_video_item(callback_data.item_id, uid)
    if vitem is None:
        await callback.answer(t(lang, "item_not_found"), show_alert=True)
        return

    if action == "del":
        await repo.delete_video_item(vitem.id, uid)
        await callback.answer(t(lang, "deleted_ok"))
        await send_video_playlist(
            callback.message, repo, uid, page=current_page, lang=lang, edit=True
        )
        return

    if action == "play":
        await callback.answer()
        title_display = escape_html(truncate_text(vitem.title, 180))
        badge = format_platform_badge(vitem.platform)
        caption = f"🎬 <b>{title_display}</b>\n<i>{badge}</i>"
        if vitem.file_id:
            action_kind = (
                ChatAction.UPLOAD_PHOTO
                if vitem.media_type == "photo"
                else ChatAction.UPLOAD_VIDEO
            )
            with suppress(Exception):
                await bot.send_chat_action(
                    chat_id=callback.message.chat.id,
                    action=action_kind,
                    message_thread_id=callback.message.message_thread_id,
                )
            if vitem.media_type == "photo":
                await callback.message.answer_photo(
                    vitem.file_id, caption=caption, parse_mode="HTML"
                )
            else:
                await callback.message.answer_video(
                    vitem.file_id, caption=caption, parse_mode="HTML"
                )
            return

        parsed = extract_any_media_url(vitem.source_url)
        if parsed is None:
            await callback.message.answer(t(lang, "item_not_found"))
            return

        async with loading_indicator(
            bot=bot,
            chat_id=callback.message.chat.id,
            message_thread_id=callback.message.message_thread_id,
            title=t(lang, "downloading", platform=badge),
            subtitle=t(lang, "loading_step_fetching"),
            chat_action=ChatAction.UPLOAD_VIDEO,
        ) as loader:
            async with temp_task_dir(settings.temp_path) as tmp_dir:
                try:
                    res = await downloader.download_media(
                        parsed.url, parsed.platform, tmp_dir
                    )
                    first = res.items[0]
                    upload_action = (
                        ChatAction.UPLOAD_PHOTO
                        if first.media_type == "photo"
                        else ChatAction.UPLOAD_VIDEO
                    )
                    await loader.set_stage(
                        3,
                        t(lang, "loading_step_uploading"),
                        chat_action=upload_action,
                    )
                    if first.media_type == "photo":
                        await callback.message.answer_photo(
                            FSInputFile(first.file_path), caption=caption, parse_mode="HTML"
                        )
                    else:
                        await callback.message.answer_video(
                            FSInputFile(first.file_path),
                            caption=caption,
                            parse_mode="HTML",
                            width=first.width,
                            height=first.height,
                            duration=first.duration,
                            supports_streaming=True,
                        )
                except Exception as exc:
                    logger.warning("Playlist video playback failed: %s", exc)
                    await loader.fail(
                        t(lang, "download_error_generic", platform=badge)
                    )
        return

    if action == "rnd":
        await callback.answer()
        if not ffmpeg.is_available():
            await callback.message.answer(t(lang, "round_ffmpeg_missing"), parse_mode="HTML")
            return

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
                    src_path = tmp_dir / "src.mp4"
                    if vitem.file_id:
                        await bot.download(vitem.file_id, destination=src_path)
                    else:
                        parsed = extract_any_media_url(vitem.source_url)
                        if parsed is None:
                            raise RuntimeError("Invalid source URL")
                        res = await downloader.download_media(
                            parsed.url, parsed.platform, tmp_dir
                        )
                        src_path = res.items[0].file_path
                    await loader.set_stage(2, t(lang, "loading_step_round_encode"))
                    out_path = tmp_dir / "round.mp4"
                    await ffmpeg.convert_to_video_note(src_path, out_path)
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
                except FFmpegMissingError:
                    await loader.fail(t(lang, "round_ffmpeg_missing"))
                except Exception as exc:
                    logger.warning("Playlist round conversion failed: %s", exc)
                    await loader.fail(t(lang, "round_failed"))
