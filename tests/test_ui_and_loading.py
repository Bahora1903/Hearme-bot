"""Tests for UI design, keyboards, button styles, and LoadingIndicator."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

from aiogram.enums import ChatAction
from aiogram.exceptions import TelegramBadRequest
from aiogram.methods import EditMessageText
from aiogram.types import Message

from bot.config import Settings
from bot.db.models import AudioPlaylistItem, UserSettings, VideoPlaylistItem
from bot.keyboards import (
    NavMenuCb,
    PlaylistItemCb,
    charts_keyboard,
    downloaded_media_keyboard,
    gift_link_keyboard,
    plus_plans_keyboard,
    search_results_keyboard,
    settings_keyboard,
    start_keyboard,
    track_result_keyboard,
    audio_playlist_keyboard,
    video_playlist_keyboard,
)
from bot.services.base import ChartTrack, TrackInfo
from bot.utils.loading import loading_indicator, safe_edit_or_answer
from bot.utils.text import format_platform_badge, truncate_text


def test_truncate_and_platform_badge() -> None:
    assert truncate_text("Hello   world\nfrom   bot", 50) == "Hello world from bot"
    assert truncate_text("Very long song title here", 12) == "Very long s…"
    assert format_platform_badge("tiktok") == "🎵 TikTok"
    assert format_platform_badge("instagram") == "📸 Instagram"


def test_start_keyboard_layout_and_styles() -> None:
    kb = start_keyboard("ru", "TinglaBot")
    assert len(kb.inline_keyboard) == 5
    plus_btn = kb.inline_keyboard[2][0]
    assert plus_btn.style == "primary"
    assert plus_btn.callback_data == NavMenuCb(target="plus").pack()
    add_group_btn = kb.inline_keyboard[3][1]
    assert add_group_btn.url == "https://t.me/TinglaBot?startgroup=true"
    movies_btn = kb.inline_keyboard[4][0]
    assert movies_btn.callback_data == NavMenuCb(target="movies").pack()


def test_settings_keyboard_direct_quality_and_home_button() -> None:
    us = UserSettings(user_id=1, language="uz", video_quality="720", auto_audio=True)
    kb = settings_keyboard(us)
    # Row 0: languages, Row 1: quality pills, Row 2: auto_audio, Row 3: notif, Row 4: menu
    assert len(kb.inline_keyboard) == 5
    lang_row = kb.inline_keyboard[0]
    assert any(btn.style == "primary" and "✅" in btn.text for btn in lang_row)
    qual_row = kb.inline_keyboard[1]
    assert len(qual_row) == 4
    assert any(btn.style == "primary" and "720p" in btn.text for btn in qual_row)
    assert kb.inline_keyboard[-1][0].callback_data == NavMenuCb(target="home").pack()


def test_charts_and_playlists_keyboards_have_medals_pagination_and_home() -> None:
    tracks = [
        ChartTrack(rank=i, title=f"Track {i}", artist=f"Artist {i}", track_key=str(i))
        for i in range(1, 12)
    ]
    kb = charts_keyboard("en", "top", tracks, page=1, per_page=8)
    assert kb.inline_keyboard[0][0].text.startswith("🥇")
    assert kb.inline_keyboard[1][0].text.startswith("🥈")
    assert kb.inline_keyboard[2][0].text.startswith("🥉")
    # Pagination row has page indicator + next arrow
    pag_row = kb.inline_keyboard[-2]
    assert any("1/2" in btn.text for btn in pag_row)
    assert kb.inline_keyboard[-1][0].callback_data == NavMenuCb(target="home").pack()

    aud_items = [
        AudioPlaylistItem(
            id=10,
            user_id=1,
            track_key="k1",
            title="Song",
            artist="Singer",
            duration=180,
            file_id=None,
            source_url=None,
            lyrics_cached=None,
            created_at="",
        )
    ]
    akb = audio_playlist_keyboard("ru", aud_items, page=2, total_pages=3)
    unpacked = PlaylistItemCb.unpack(akb.inline_keyboard[0][0].callback_data)
    assert unpacked.page == 2

    vid_items = [
        VideoPlaylistItem(
            id=20,
            user_id=1,
            platform="tiktok",
            title="Funny Video",
            source_url="https://tiktok.com/@a/video/1",
            file_id=None,
            media_type="video",
            created_at="",
        )
    ]
    vkb = video_playlist_keyboard("ru", vid_items, page=1, total_pages=1)
    assert vkb.inline_keyboard[-1][0].callback_data == NavMenuCb(target="home").pack()


def test_gift_link_and_track_and_media_keyboards() -> None:
    gkb = gift_link_keyboard("en", "https://t.me/TinglaBot?start=gift_abc")
    copy_btn = gkb.inline_keyboard[0][0]
    assert copy_btn.copy_text is not None
    assert copy_btn.copy_text.text == "https://t.me/TinglaBot?start=gift_abc"
    assert copy_btn.style == "primary"

    mkb_vid = downloaded_media_keyboard("ru", "tok1", is_video=True)
    assert len(mkb_vid.inline_keyboard) == 2
    mkb_pic = downloaded_media_keyboard("ru", "tok2", is_video=False)
    assert len(mkb_pic.inline_keyboard) == 1

    tkb = track_result_keyboard("ru", "tok3", show_download=True)
    assert tkb.inline_keyboard[1][0].style == "primary"

    sr_kb = search_results_keyboard(
        [TrackInfo(track_key="1", title="Song", artist="Artist")], ["t1"], lang="en"
    )
    assert len(sr_kb.inline_keyboard) == 2

    pkb = plus_plans_keyboard("ru", Settings(), mode="self")
    assert pkb.inline_keyboard[1][0].style == "primary"


async def test_loading_indicator_sends_top_action_and_bottom_status() -> None:
    bot = MagicMock()
    bot.send_chat_action = AsyncMock()
    status_msg = MagicMock(spec=Message)
    status_msg.edit_text = AsyncMock(return_value=status_msg)
    status_msg.delete = AsyncMock()

    reply_to = MagicMock(spec=Message)
    reply_to.bot = bot
    reply_to.message_thread_id = None
    reply_to.reply = AsyncMock(return_value=status_msg)

    async with loading_indicator(
        bot=bot,
        chat_id=123,
        title="Скачиваю с TikTok",
        subtitle="Загружаю медиафайл",
        chat_action=ChatAction.UPLOAD_VIDEO,
        reply_to_message=reply_to,
        animate=False,
    ) as loader:
        await loader.set_stage(3, "Отправляю в чат", chat_action=ChatAction.UPLOAD_PHOTO)

    assert bot.send_chat_action.await_count >= 2
    reply_to.reply.assert_awaited_once()
    assert status_msg.edit_text.await_count == 1
    edited_text = status_msg.edit_text.call_args.args[0]
    assert "▰▰▰" in edited_text
    status_msg.delete.assert_awaited_once()


async def test_loading_indicator_finish_with_text_keeps_message() -> None:
    bot = MagicMock()
    bot.send_chat_action = AsyncMock()
    status_msg = MagicMock(spec=Message)
    status_msg.edit_text = AsyncMock(return_value=status_msg)
    status_msg.delete = AsyncMock()

    reply_to = MagicMock(spec=Message)
    reply_to.bot = bot
    reply_to.message_thread_id = None
    reply_to.reply = AsyncMock(return_value=status_msg)

    async with loading_indicator(
        bot=bot,
        chat_id=123,
        title="Searching",
        subtitle="Catalog",
        chat_action=ChatAction.TYPING,
        reply_to_message=reply_to,
        animate=False,
    ) as loader:
        await loader.finish_with_text("<b>Results</b>")

    status_msg.edit_text.assert_awaited_once()
    status_msg.delete.assert_not_awaited()


async def test_safe_edit_or_answer_handles_not_modified_and_fallback() -> None:
    msg = MagicMock(spec=Message)
    msg.edit_text = AsyncMock(
        side_effect=TelegramBadRequest(
            method=EditMessageText(text="x"),
            message="Bad Request: message is not modified",
        )
    )
    msg.answer = AsyncMock()

    res = await safe_edit_or_answer(msg, "same", edit=True)
    assert res is msg
    msg.answer.assert_not_awaited()

    msg2 = MagicMock(spec=Message)
    msg2.edit_text = AsyncMock(
        side_effect=TelegramBadRequest(
            method=EditMessageText(text="x"),
            message="Bad Request: there is no text in the message to edit",
        )
    )
    fallback_sent = MagicMock(spec=Message)
    msg2.answer = AsyncMock(return_value=fallback_sent)

    res2 = await safe_edit_or_answer(msg2, "new text", edit=True)
    assert res2 is fallback_sent
    msg2.answer.assert_awaited_once()
