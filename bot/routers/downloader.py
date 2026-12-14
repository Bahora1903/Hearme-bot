"""Social media URL downloader router (private chats and groups)."""

from __future__ import annotations

import logging
from contextlib import suppress

from aiogram import Bot, F, Router
from aiogram.enums import ChatAction, ChatType
from aiogram.filters import BaseFilter, Command, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.types import (
    CallbackQuery,
    FSInputFile,
    InputMediaPhoto,
    InputMediaVideo,
    Message,
)

from bot.config import Settings
from bot.db.models import Subscription, UserSettings
from bot.db.repositories import DatabaseRepository
from bot.keyboards import (
    MediaActionCb,
    downloaded_media_keyboard,
    track_result_keyboard,
)
from bot.locales import t
from bot.services import (
    ActionStore,
    DownloadError,
    FFmpegTools,
    FileTooLargeError,
    MediaDownloader,
    PrivateMediaError,
    ShazamService,
)
from bot.utils.loading import loading_indicator
from bot.utils.temp_files import temp_task_dir
from bot.utils.text import (
    escape_html,
    format_duration,
    format_platform_badge,
    truncate_text,
)
from bot.utils.url_parser import (
    ParsedMediaUrl,
    Platform,
    extract_any_media_url,
    extract_media_url_from_message,
)

logger = logging.getLogger(__name__)
router = Router(name="downloader")


def _is_explicit_group_trigger(message: Message, settings: Settings | None) -> bool:
    raw = (message.text or message.caption or "").lower()
    if settings and settings.bot_username:
        mention = f"@{settings.bot_username.lstrip('@').lower()}"
        if mention in raw:
            return True
    reply = message.reply_to_message
    if reply and reply.from_user and settings and settings.bot_username:
        if (reply.from_user.username or "").lower() == settings.bot_username.lstrip("@").lower():
            return True
    return False


class SupportedUrlFilter(BaseFilter):
    """Match messages containing a social media, direct video, or web media URL."""

    async def __call__(
        self, message: Message, settings: Settings | None = None
    ) -> dict[str, ParsedMediaUrl] | bool:
        parsed = extract_media_url_from_message(message)
        if parsed is None:
            return False
        if (
            message.chat.type in (ChatType.GROUP, ChatType.SUPERGROUP)
            and parsed.platform == Platform.WEB
            and not _is_explicit_group_trigger(message, settings)
        ):
            return False
        return {"parsed_url": parsed}


async def _check_download_quota(
    repo: DatabaseRepository,
    settings: Settings,
    subscription: Subscription,
    user_id: int,
) -> bool:
    if subscription.is_plus:
        return True
    usage = await repo.get_daily_usage(user_id)
    return usage.downloads_count < settings.free_daily_downloads


def _build_media_caption(title: str, platform: str, bot_username: str) -> str:
    clean_title = escape_html(truncate_text(title, 180))
    badge = format_platform_badge(platform)
    return f"📥 <b>{clean_title}</b>\n<i>{badge}</i> • @{bot_username.lstrip('@')}"


async def _process_url_download(
    message: Message,
    parsed_url: ParsedMediaUrl,
    *,
    repo: DatabaseRepository,
    downloader: MediaDownloader,
    action_store: ActionStore,
    settings: Settings,
    user_settings: UserSettings,
    subscription: Subscription,
    lang: str,
    explicit: bool = False,
) -> None:
    if message.from_user is None:
        return

    if not explicit and message.chat.type in (ChatType.GROUP, ChatType.SUPERGROUP):
        group_cfg = await repo.get_group_settings(message.chat.id)
        if not group_cfg.auto_download and not _is_explicit_group_trigger(
            message, settings
        ):
            return

    if not await _check_download_quota(
        repo, settings, subscription, message.from_user.id
    ):
        await message.reply(
            t(lang, "daily_limit_reached", limit=settings.free_daily_downloads),
            parse_mode="HTML",
        )
        return

    quality = user_settings.video_quality
    cache_key = f"{parsed_url.platform.value}:{parsed_url.url}:{quality}"
    cached = await repo.get_media_cache(cache_key)

    payload = {
        "url": parsed_url.url,
        "platform": parsed_url.platform.value,
        "title": cached.title if cached else f"{parsed_url.platform.value} Media",
        "file_id": cached.file_id if cached else None,
        "media_type": cached.media_type if cached else "video",
    }
    token = action_store.put(payload)

    if cached is not None:
        caption = _build_media_caption(
            cached.title, parsed_url.platform.value, settings.bot_username
        )
        markup = downloaded_media_keyboard(
            lang, token, is_video=(cached.media_type == "video")
        )
        try:
            if message.bot is not None:
                with suppress(Exception):
                    await message.bot.send_chat_action(
                        chat_id=message.chat.id,
                        action=(
                            ChatAction.UPLOAD_PHOTO
                            if cached.media_type == "photo"
                            else (
                                ChatAction.UPLOAD_VOICE
                                if cached.media_type == "audio"
                                else ChatAction.UPLOAD_VIDEO
                            )
                        ),
                        message_thread_id=message.message_thread_id,
                    )
            if cached.media_type == "photo":
                await message.reply_photo(
                    cached.file_id, caption=caption, reply_markup=markup, parse_mode="HTML"
                )
            elif cached.media_type == "audio":
                await message.reply_audio(
                    cached.file_id, caption=caption, parse_mode="HTML"
                )
            else:
                await message.reply_video(
                    cached.file_id, caption=caption, reply_markup=markup, parse_mode="HTML"
                )
            await repo.increment_usage(message.from_user.id, downloads=1)
            return
        except Exception:
            pass  # Cache miss or expired file_id -> re-download

    badge = format_platform_badge(parsed_url.platform.value)

    async with loading_indicator(
        bot=message.bot,
        chat_id=message.chat.id,
        title=t(lang, "downloading", platform=badge),
        subtitle=t(lang, "loading_step_fetching"),
        chat_action=ChatAction.UPLOAD_VIDEO,
        reply_to_message=message,
    ) as loader:
        async with temp_task_dir(settings.temp_path) as tmp_dir:
            try:
                if (
                    parsed_url.platform == Platform.YOUTUBE
                    and "music.youtube.com" in parsed_url.url.lower()
                ):
                    audio_item = await downloader.download_audio_from_url(
                        parsed_url.url, parsed_url.platform, tmp_dir
                    )
                    await loader.set_stage(
                        3, t(lang, "loading_step_uploading"), chat_action=ChatAction.UPLOAD_VOICE
                    )
                    caption = _build_media_caption(
                        audio_item.title, parsed_url.platform.value, settings.bot_username
                    )
                    sent = await message.reply_audio(
                        FSInputFile(audio_item.file_path),
                        title=truncate_text(audio_item.title, 80),
                        caption=caption,
                        parse_mode="HTML",
                    )
                    if sent.audio:
                        await repo.save_media_cache(
                            cache_key=cache_key,
                            platform=parsed_url.platform.value,
                            url=parsed_url.url,
                            quality=quality,
                            file_id=sent.audio.file_id,
                            media_type="audio",
                            title=audio_item.title,
                        )
                    await repo.increment_usage(message.from_user.id, downloads=1)
                    return

                result = await downloader.download_media(
                    parsed_url.url,
                    parsed_url.platform,
                    tmp_dir,
                    quality=quality,
                    include_audio=user_settings.auto_audio,
                )
            except PrivateMediaError:
                await loader.fail(t(lang, "download_error_private"))
                return
            except FileTooLargeError as exc:
                await loader.fail(
                    t(
                        lang,
                        "download_error_too_large",
                        size_mb=exc.size_bytes / (1024 * 1024),
                        limit_mb=settings.max_file_size_mb,
                    )
                )
                return
            except DownloadError as exc:
                logger.info("Download error for %s: %s", parsed_url.url, exc)
                await loader.fail(t(lang, "download_error_generic", platform=badge))
                return
            except Exception as exc:
                logger.exception("Unexpected error downloading %s: %s", parsed_url.url, exc)
                await loader.fail(t(lang, "download_error_generic", platform=badge))
                return

            payload["title"] = result.title
            caption = _build_media_caption(
                result.title, parsed_url.platform.value, settings.bot_username
            )
            first_type = result.items[0].media_type
            upload_action = (
                ChatAction.UPLOAD_PHOTO
                if first_type == "photo"
                else (
                    ChatAction.UPLOAD_VOICE
                    if first_type == "audio"
                    else ChatAction.UPLOAD_VIDEO
                )
            )
            await loader.set_stage(
                3, t(lang, "loading_step_uploading"), chat_action=upload_action
            )

            if len(result.items) > 1:
                media_group = []
                for idx, item in enumerate(result.items[:10]):
                    item_caption = caption if idx == 0 else None
                    if item.media_type == "photo":
                        media_group.append(
                            InputMediaPhoto(
                                media=FSInputFile(item.file_path),
                                caption=item_caption,
                                parse_mode="HTML" if item_caption else None,
                            )
                        )
                    else:
                        media_group.append(
                            InputMediaVideo(
                                media=FSInputFile(item.file_path),
                                caption=item_caption,
                                parse_mode="HTML" if item_caption else None,
                                width=item.width,
                                height=item.height,
                                duration=item.duration,
                                supports_streaming=True,
                            )
                        )
                sent_list = await message.reply_media_group(media_group)
                first_sent = sent_list[0] if sent_list else None
                first_fid = (
                    first_sent.video.file_id
                    if first_sent and first_sent.video
                    else (
                        first_sent.photo[-1].file_id
                        if first_sent and first_sent.photo
                        else None
                    )
                )
                payload["file_id"] = first_fid
                payload["media_type"] = first_type
                has_video = any(i.media_type == "video" for i in result.items)
                clean_title = escape_html(truncate_text(result.title, 140))
                await message.reply(
                    f"✨ <b>{clean_title}</b>\n<i>{badge}</i>",
                    reply_markup=downloaded_media_keyboard(
                        lang, token, is_video=has_video
                    ),
                    parse_mode="HTML",
                )
            else:
                item = result.items[0]
                is_video = item.media_type == "video"
                markup = downloaded_media_keyboard(lang, token, is_video=is_video)
                if item.media_type == "photo":
                    sent = await message.reply_photo(
                        FSInputFile(item.file_path),
                        caption=caption,
                        reply_markup=markup,
                        parse_mode="HTML",
                    )
                    fid = sent.photo[-1].file_id if sent.photo else ""
                elif item.media_type == "audio":
                    sent = await message.reply_audio(
                        FSInputFile(item.file_path),
                        caption=caption,
                        parse_mode="HTML",
                    )
                    fid = sent.audio.file_id if sent.audio else ""
                else:
                    sent = await message.reply_video(
                        FSInputFile(item.file_path),
                        caption=caption,
                        reply_markup=markup,
                        parse_mode="HTML",
                        width=item.width,
                        height=item.height,
                        duration=item.duration,
                        supports_streaming=True,
                    )
                    fid = sent.video.file_id if sent.video else ""

                payload["file_id"] = fid
                payload["media_type"] = item.media_type
                if fid:
                    await repo.save_media_cache(
                        cache_key=cache_key,
                        platform=parsed_url.platform.value,
                        url=parsed_url.url,
                        quality=quality,
                        file_id=fid,
                        media_type=item.media_type,
                        title=result.title,
                    )

            if result.audio_path and result.audio_path.exists():
                await message.reply_audio(
                    FSInputFile(result.audio_path),
                    title=result.title,
                )

            await repo.increment_usage(message.from_user.id, downloads=1)


@router.message(Command("video", "dl"))
async def cmd_video_download(
    message: Message,
    command: CommandObject,
    state: FSMContext,
    repo: DatabaseRepository,
    downloader: MediaDownloader,
    action_store: ActionStore,
    settings: Settings,
    user_settings: UserSettings,
    subscription: Subscription,
    lang: str = "ru",
) -> None:
    await state.clear()
    parsed_url = (
        extract_any_media_url(command.args or "")
        or extract_media_url_from_message(message)
        or extract_media_url_from_message(message.reply_to_message)
    )
    if parsed_url is None:
        await message.reply(t(lang, "video_link_hint"), parse_mode="HTML")
        return

    await _process_url_download(
        message,
        parsed_url,
        repo=repo,
        downloader=downloader,
        action_store=action_store,
        settings=settings,
        user_settings=user_settings,
        subscription=subscription,
        lang=lang,
        explicit=True,
    )


@router.message(SupportedUrlFilter())
async def on_supported_url(
    message: Message,
    parsed_url: ParsedMediaUrl,
    repo: DatabaseRepository,
    downloader: MediaDownloader,
    action_store: ActionStore,
    settings: Settings,
    user_settings: UserSettings,
    subscription: Subscription,
    lang: str = "ru",
) -> None:
    await _process_url_download(
        message,
        parsed_url,
        repo=repo,
        downloader=downloader,
        action_store=action_store,
        settings=settings,
        user_settings=user_settings,
        subscription=subscription,
        lang=lang,
        explicit=False,
    )


@router.callback_query(MediaActionCb.filter(F.action.in_({"aud", "shz", "sav"})))
async def on_media_action(
    callback: CallbackQuery,
    callback_data: MediaActionCb,
    bot: Bot,
    repo: DatabaseRepository,
    downloader: MediaDownloader,
    shazam_service: ShazamService,
    ffmpeg: FFmpegTools,
    action_store: ActionStore,
    settings: Settings,
    lang: str = "ru",
) -> None:
    if callback.message is None or callback.from_user is None:
        await callback.answer()
        return

    payload = action_store.get(callback_data.token)
    if not isinstance(payload, dict) or "url" not in payload:
        await callback.answer(t(lang, "item_not_found"), show_alert=True)
        return

    action = callback_data.action
    url = str(payload["url"])
    platform = Platform(payload["platform"])
    title = str(payload.get("title") or "Media")
    badge = format_platform_badge(platform.value)

    if action == "sav":
        await repo.add_video_item(
            user_id=callback.from_user.id,
            platform=platform.value,
            title=title,
            source_url=url,
            file_id=payload.get("file_id"),
            media_type=str(payload.get("media_type") or "video"),
        )
        await callback.answer(t(lang, "saved_to_video_playlist"))
        return

    if action == "aud":
        await callback.answer()
        async with loading_indicator(
            bot=bot,
            chat_id=callback.message.chat.id,
            message_thread_id=callback.message.message_thread_id,
            title=t(lang, "extracting_audio"),
            subtitle=t(lang, "loading_step_processing"),
            chat_action=ChatAction.UPLOAD_VOICE,
        ) as loader:
            async with temp_task_dir(settings.temp_path) as tmp_dir:
                try:
                    if callback.message.video and ffmpeg.is_available():
                        vid_path = tmp_dir / "source.mp4"
                        aud_path = tmp_dir / "audio.mp3"
                        await bot.download(callback.message.video.file_id, destination=vid_path)
                        await ffmpeg.extract_full_audio(vid_path, aud_path)
                        await loader.set_stage(3, t(lang, "loading_step_uploading"))
                        await callback.message.answer_audio(
                            FSInputFile(aud_path), title=truncate_text(title, 80)
                        )
                    else:
                        media = await downloader.download_audio_from_url(url, platform, tmp_dir)
                        await loader.set_stage(3, t(lang, "loading_step_uploading"))
                        await callback.message.answer_audio(
                            FSInputFile(media.file_path), title=truncate_text(media.title, 80)
                        )
                except FileTooLargeError as exc:
                    await loader.fail(
                        t(
                            lang,
                            "download_error_too_large",
                            size_mb=exc.size_bytes / (1024 * 1024),
                            limit_mb=settings.max_file_size_mb,
                        )
                    )
                except Exception as exc:
                    logger.warning("Audio extraction failed for %s: %s", url, exc)
                    await loader.fail(t(lang, "download_error_generic", platform=badge))
        return

    if action == "shz":
        await callback.answer()
        async with loading_indicator(
            bot=bot,
            chat_id=callback.message.chat.id,
            message_thread_id=callback.message.message_thread_id,
            title=t(lang, "recognizing"),
            subtitle=t(lang, "loading_step_snippet"),
            chat_action=ChatAction.TYPING,
        ) as loader:
            async with temp_task_dir(settings.temp_path) as tmp_dir:
                try:
                    snippet = tmp_dir / "snippet.mp3"
                    if callback.message.video:
                        src = tmp_dir / "src.mp4"
                        await bot.download(callback.message.video.file_id, destination=src)
                        if ffmpeg.is_available():
                            await ffmpeg.extract_audio_snippet(src, snippet)
                        else:
                            snippet = src
                    else:
                        media = await downloader.download_audio_from_url(url, platform, tmp_dir)
                        if ffmpeg.is_available():
                            await ffmpeg.extract_audio_snippet(media.file_path, snippet)
                        else:
                            snippet = media.file_path

                    await loader.set_stage(2, t(lang, "loading_step_shazam"))
                    track = await shazam_service.recognize_file(snippet)
                    if track is None:
                        await loader.fail(t(lang, "track_not_found"))
                        return

                    trk_token = action_store.put(track)
                    meta_parts: list[str] = []
                    if track.album:
                        meta_parts.append(f"💿 {escape_html(track.album)}")
                    if track.duration:
                        meta_parts.append(f"⏱ {format_duration(track.duration)}")
                    extra = f"\n{' • '.join(meta_parts)}" if meta_parts else ""
                    await loader.finish_with_text(
                        t(
                            lang,
                            "shazam_result",
                            artist=escape_html(track.artist),
                            title=escape_html(track.title),
                            extra=extra,
                        ),
                        reply_markup=track_result_keyboard(lang, trk_token),
                    )
                except Exception as exc:
                    logger.warning("Shazam from video failed: %s", exc)
                    await loader.fail(t(lang, "track_not_found"))
