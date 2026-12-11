"""Inline keyboard builders."""

from __future__ import annotations

from urllib.parse import quote_plus

from aiogram.types import CopyTextButton, InlineKeyboardButton, InlineKeyboardMarkup

from bot.config import Settings
from bot.db.models import AudioPlaylistItem, UserSettings, VideoPlaylistItem
from bot.keyboards.callbacks import (
    ChartPageCb,
    ChartPickCb,
    GiftActionCb,
    MediaActionCb,
    NavMenuCb,
    PlaylistItemCb,
    PlaylistPageCb,
    PlusPlanCb,
    RoundActionCb,
    SettingsCb,
    TrackActionCb,
)
from bot.locales import SUPPORTED_LANGUAGES, t
from bot.services.base import ChartTrack, TrackInfo
from bot.services.payments import get_plus_plans
from bot.utils.text import truncate_text

_RANK_MEDALS: dict[int, str] = {1: "🥇", 2: "🥈", 3: "🥉"}


def _rank_prefix(rank: int) -> str:
    return _RANK_MEDALS.get(rank, f"{rank}.")


def _home_button(lang: str) -> InlineKeyboardButton:
    return InlineKeyboardButton(
        text=t(lang, "btn_menu"),
        callback_data=NavMenuCb(target="home").pack(),
    )


def _pagination_row(
    lang: str,
    page: int,
    total_pages: int,
    callback_factory: type[ChartPageCb] | type[PlaylistPageCb],
    kind: str,
) -> list[InlineKeyboardButton]:
    if total_pages <= 1:
        return []
    row: list[InlineKeyboardButton] = []
    if page > 1:
        row.append(
            InlineKeyboardButton(
                text=t(lang, "btn_prev"),
                callback_data=callback_factory(kind=kind, page=page - 1).pack(),
            )
        )
    row.append(
        InlineKeyboardButton(
            text=f"· {page}/{total_pages} ·",
            callback_data=NavMenuCb(target="noop").pack(),
        )
    )
    if page < total_pages:
        row.append(
            InlineKeyboardButton(
                text=t(lang, "btn_next"),
                callback_data=callback_factory(kind=kind, page=page + 1).pack(),
            )
        )
    return row


def menu_back_keyboard(lang: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[_home_button(lang)]])


def start_keyboard(lang: str, bot_username: str) -> InlineKeyboardMarkup:
    clean_bot = bot_username.lstrip("@")
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=t(lang, "btn_top"),
                    callback_data=NavMenuCb(target="top").pack(),
                ),
                InlineKeyboardButton(
                    text=t(lang, "btn_new"),
                    callback_data=NavMenuCb(target="new").pack(),
                ),
            ],
            [
                InlineKeyboardButton(
                    text=t(lang, "btn_my_music"),
                    callback_data=NavMenuCb(target="my").pack(),
                ),
                InlineKeyboardButton(
                    text=t(lang, "btn_my_videos"),
                    callback_data=NavMenuCb(target="playlist").pack(),
                ),
            ],
            [
                InlineKeyboardButton(
                    text=t(lang, "btn_plus"),
                    callback_data=NavMenuCb(target="plus").pack(),
                    style="primary",
                ),
                InlineKeyboardButton(
                    text=t(lang, "btn_gift"),
                    callback_data=NavMenuCb(target="gift").pack(),
                ),
            ],
            [
                InlineKeyboardButton(
                    text=t(lang, "btn_settings"),
                    callback_data=NavMenuCb(target="settings").pack(),
                ),
                InlineKeyboardButton(
                    text=t(lang, "btn_add_group"),
                    url=f"https://t.me/{clean_bot}?startgroup=true",
                ),
            ],
        ]
    )


def downloaded_media_keyboard(
    lang: str, token: str, *, is_video: bool
) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    if is_video:
        rows.append(
            [
                InlineKeyboardButton(
                    text=t(lang, "btn_extract_audio"),
                    callback_data=MediaActionCb(action="aud", token=token).pack(),
                ),
                InlineKeyboardButton(
                    text=t(lang, "btn_shazam_video"),
                    callback_data=MediaActionCb(action="shz", token=token).pack(),
                ),
            ]
        )
        rows.append(
            [
                InlineKeyboardButton(
                    text=t(lang, "btn_save_video"),
                    callback_data=MediaActionCb(action="sav", token=token).pack(),
                ),
                InlineKeyboardButton(
                    text=t(lang, "btn_make_round"),
                    callback_data=MediaActionCb(action="rnd", token=token).pack(),
                ),
            ]
        )
    else:
        rows.append(
            [
                InlineKeyboardButton(
                    text=t(lang, "btn_save_media"),
                    callback_data=MediaActionCb(action="sav", token=token).pack(),
                )
            ]
        )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def track_result_keyboard(
    lang: str, token: str, *, show_download: bool = True
) -> InlineKeyboardMarkup:
    row1 = [
        InlineKeyboardButton(
            text=t(lang, "btn_lyrics"),
            callback_data=TrackActionCb(action="lyr", token=token).pack(),
        ),
        InlineKeyboardButton(
            text=t(lang, "btn_save_audio"),
            callback_data=TrackActionCb(action="sav", token=token).pack(),
        ),
    ]
    rows = [row1]
    if show_download:
        rows.append(
            [
                InlineKeyboardButton(
                    text=t(lang, "btn_download_track"),
                    callback_data=TrackActionCb(action="dl", token=token).pack(),
                    style="primary",
                )
            ]
        )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def search_results_keyboard(
    tracks: list[TrackInfo], tokens: list[str], lang: str = "ru"
) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    for idx, (track, token) in enumerate(zip(tracks, tokens), start=1):
        label = truncate_text(f"🎵 {idx}. {track.artist} — {track.title}", 54)
        rows.append(
            [
                InlineKeyboardButton(
                    text=label,
                    callback_data=TrackActionCb(action="pick", token=token).pack(),
                )
            ]
        )
    rows.append(
        [
            InlineKeyboardButton(
                text=t(lang, "btn_close"),
                callback_data=TrackActionCb(action="close", token="0").pack(),
            )
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def charts_keyboard(
    lang: str,
    kind: str,
    tracks: list[ChartTrack],
    page: int,
    per_page: int = 8,
) -> InlineKeyboardMarkup:
    total_pages = max(1, (len(tracks) + per_page - 1) // per_page)
    page = max(1, min(page, total_pages))
    start = (page - 1) * per_page
    end = start + per_page

    rows: list[list[InlineKeyboardButton]] = []
    for idx in range(start, min(end, len(tracks))):
        tr = tracks[idx]
        label = truncate_text(f"{_rank_prefix(tr.rank)} {tr.artist} — {tr.title}", 54)
        rows.append(
            [
                InlineKeyboardButton(
                    text=label,
                    callback_data=ChartPickCb(kind=kind, index=idx).pack(),
                )
            ]
        )

    nav_row = _pagination_row(lang, page, total_pages, ChartPageCb, kind)
    if nav_row:
        rows.append(nav_row)
    rows.append([_home_button(lang)])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def audio_playlist_keyboard(
    lang: str,
    items: list[AudioPlaylistItem],
    page: int,
    total_pages: int,
    per_page: int = 8,
) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    start_num = (page - 1) * per_page + 1
    for idx, item in enumerate(items, start=start_num):
        label = truncate_text(f"{idx}. {item.artist} — {item.title}", 36)
        rows.append(
            [
                InlineKeyboardButton(
                    text=label,
                    callback_data=PlaylistItemCb(
                        kind="aud", item_id=item.id, action="play", page=page
                    ).pack(),
                ),
                InlineKeyboardButton(
                    text="📝",
                    callback_data=PlaylistItemCb(
                        kind="aud", item_id=item.id, action="lyr", page=page
                    ).pack(),
                ),
                InlineKeyboardButton(
                    text="🗑",
                    callback_data=PlaylistItemCb(
                        kind="aud", item_id=item.id, action="del", page=page
                    ).pack(),
                ),
            ]
        )

    nav_row = _pagination_row(lang, page, total_pages, PlaylistPageCb, "aud")
    if nav_row:
        rows.append(nav_row)
    rows.append([_home_button(lang)])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def video_playlist_keyboard(
    lang: str,
    items: list[VideoPlaylistItem],
    page: int,
    total_pages: int,
    per_page: int = 8,
) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    start_num = (page - 1) * per_page + 1
    for idx, item in enumerate(items, start=start_num):
        label = truncate_text(f"{idx}. [{item.platform}] {item.title}", 36)
        rows.append(
            [
                InlineKeyboardButton(
                    text=label,
                    callback_data=PlaylistItemCb(
                        kind="vid", item_id=item.id, action="play", page=page
                    ).pack(),
                ),
                InlineKeyboardButton(
                    text="⭕️",
                    callback_data=PlaylistItemCb(
                        kind="vid", item_id=item.id, action="rnd", page=page
                    ).pack(),
                ),
                InlineKeyboardButton(
                    text="🗑",
                    callback_data=PlaylistItemCb(
                        kind="vid", item_id=item.id, action="del", page=page
                    ).pack(),
                ),
            ]
        )

    nav_row = _pagination_row(lang, page, total_pages, PlaylistPageCb, "vid")
    if nav_row:
        rows.append(nav_row)
    rows.append([_home_button(lang)])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def empty_playlist_keyboard(lang: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=t(lang, "btn_top"),
                    callback_data=NavMenuCb(target="top").pack(),
                ),
                _home_button(lang),
            ]
        ]
    )


def settings_keyboard(user_settings: UserSettings) -> InlineKeyboardMarkup:
    lang = user_settings.language
    lang_buttons = [
        InlineKeyboardButton(
            text=("✅ " if code == lang else "") + label,
            callback_data=SettingsCb(field="lang", value=code).pack(),
            style="primary" if code == lang else None,
        )
        for code, label in SUPPORTED_LANGUAGES.items()
    ]

    quality_options = [
        ("best", t(lang, "quality_pill_best")),
        ("1080", "1080p"),
        ("720", "720p"),
        ("480", "480p"),
    ]
    quality_buttons = [
        InlineKeyboardButton(
            text=("✅ " if q_code == user_settings.video_quality else "") + q_label,
            callback_data=SettingsCb(field="qual", value=q_code).pack(),
            style="primary" if q_code == user_settings.video_quality else None,
        )
        for q_code, q_label in quality_options
    ]

    auto_state = t(lang, "on" if user_settings.auto_audio else "off")
    notif_state = t(lang, "on" if user_settings.notifications_enabled else "off")

    return InlineKeyboardMarkup(
        inline_keyboard=[
            lang_buttons,
            quality_buttons,
            [
                InlineKeyboardButton(
                    text=t(lang, "btn_auto_audio", state=auto_state),
                    callback_data=SettingsCb(
                        field="auto_audio",
                        value="0" if user_settings.auto_audio else "1",
                    ).pack(),
                )
            ],
            [
                InlineKeyboardButton(
                    text=t(lang, "btn_notifications", state=notif_state),
                    callback_data=SettingsCb(
                        field="notif",
                        value="0" if user_settings.notifications_enabled else "1",
                    ).pack(),
                )
            ],
            [_home_button(lang)],
        ]
    )


def plus_plans_keyboard(
    lang: str, app_settings: Settings, *, mode: str = "self"
) -> InlineKeyboardMarkup:
    plans = get_plus_plans(app_settings)
    rows = [
        [
            InlineKeyboardButton(
                text=t(lang, f"plus_plan_{code}", stars=plan.stars),
                callback_data=PlusPlanCb(mode=mode, plan=code).pack(),
                style="primary" if code == "3m" else None,
            )
        ]
        for code, plan in plans.items()
    ]
    if mode == "self":
        rows.append(
            [
                InlineKeyboardButton(
                    text=t(lang, "btn_gift"),
                    callback_data=NavMenuCb(target="gift").pack(),
                ),
                _home_button(lang),
            ]
        )
    else:
        rows.append([_home_button(lang)])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def gift_recipient_keyboard(lang: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=t(lang, "btn_gift_link"),
                    callback_data=GiftActionCb(action="link").pack(),
                    style="primary",
                )
            ],
            [
                InlineKeyboardButton(
                    text=t(lang, "btn_cancel"),
                    callback_data=GiftActionCb(action="cancel").pack(),
                    style="danger",
                )
            ],
        ]
    )


def gift_link_keyboard(lang: str, link: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=t(lang, "btn_copy_link"),
                    copy_text=CopyTextButton(text=link),
                    style="primary",
                ),
                InlineKeyboardButton(
                    text=t(lang, "btn_share_link"),
                    url=f"https://t.me/share/url?url={quote_plus(link)}",
                ),
            ],
            [_home_button(lang)],
        ]
    )


def round_cancel_keyboard(lang: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=t(lang, "btn_cancel"),
                    callback_data=RoundActionCb(action="cancel").pack(),
                    style="danger",
                )
            ]
        ]
    )
