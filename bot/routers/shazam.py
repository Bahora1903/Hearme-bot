"""Shazam music recognition router: voice, audio, video, video_note, title/artist/lyrics."""

from __future__ import annotations

import logging
from contextlib import suppress
from pathlib import Path

from aiogram import Bot, F, Router
from aiogram.enums import ChatAction, ChatType
from aiogram.filters import Command, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, FSInputFile, Message

from bot.config import Settings
from bot.db.models import Subscription
from bot.db.repositories import DatabaseRepository
from bot.keyboards import (
    TrackActionCb,
    search_results_keyboard,
    track_result_keyboard,
)
from bot.locales import t
from bot.services import (
    ActionStore,
    FFmpegTools,
    MediaDownloader,
    ShazamService,
    TrackInfo,
)
from bot.utils.loading import loading_indicator
from bot.utils.temp_files import temp_task_dir
from bot.utils.text import escape_html, format_duration, split_text_chunks
from bot.utils.url_parser import extract_media_url_from_message

logger = logging.getLogger(__name__)
router = Router(name="shazam")


async def _check_shazam_quota(
    repo: DatabaseRepository,
    settings: Settings,
    subscription: Subscription,
    user_id: int,
) -> bool:
    if subscription.is_plus:
        return True
    usage = await repo.get_daily_usage(user_id)
    return usage.shazam_count < settings.free_daily_shazam


def _format_track_caption(lang: str, track: TrackInfo) -> str:
    meta_parts: list[str] = []
    if track.album:
        meta_parts.append(f"💿 {escape_html(track.album)}")
    if track.duration:
        meta_parts.append(f"⏱ {format_duration(track.duration)}")
    extra = f"\n{' • '.join(meta_parts)}" if meta_parts else ""
    return t(
        lang,
        "shazam_result",
        artist=escape_html(track.artist),
        title=escape_html(track.title),
        extra=extra,
    )


async def _send_track_card(
    message: Message,
    track: TrackInfo,
    action_store: ActionStore,
    lang: str,
) -> None:
    token = action_store.put(track)
    text = _format_track_caption(lang, track)
    markup = track_result_keyboard(lang, token, show_download=True)
    if track.cover_url:
        try:
            await message.reply_photo(
                track.cover_url, caption=text, reply_markup=markup, parse_mode="HTML"
            )
            return
        except Exception:
            pass
    await message.reply(text, reply_markup=markup, parse_mode="HTML")


async def _recognize_media_message(
    message: Message,
    file_id: str,
    ext: str,
    *,
    is_video: bool,
    bot: Bot,
    repo: DatabaseRepository,
    shazam_service: ShazamService,
    ffmpeg: FFmpegTools,
    action_store: ActionStore,
    settings: Settings,
    subscription: Subscription,
    lang: str,
) -> None:
    if message.from_user is None:
        return
    if not await _check_shazam_quota(repo, settings, subscription, message.from_user.id):
        await message.reply(
            t(lang, "daily_limit_reached", limit=settings.free_daily_shazam),
            parse_mode="HTML",
        )
        return

    async with loading_indicator(
        bot=bot,
        chat_id=message.chat.id,
        title=t(lang, "recognizing"),
        subtitle=t(lang, "loading_step_fetching"),
        chat_action=ChatAction.TYPING,
        reply_to_message=message,
    ) as loader:
        async with temp_task_dir(settings.temp_path) as tmp_dir:
            try:
                raw_path = tmp_dir / f"input{ext}"
                await bot.download(file_id, destination=raw_path)

                recognize_target: Path = raw_path
                if ffmpeg.is_available():
                    await loader.set_stage(2, t(lang, "loading_step_snippet"))
                    snippet = tmp_dir / "snippet.mp3"
                    await ffmpeg.extract_audio_snippet(raw_path, snippet, duration_sec=15)
                    recognize_target = snippet
                elif is_video:
                    recognize_target = raw_path

                await loader.set_stage(3, t(lang, "loading_step_shazam"))
                track = await shazam_service.recognize_file(recognize_target)
                if track is None:
                    await loader.fail(t(lang, "track_not_found"))
                    return

                await repo.increment_usage(message.from_user.id, shazam=1)
                if track.cover_url:
                    await loader.dismiss()
                    await _send_track_card(message, track, action_store, lang)
                else:
                    token = action_store.put(track)
                    await loader.finish_with_text(
                        _format_track_caption(lang, track),
                        reply_markup=track_result_keyboard(lang, token, show_download=True),
                    )
            except Exception as exc:
                logger.warning("Shazam media recognition failed: %s", exc)
                await loader.fail(t(lang, "track_not_found"))


@router.message(Command("shazam", "music", "song"))
async def cmd_shazam(
    message: Message,
    command: CommandObject,
    state: FSMContext,
    bot: Bot,
    repo: DatabaseRepository,
    shazam_service: ShazamService,
    ffmpeg: FFmpegTools,
    action_store: ActionStore,
    settings: Settings,
    subscription: Subscription,
    lang: str = "ru",
) -> None:
    if message.from_user is None:
        return
    await state.clear()

    # /shazam as reply to audio/voice/video/video_note
    if message.reply_to_message is not None:
        rep = message.reply_to_message
        if rep.voice:
            await _recognize_media_message(
                message,
                rep.voice.file_id,
                ".ogg",
                is_video=False,
                bot=bot,
                repo=repo,
                shazam_service=shazam_service,
                ffmpeg=ffmpeg,
                action_store=action_store,
                settings=settings,
                subscription=subscription,
                lang=lang,
            )
            return
        if rep.audio:
            await _recognize_media_message(
                message,
                rep.audio.file_id,
                ".mp3",
                is_video=False,
                bot=bot,
                repo=repo,
                shazam_service=shazam_service,
                ffmpeg=ffmpeg,
                action_store=action_store,
                settings=settings,
                subscription=subscription,
                lang=lang,
            )
            return
        if rep.video:
            await _recognize_media_message(
                message,
                rep.video.file_id,
                ".mp4",
                is_video=True,
                bot=bot,
                repo=repo,
                shazam_service=shazam_service,
                ffmpeg=ffmpeg,
                action_store=action_store,
                settings=settings,
                subscription=subscription,
                lang=lang,
            )
            return
        if rep.video_note:
            await _recognize_media_message(
                message,
                rep.video_note.file_id,
                ".mp4",
                is_video=True,
                bot=bot,
                repo=repo,
                shazam_service=shazam_service,
                ffmpeg=ffmpeg,
                action_store=action_store,
                settings=settings,
                subscription=subscription,
                lang=lang,
            )
            return

    query = (command.args or "").strip()
    if not query:
        await message.reply(t(lang, "group_shazam_hint"), parse_mode="HTML")
        return

    await _run_text_search(
        message,
        query,
        repo=repo,
        shazam_service=shazam_service,
        action_store=action_store,
        settings=settings,
        subscription=subscription,
        lang=lang,
    )


async def _run_text_search(
    message: Message,
    query: str,
    *,
    repo: DatabaseRepository,
    shazam_service: ShazamService,
    action_store: ActionStore,
    settings: Settings,
    subscription: Subscription,
    lang: str,
) -> None:
    if message.from_user is None:
        return
    if not await _check_shazam_quota(repo, settings, subscription, message.from_user.id):
        await message.reply(
            t(lang, "daily_limit_reached", limit=settings.free_daily_shazam),
            parse_mode="HTML",
        )
        return

    async with loading_indicator(
        bot=message.bot,
        chat_id=message.chat.id,
        title=t(lang, "searching_music"),
        subtitle=t(lang, "loading_step_catalog"),
        chat_action=ChatAction.TYPING,
        reply_to_message=message,
    ) as loader:
        tracks = await shazam_service.search_tracks(query, limit=8)
        if not tracks:
            await loader.fail(t(lang, "track_not_found"))
            return

        await repo.increment_usage(message.from_user.id, shazam=1)
        tokens = [action_store.put(tr) for tr in tracks]
        await loader.finish_with_text(
            t(lang, "shazam_choose", query=escape_html(query)),
            reply_markup=search_results_keyboard(tracks, tokens, lang),
        )


@router.message(F.voice | F.audio | F.video | F.video_note)
async def on_media_for_shazam(
    message: Message,
    bot: Bot,
    repo: DatabaseRepository,
    shazam_service: ShazamService,
    ffmpeg: FFmpegTools,
    action_store: ActionStore,
    settings: Settings,
    subscription: Subscription,
    lang: str = "ru",
) -> None:
    if message.chat.type in (ChatType.GROUP, ChatType.SUPERGROUP):
        group_cfg = await repo.get_group_settings(message.chat.id)
        mentioned = f"@{settings.bot_username.lstrip('@').lower()}" in (
            (message.caption or "").lower()
        )
        if not group_cfg.auto_shazam and not mentioned:
            return

    if message.voice:
        fid, ext, is_vid = message.voice.file_id, ".ogg", False
    elif message.audio:
        fid, ext, is_vid = message.audio.file_id, ".mp3", False
    elif message.video:
        fid, ext, is_vid = message.video.file_id, ".mp4", True
    elif message.video_note:
        fid, ext, is_vid = message.video_note.file_id, ".mp4", True
    else:
        return

    await _recognize_media_message(
        message,
        fid,
        ext,
        is_video=is_vid,
        bot=bot,
        repo=repo,
        shazam_service=shazam_service,
        ffmpeg=ffmpeg,
        action_store=action_store,
        settings=settings,
        subscription=subscription,
        lang=lang,
    )


@router.message(F.chat.type == ChatType.PRIVATE, F.text, ~F.text.startswith("/"))
async def on_private_text_shazam(
    message: Message,
    repo: DatabaseRepository,
    shazam_service: ShazamService,
    action_store: ActionStore,
    settings: Settings,
    subscription: Subscription,
    lang: str = "ru",
) -> None:
    query = (message.text or "").strip()
    if len(query) < 2 or len(query) > 300:
        return
    if extract_media_url_from_message(message) is not None:
        return
    await _run_text_search(
        message,
        query,
        repo=repo,
        shazam_service=shazam_service,
        action_store=action_store,
        settings=settings,
        subscription=subscription,
        lang=lang,
    )


@router.callback_query(TrackActionCb.filter())
async def on_track_action(
    callback: CallbackQuery,
    callback_data: TrackActionCb,
    repo: DatabaseRepository,
    downloader: MediaDownloader,
    shazam_service: ShazamService,
    action_store: ActionStore,
    settings: Settings,
    lang: str = "ru",
) -> None:
    if callback.message is None or callback.from_user is None:
        await callback.answer()
        return

    action = callback_data.action
    if action == "close":
        await callback.answer()
        with suppress(Exception):
            await callback.message.delete()
        return

    track = action_store.get(callback_data.token)
    if not isinstance(track, TrackInfo):
        await callback.answer(t(lang, "item_not_found"), show_alert=True)
        return

    if action == "pick":
        await callback.answer()
        if callback.message.bot is not None:
            with suppress(Exception):
                await callback.message.bot.send_chat_action(
                    chat_id=callback.message.chat.id,
                    action=ChatAction.TYPING,
                    message_thread_id=callback.message.message_thread_id,
                )
        await _send_track_card(callback.message, track, action_store, lang)
        return

    if action == "sav":
        await repo.add_audio_track(
            user_id=callback.from_user.id,
            track_key=track.track_key,
            title=track.title,
            artist=track.artist,
            duration=track.duration,
            source_url=track.shazam_url,
            lyrics_cached=track.lyrics,
        )
        await callback.answer(t(lang, "saved_to_audio_playlist"))
        return

    if action == "lyr":
        await callback.answer()
        lyrics = track.lyrics
        if not lyrics:
            async with loading_indicator(
                bot=callback.message.bot,
                chat_id=callback.message.chat.id,
                message_thread_id=callback.message.message_thread_id,
                title=t(lang, "loading_lyrics"),
                subtitle=f"{escape_html(track.artist)} — {escape_html(track.title)}",
                chat_action=ChatAction.TYPING,
            ):
                lyrics = await shazam_service.get_lyrics(
                    track.artist, track.title, track.track_key
                )
        if not lyrics:
            await callback.message.answer(
                t(
                    lang,
                    "lyrics_not_found",
                    artist=escape_html(track.artist),
                    title=escape_html(track.title),
                ),
                parse_mode="HTML",
            )
            return
        track.lyrics = lyrics
        header = t(
            lang,
            "lyrics_header",
            artist=escape_html(track.artist),
            title=escape_html(track.title),
        )
        for idx, chunk in enumerate(split_text_chunks(lyrics)):
            prefix = header if idx == 0 else ""
            await callback.message.answer(
                f"{prefix}{escape_html(chunk)}", parse_mode="HTML"
            )
        return

    if action == "dl":
        await callback.answer()
        async with loading_indicator(
            bot=callback.message.bot,
            chat_id=callback.message.chat.id,
            message_thread_id=callback.message.message_thread_id,
            title=t(lang, "downloading_track"),
            subtitle=f"{escape_html(track.artist)} — {escape_html(track.title)}",
            chat_action=ChatAction.UPLOAD_VOICE,
        ) as loader:
            async with temp_task_dir(settings.temp_path) as tmp_dir:
                media = await downloader.download_track_audio(
                    f"{track.artist} - {track.title}", tmp_dir, url=track.audio_url
                )
                if media is None:
                    await loader.fail(t(lang, "track_not_found"))
                    return
                await loader.set_stage(3, t(lang, "loading_step_uploading"))
                token = action_store.put(track)
                sent = await callback.message.answer_audio(
                    FSInputFile(media.file_path),
                    title=track.title,
                    performer=track.artist,
                    duration=media.duration,
                    caption=f"🎵 <b>{escape_html(track.artist)} — {escape_html(track.title)}</b>",
                    reply_markup=track_result_keyboard(lang, token, show_download=False),
                    parse_mode="HTML",
                )
                if sent.audio:
                    await repo.add_audio_track(
                        user_id=callback.from_user.id,
                        track_key=track.track_key,
                        title=track.title,
                        artist=track.artist,
                        duration=media.duration,
                        file_id=sent.audio.file_id,
                        source_url=track.shazam_url,
                        lyrics_cached=track.lyrics,
                    )
