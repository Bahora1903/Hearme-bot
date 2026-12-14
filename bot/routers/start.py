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
from bot.keyboards import NavMenuCb, movie_trailer_keyboard, start_keyboard
from bot.locales import t
from bot.routers.charts import send_chart_page
from bot.routers.movies import send_movies_prompt
from bot.routers.playlists import send_audio_playlist, send_video_playlist
from bot.routers.settings import send_settings_menu
from bot.routers.subscription import send_gift_menu, send_plus_menu
from bot.services import ActionStore, ChartsService, MovieInfo, MovieService
from bot.utils.loading import safe_edit_or_answer
from bot.utils.text import escape_html

router = Router(name="start")


def _format_expiry(expires_at: str | None) -> str:
    if not expires_at:
        return "-"
    try:
        return datetime.fromisoformat(expires_at).strftime("%Y-%m-%d")
    except ValueError:
        return expires_at


async def _handle_movie_deeplink(
    message: Message,
    arg: str,
    movie_service: MovieService,
    action_store: ActionStore,
    lang: str,
) -> bool:
    movie: MovieInfo | None = None
    if arg.startswith("mov_tok_"):
        cached = action_store.get(arg.removeprefix("mov_tok_"))
        if isinstance(cached, MovieInfo):
            movie = cached
    elif arg.startswith("mov_imdb_"):
        imdb_id = arg.removeprefix("mov_imdb_").strip()
        if imdb_id:
            movie = await movie_service.get_movie_details(
                MovieInfo(movie_key=f"imdb:{imdb_id}", title=imdb_id, imdb_id=imdb_id),
                lang=lang,
            )
    elif arg.startswith("mov_kp_"):
        kp_id = arg.removeprefix("mov_kp_").strip()
        if kp_id:
            movie = await movie_service.get_movie_details(
                MovieInfo(movie_key=f"kp:{kp_id}", title=kp_id, kp_id=kp_id),
                lang=lang,
            )
    elif arg.startswith("mov_tmdb_"):
        raw = arg.removeprefix("mov_tmdb_").strip()
        if "_" in raw:
            mtype, tid = raw.split("_", 1)
            movie = await movie_service.get_movie_details(
                MovieInfo(movie_key=f"tmdb:{mtype}:{tid}", title=tid, tmdb_id=f"{mtype}:{tid}"),
                lang=lang,
            )

    if movie is None:
        return False

    yt_url, _ = await movie_service.find_trailer(movie, lang=lang)
    if not yt_url:
        await message.answer(t(lang, "movies_trailer_not_found"), parse_mode="HTML")
        return True

    tok = action_store.put(movie)
    await message.answer(
        f"🎬 <b>{escape_html(movie.title)}</b>\n{yt_url}",
        reply_markup=movie_trailer_keyboard(lang, yt_url, tok),
        parse_mode="HTML",
    )
    return True


@router.message(CommandStart())
async def cmd_start(
    message: Message,
    command: CommandObject,
    state: FSMContext,
    repo: DatabaseRepository,
    movie_service: MovieService,
    action_store: ActionStore,
    settings: Settings,
    lang: str = "ru",
) -> None:
    await state.clear()

    if command.args and command.args.startswith("mov_"):
        if await _handle_movie_deeplink(
            message, command.args, movie_service, action_store, lang
        ):
            return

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
async def cmd_help(
    message: Message, state: FSMContext, settings: Settings, lang: str = "ru"
) -> None:
    await state.clear()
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

    if target == "movies":
        await send_movies_prompt(callback.message, state, lang, edit=True)
    elif target == "gift":
        await send_gift_menu(callback.message, state, settings, lang, edit=True)
    else:
        await state.clear()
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
