"""Router assembly in priority order."""

from __future__ import annotations

from aiogram import Dispatcher

from bot.routers import (
    charts,
    downloader,
    media_tools,
    movies,
    playlists,
    settings,
    shazam,
    start,
    subscription,
)


def register_routers(dp: Dispatcher) -> None:
    """Attach all routers to the root Dispatcher in priority order."""
    dp.include_routers(
        start.router,
        settings.router,
        subscription.router,
        charts.router,
        playlists.router,
        media_tools.router,
        movies.router,
        downloader.router,
        shazam.router,
    )
