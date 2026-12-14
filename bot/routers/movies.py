"""Movies & series search router (/movies, /movie, /film, /kino, inline search, /admin_movies)."""

from __future__ import annotations

import asyncio
import logging
from contextlib import suppress

from aiogram import Bot, F, Router
from aiogram.dispatcher.event.bases import SkipHandler
from aiogram.enums import ChatAction
from aiogram.filters import Command, CommandObject, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    FSInputFile,
    InlineQuery,
    InlineQueryResultArticle,
    InputTextMessageContent,
    Message,
)

from bot.config import Settings
from bot.db.models import UserSettings
from bot.db.repositories import DatabaseRepository
from bot.keyboards import (
    AdminMovieCb,
    MovieActionCb,
    admin_movies_keyboard,
    downloaded_media_keyboard,
    movie_card_keyboard,
    movie_inline_share_keyboard,
    movie_prompt_keyboard,
    movie_results_keyboard,
    movie_trailer_keyboard,
    start_keyboard,
)
from bot.locales import t
from bot.services import (
    ActionStore,
    DownloadError,
    FileTooLargeError,
    MediaDownloader,
    MovieInfo,
    MovieService,
    PrivateMediaError,
)
from bot.utils.loading import loading_indicator, safe_edit_or_answer
from bot.utils.temp_files import temp_task_dir
from bot.utils.text import escape_html, truncate_text
from bot.utils.url_parser import Platform, extract_media_url_from_message

logger = logging.getLogger(__name__)
router = Router(name="movies")


class MovieState(StatesGroup):
    waiting_query = State()


class AdminMovieState(StatesGroup):
    waiting_key = State()


def _mask_key(val: str) -> str:
    if not val:
        return "—"
    if len(val) <= 6:
        return "••••"
    return f"••••{val[-4:]}"


def format_movie_card(
    movie: MovieInfo,
    lang: str,
    *,
    show_admin_hint: bool = False,
    max_desc_len: int = 380,
    max_total_len: int | None = None,
) -> str:
    """Format a rich Telegram HTML movie card with ratings, year, genres, director, and cast."""
    lines: list[str] = []
    title_html = f"🎬 <b>{escape_html(movie.title)}</b>"
    if movie.original_title and movie.original_title.lower() != movie.title.lower():
        title_html += f" <i>({escape_html(movie.original_title)})</i>"
    lines.append(title_html)

    meta_parts: list[str] = []
    if movie.year:
        meta_parts.append(f"📅 {escape_html(movie.year)}")
    if movie.duration_min:
        meta_parts.append(f"⏱ {movie.duration_min} {t(lang, 'movies_lbl_min')}")
    if meta_parts:
        lines.append(" • ".join(meta_parts))

    rating_parts: list[str] = []
    if movie.rating_kp:
        rating_parts.append(f"КП {escape_html(movie.rating_kp)}")
    if movie.rating_imdb:
        rating_parts.append(f"IMDb {escape_html(movie.rating_imdb)}")
    if movie.rating_tmdb:
        rating_parts.append(f"TMDB {escape_html(movie.rating_tmdb)}")
    if rating_parts:
        lines.append(f"⭐️ <b>{t(lang, 'movies_lbl_ratings')}:</b> {' • '.join(rating_parts)}")

    if movie.genres:
        lines.append(
            f"🎭 <b>{t(lang, 'movies_lbl_genres')}:</b> {escape_html(', '.join(movie.genres[:5]))}"
        )
    elif movie.kind:
        lines.append(f"🎭 {escape_html(movie.kind)}")

    if movie.director:
        lines.append(
            f"🎥 <b>{t(lang, 'movies_lbl_director')}:</b> {escape_html(movie.director)}"
        )

    if movie.actors:
        lines.append(
            f"👥 <b>{t(lang, 'movies_lbl_cast')}:</b> {escape_html(', '.join(movie.actors[:2]))}"
        )

    text = "\n".join(lines)
    hint = t(lang, "movies_admin_hint") if show_admin_hint else ""
    if movie.description:
        budget = max_desc_len
        if max_total_len is not None:
            remaining = max_total_len - len(text) - len(hint) - 2
            budget = min(budget, max(0, remaining))
        if budget >= 24:
            text += "\n\n" + escape_html(truncate_text(movie.description, budget))

    if hint:
        text += hint
    return text


async def send_movies_prompt(
    message: Message,
    state: FSMContext,
    lang: str,
    *,
    edit: bool = False,
) -> None:
    await state.set_state(MovieState.waiting_query)
    await safe_edit_or_answer(
        message,
        t(lang, "movies_prompt"),
        reply_markup=movie_prompt_keyboard(lang),
        edit=edit,
    )


async def run_movie_search(
    message: Message,
    query: str,
    *,
    movie_service: MovieService,
    action_store: ActionStore,
    lang: str,
) -> None:
    async with loading_indicator(
        bot=message.bot,
        chat_id=message.chat.id,
        title=t(lang, "movies_searching"),
        subtitle=escape_html(truncate_text(query, 48)),
        chat_action=ChatAction.TYPING,
        reply_to_message=message,
    ) as loader:
        movies = await movie_service.search_movies(query, lang=lang, limit=8)
        if not movies:
            await loader.fail(
                t(lang, "movies_not_found", query=escape_html(query)),
                reply_markup=movie_prompt_keyboard(lang),
            )
            return

        tokens = [action_store.put(m) for m in movies]
        await loader.finish_with_text(
            t(lang, "movies_results_header", query=escape_html(query)),
            reply_markup=movie_results_keyboard(movies, tokens, query, lang),
        )


@router.message(Command("movies", "movie", "film", "kino"))
async def cmd_movies(
    message: Message,
    command: CommandObject,
    state: FSMContext,
    movie_service: MovieService,
    action_store: ActionStore,
    lang: str = "ru",
) -> None:
    args = (command.args or "").strip()
    if args:
        await state.set_state(MovieState.waiting_query)
        await run_movie_search(
            message,
            args,
            movie_service=movie_service,
            action_store=action_store,
            lang=lang,
        )
        return
    await send_movies_prompt(message, state, lang)


@router.message(StateFilter(MovieState.waiting_query), F.text, ~F.text.startswith("/"))
async def on_movie_query_input(
    message: Message,
    movie_service: MovieService,
    action_store: ActionStore,
    lang: str = "ru",
) -> None:
    if extract_media_url_from_message(message) is not None:
        raise SkipHandler()

    query = (message.text or "").strip()
    if len(query) < 2 or len(query) > 200:
        return

    await run_movie_search(
        message,
        query,
        movie_service=movie_service,
        action_store=action_store,
        lang=lang,
    )


@router.callback_query(MovieActionCb.filter())
async def on_movie_action(
    callback: CallbackQuery,
    callback_data: MovieActionCb,
    state: FSMContext,
    movie_service: MovieService,
    downloader: MediaDownloader,
    action_store: ActionStore,
    settings: Settings,
    user_settings: UserSettings,
    lang: str = "ru",
) -> None:
    if callback.message is None or callback.from_user is None:
        await callback.answer()
        return

    action = callback_data.action
    if action == "exit":
        await state.clear()
        await callback.answer()
        await safe_edit_or_answer(
            callback.message,
            t(lang, "welcome", bot_username=settings.bot_username.lstrip("@")),
            reply_markup=start_keyboard(lang, settings.bot_username),
            edit=True,
        )
        return

    if action == "again":
        await callback.answer()
        await state.set_state(MovieState.waiting_query)
        await callback.message.answer(
            t(lang, "movies_prompt"),
            reply_markup=movie_prompt_keyboard(lang),
            parse_mode="HTML",
        )
        return

    movie = action_store.get(callback_data.token)
    if not isinstance(movie, MovieInfo):
        await callback.answer(t(lang, "item_not_found"), show_alert=True)
        return

    if action == "pick":
        await callback.answer()
        async with loading_indicator(
            bot=callback.message.bot,
            chat_id=callback.message.chat.id,
            message_thread_id=callback.message.message_thread_id,
            title=t(lang, "movies_loading_card"),
            subtitle=escape_html(truncate_text(movie.title, 48)),
            chat_action=ChatAction.TYPING,
        ) as loader:
            detailed = await movie_service.get_movie_details(movie, lang=lang)
            token = action_store.put(detailed)
            is_admin = callback.from_user.id in settings.admin_ids
            has_keys = await movie_service.has_rich_keys()
            caption = format_movie_card(
                detailed,
                lang,
                show_admin_hint=(is_admin and not has_keys),
                max_total_len=980 if detailed.poster_url else None,
            )
            markup = movie_card_keyboard(lang, detailed, token)

            if detailed.poster_url:
                try:
                    await loader.dismiss()
                    await callback.message.answer_photo(
                        detailed.poster_url,
                        caption=caption,
                        reply_markup=markup,
                        parse_mode="HTML",
                    )
                    return
                except Exception as exc:
                    logger.debug("Poster send failed (%s): %s", detailed.poster_url, exc)

            await loader.finish_with_text(caption, reply_markup=markup)
        return

    if action == "trl":
        await callback.answer()
        async with loading_indicator(
            bot=callback.message.bot,
            chat_id=callback.message.chat.id,
            message_thread_id=callback.message.message_thread_id,
            title=t(lang, "movies_trailer_searching"),
            subtitle=escape_html(truncate_text(movie.title, 48)),
            chat_action=ChatAction.TYPING,
        ) as loader:
            yt_url, _ = await movie_service.find_trailer(movie, lang=lang)
            if not yt_url:
                await loader.fail(t(lang, "movies_trailer_not_found"))
                return
            token = action_store.put(movie)
            await loader.finish_with_text(
                f"🎬 <b>{escape_html(movie.title)}</b>\n{yt_url}",
                reply_markup=movie_trailer_keyboard(lang, yt_url, token),
                disable_web_page_preview=False,
            )
        return

    if action == "dltrl":
        await callback.answer()
        yt_url = movie.trailer_url
        if not yt_url:
            yt_url, _ = await movie_service.find_trailer(movie, lang=lang)
        if not yt_url:
            await callback.message.answer(t(lang, "movies_trailer_not_found"), parse_mode="HTML")
            return

        async with loading_indicator(
            bot=callback.message.bot,
            chat_id=callback.message.chat.id,
            message_thread_id=callback.message.message_thread_id,
            title=t(lang, "movies_trailer_downloading"),
            subtitle=escape_html(truncate_text(movie.title, 48)),
            chat_action=ChatAction.UPLOAD_VIDEO,
        ) as loader:
            async with temp_task_dir(settings.temp_path) as tmp_dir:
                try:
                    try:
                        result = await downloader.download_media(
                            yt_url,
                            Platform.YOUTUBE,
                            tmp_dir,
                            quality=user_settings.video_quality,
                        )
                    except (PrivateMediaError, DownloadError) as first_exc:
                        if isinstance(first_exc, FileTooLargeError):
                            raise
                        fallback_url, _ = await movie_service.find_trailer(
                            movie, lang=lang, force_search=True
                        )
                        if not fallback_url or fallback_url == yt_url:
                            raise
                        yt_url = fallback_url
                        result = await downloader.download_media(
                            yt_url,
                            Platform.YOUTUBE,
                            tmp_dir,
                            quality=user_settings.video_quality,
                        )
                    item = next((i for i in result.items if i.media_type == "video"), result.items[0])
                    await loader.set_stage(3, t(lang, "loading_step_uploading"))
                    med_token = action_store.put(
                        {
                            "url": yt_url,
                            "platform": Platform.YOUTUBE.value,
                            "title": f"{movie.title} — Trailer",
                            "file_id": None,
                            "media_type": "video",
                        }
                    )
                    await callback.message.answer_video(
                        FSInputFile(item.file_path),
                        caption=f"🎬 <b>{escape_html(movie.title)}</b>\n<i>▶️ YouTube Trailer</i>",
                        reply_markup=downloaded_media_keyboard(lang, med_token, is_video=True),
                        parse_mode="HTML",
                        width=item.width,
                        height=item.height,
                        duration=item.duration,
                        supports_streaming=True,
                    )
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
                    await loader.fail(
                        t(lang, "download_error_generic", platform="▶️ YouTube")
                    )
                except Exception as exc:
                    logger.warning("Trailer download failed: %s", exc)
                    await loader.fail(t(lang, "movies_trailer_not_found"))


@router.inline_query()
async def on_inline_movie_query(
    inline_query: InlineQuery,
    movie_service: MovieService,
    action_store: ActionStore,
    settings: Settings,
    lang: str = "ru",
) -> None:
    query = inline_query.query.strip()
    if len(query) < 2:
        await inline_query.answer([], cache_time=5, is_personal=True)
        return

    movies = await movie_service.search_movies(query, lang=lang, limit=8)
    if movies:
        with suppress(Exception):
            await asyncio.wait_for(
                asyncio.gather(
                    *(movie_service.get_movie_details(m, lang=lang) for m in movies[:4]),
                    return_exceptions=True,
                ),
                timeout=2.5,
            )

    results: list[InlineQueryResultArticle] = []
    for idx, movie in enumerate(movies):
        year_part = f" ({movie.year})" if movie.year else ""
        desc_parts = [p for p in (movie.kind, ", ".join(movie.actors[:2])) if p]
        card_text = format_movie_card(movie, lang, max_desc_len=350)
        tok = action_store.put(movie)
        results.append(
            InlineQueryResultArticle(
                id=f"mov_{idx}_{movie.movie_key}"[:64],
                title=f"{movie.title}{year_part}",
                description=" • ".join(desc_parts) if desc_parts else None,
                thumbnail_url=movie.poster_url,
                input_message_content=InputTextMessageContent(
                    message_text=card_text,
                    parse_mode="HTML",
                    disable_web_page_preview=False,
                ),
                reply_markup=movie_inline_share_keyboard(
                    lang, movie, settings.bot_username, token=tok
                ),
            )
        )

    await inline_query.answer(results, cache_time=60, is_personal=True)


async def _render_admin_movies(movie_service: MovieService, lang: str) -> str:
    keys = await movie_service.get_api_keys()
    return t(
        lang,
        "movies_admin_title",
        kp_status=_mask_key(keys["kinopoisk"]),
        tmdb_status=_mask_key(keys["tmdb"]),
        omdb_status=_mask_key(keys["omdb"]),
    )


@router.message(Command("admin_movies"))
async def cmd_admin_movies(
    message: Message,
    state: FSMContext,
    movie_service: MovieService,
    settings: Settings,
    lang: str = "ru",
) -> None:
    if message.from_user is None or message.from_user.id not in settings.admin_ids:
        await message.reply(t(lang, "movies_admin_denied"), parse_mode="HTML")
        return
    await state.clear()
    await message.reply(
        await _render_admin_movies(movie_service, lang),
        reply_markup=admin_movies_keyboard(lang),
        parse_mode="HTML",
    )


@router.callback_query(AdminMovieCb.filter())
async def on_admin_movie_cb(
    callback: CallbackQuery,
    callback_data: AdminMovieCb,
    state: FSMContext,
    repo: DatabaseRepository,
    movie_service: MovieService,
    settings: Settings,
    lang: str = "ru",
) -> None:
    if callback.from_user is None or callback.from_user.id not in settings.admin_ids:
        await callback.answer(t(lang, "movies_admin_denied"), show_alert=True)
        return
    if callback.message is None:
        await callback.answer()
        return

    action = callback_data.action
    if action == "close":
        await state.clear()
        with suppress(Exception):
            await callback.message.delete()
        await callback.answer()
        return

    clear_map = {
        "clr_kp": ("kinopoisk_api_key", "Kinopoisk"),
        "clr_tmdb": ("tmdb_api_key", "TMDB"),
        "clr_omdb": ("omdb_api_key", "OMDb"),
    }
    if action in clear_map:
        db_key, provider = clear_map[action]
        await repo.set_app_config(db_key, None)
        await callback.answer(t(lang, "movies_admin_cleared", provider=provider))
        await safe_edit_or_answer(
            callback.message,
            await _render_admin_movies(movie_service, lang),
            reply_markup=admin_movies_keyboard(lang),
            edit=True,
        )
        return

    set_map = {
        "set_kp": ("kinopoisk_api_key", "Kinopoisk"),
        "set_tmdb": ("tmdb_api_key", "TMDB"),
        "set_omdb": ("omdb_api_key", "OMDb"),
    }
    if action in set_map:
        db_key, provider = set_map[action]
        await state.set_state(AdminMovieState.waiting_key)
        await state.update_data(admin_movie_key=db_key, admin_movie_provider=provider)
        await callback.answer()
        await callback.message.answer(
            t(lang, "movies_admin_enter_key", provider=provider),
            parse_mode="HTML",
        )


@router.message(StateFilter(AdminMovieState.waiting_key), F.text)
async def on_admin_movie_key_input(
    message: Message,
    state: FSMContext,
    repo: DatabaseRepository,
    movie_service: MovieService,
    settings: Settings,
    lang: str = "ru",
) -> None:
    if message.from_user is None or message.from_user.id not in settings.admin_ids:
        await state.clear()
        return
    raw = (message.text or "").strip()
    if raw == "/cancel":
        await state.clear()
        await message.reply(await _render_admin_movies(movie_service, lang), reply_markup=admin_movies_keyboard(lang), parse_mode="HTML")
        return

    data = await state.get_data()
    db_key = str(data.get("admin_movie_key") or "")
    provider = str(data.get("admin_movie_provider") or "API")
    if db_key:
        await repo.set_app_config(db_key, raw)
    await state.clear()
    with suppress(Exception):
        await message.delete()
    await message.answer(
        t(lang, "movies_admin_saved", provider=provider),
        parse_mode="HTML",
    )
    await message.answer(
        await _render_admin_movies(movie_service, lang),
        reply_markup=admin_movies_keyboard(lang),
        parse_mode="HTML",
    )
