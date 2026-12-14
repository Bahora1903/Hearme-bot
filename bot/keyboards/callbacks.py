"""Typed CallbackData definitions for all inline buttons."""

from __future__ import annotations

from aiogram.filters.callback_data import CallbackData


class NavMenuCb(CallbackData, prefix="nav"):
    target: str  # home | movies | top | new | my | playlist | settings | plus | gift | noop


class MediaActionCb(CallbackData, prefix="med"):
    action: str  # aud | shz | sav | rnd
    token: str


class TrackActionCb(CallbackData, prefix="trk"):
    action: str  # dl | lyr | sav | pick | close
    token: str


class ChartPageCb(CallbackData, prefix="chp"):
    kind: str  # top | new
    page: int


class ChartPickCb(CallbackData, prefix="chk"):
    kind: str  # top | new
    index: int


class PlaylistPageCb(CallbackData, prefix="plp"):
    kind: str  # aud | vid
    page: int


class PlaylistItemCb(CallbackData, prefix="pli"):
    kind: str  # aud | vid
    item_id: int
    action: str  # play | del | lyr | rnd
    page: int = 1


class SettingsCb(CallbackData, prefix="set"):
    field: str  # lang | qual | auto_audio | notif
    value: str


class PlusPlanCb(CallbackData, prefix="pls"):
    mode: str  # self | gift
    plan: str  # 1m | 3m | 12m


class GiftActionCb(CallbackData, prefix="gft"):
    action: str  # link | cancel


class RoundActionCb(CallbackData, prefix="rnd"):
    action: str  # cancel


class MovieActionCb(CallbackData, prefix="mov"):
    action: str  # pick | trl | dltrl | again | exit
    token: str


class AdminMovieCb(CallbackData, prefix="amv"):
    action: str  # set_kp | set_tmdb | set_omdb | clr_kp | clr_tmdb | clr_omdb | close
