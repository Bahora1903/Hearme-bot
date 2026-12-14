"""Tests for MovieService, movie card formatting, keyboards, and DB API key overrides."""

from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from bot.config import Settings
from bot.db import Database, DatabaseRepository
from bot.keyboards import (
    MovieActionCb,
    movie_card_keyboard,
    movie_inline_share_keyboard,
    movie_prompt_keyboard,
    movie_results_keyboard,
    movie_trailer_keyboard,
)
from bot.routers.movies import format_movie_card
from bot.services.base import MovieInfo
from bot.services.movies import MovieService


class _FakeJsonResponse:
    def __init__(self, payload: object, *, status: int = 200) -> None:
        self._payload = payload
        self.status = status

    async def json(self, content_type=None) -> object:
        return self._payload

    async def text(self, errors: str = "ignore") -> str:
        return str(self._payload)

    async def __aenter__(self) -> _FakeJsonResponse:
        return self

    async def __aexit__(self, *args: object) -> None:
        return None


async def test_movie_search_imdb_suggestion_and_json_ld_enrichment() -> None:
    suggestion_payload = {
        "d": [
            {
                "id": "nm0634240",
                "l": "Christopher Nolan",
                "s": "Writer, Producer",
            },
            {
                "id": "tt0816692",
                "l": "Interstellar",
                "q": "feature",
                "y": 2014,
                "s": "Matthew McConaughey, Anne Hathaway",
                "i": {"imageUrl": "https://m.media-amazon.com/images/interstellar.jpg"},
            },
        ]
    }
    ld_json = {
        "@type": "Movie",
        "name": "Interstellar",
        "genre": ["Adventure", "Drama", "Sci-Fi"],
        "director": [{"@type": "Person", "name": "Christopher Nolan"}],
        "actor": [
            {"@type": "Person", "name": "Matthew McConaughey"},
            {"@type": "Person", "name": "Anne Hathaway"},
            {"@type": "Person", "name": "Jessica Chastain"},
        ],
        "description": "When Earth becomes uninhabitable in the future, a farmer and ex-NASA pilot pilots a spacecraft.",
        "duration": "PT2H49M",
        "aggregateRating": {"ratingValue": 8.7},
    }
    imdb_html = (
        f'<html><head><script type="application/ld+json">{json.dumps(ld_json)}</script></head></html>'
    )

    def _fake_get(url: str, **kwargs: object):
        if "sg.media-imdb.com" in url:
            return _FakeJsonResponse(suggestion_payload)
        if "imdb.com/title/tt0816692" in url:
            return _FakeJsonResponse(imdb_html)
        return _FakeJsonResponse({}, status=404)

    session = SimpleNamespace(get=_fake_get)
    service = MovieService(Settings(), session)  # type: ignore[arg-type]

    movies = await service.search_movies("интерстеллар", lang="ru")
    assert len(movies) == 1
    assert movies[0].imdb_id == "tt0816692"
    assert movies[0].year == "2014"
    assert movies[0].kinopoisk_url and "kinopoisk.ru" in movies[0].kinopoisk_url
    assert movies[0].imdb_url == "https://www.imdb.com/title/tt0816692/"

    detailed = await service.get_movie_details(movies[0], lang="ru")
    assert detailed.rating_imdb == "8.7"
    assert detailed.director == "Christopher Nolan"
    assert detailed.genres == ["Adventure", "Drama", "Sci-Fi"]
    assert detailed.duration_min == 169
    assert "Jessica Chastain" in detailed.actors

    card_text = format_movie_card(detailed, "ru", max_total_len=980)
    assert len(card_text) <= 980
    assert "Interstellar" in card_text
    assert "2014" in card_text
    assert "IMDb 8.7" in card_text
    assert "Christopher Nolan" in card_text
    assert "Adventure, Drama, Sci-Fi" in card_text
    assert "Matthew McConaughey, Anne Hathaway" in card_text
    assert "Jessica Chastain" not in card_text


async def test_movie_cinemeta_enrichment_and_caption_cap() -> None:
    cinemeta_payload = {
        "meta": {
            "name": "Inception",
            "imdbRating": "8.8",
            "genres": ["Action", "Sci-Fi"],
            "director": ["Christopher Nolan"],
            "cast": ["Leonardo DiCaprio", "Joseph Gordon-Levitt", "Elliot Page"],
            "runtime": "148 min",
            "description": "A thief steals corporate secrets. " * 60,
            "trailers": [{"source": "Yo7h9X_6_aI"}],
        }
    }

    def _fake_get(url: str, **kwargs: object):
        if "v3-cinemeta.strem.io/meta/movie/tt1375666.json" in url:
            return _FakeJsonResponse(cinemeta_payload)
        return _FakeJsonResponse({}, status=404)

    session = SimpleNamespace(get=_fake_get)
    service = MovieService(Settings(), session)  # type: ignore[arg-type]
    base = MovieInfo(movie_key="imdb:tt1375666", title="Inception", year="2010", imdb_id="tt1375666")
    detailed = await service.get_movie_details(base, lang="ru")

    assert detailed.rating_imdb == "8.8"
    assert detailed.director == "Christopher Nolan"
    assert detailed.duration_min == 148
    assert detailed.trailer_url == "https://www.youtube.com/watch?v=Yo7h9X_6_aI"

    capped = format_movie_card(detailed, "ru", show_admin_hint=True, max_total_len=980)
    assert len(capped) <= 980


async def test_movie_find_trailer_uses_ytdlp_search() -> None:
    session = SimpleNamespace(get=lambda *a, **kw: _FakeJsonResponse({}, status=404))
    service = MovieService(Settings(), session)  # type: ignore[arg-type]
    movie = MovieInfo(movie_key="imdb:tt0816692", title="Interstellar", year="2014")

    fake_ydl_result = {
        "entries": [
            {
                "id": "2LqzF5WauAw",
                "title": "Interstellar (2014) | Official Trailer",
                "webpage_url": "https://www.youtube.com/watch?v=2LqzF5WauAw",
            }
        ]
    }
    with patch.object(MovieService, "_ytdlp_search_trailer_sync", return_value=fake_ydl_result):
        yt_url, tr_title = await service.find_trailer(movie, lang="ru")

    assert yt_url == "https://www.youtube.com/watch?v=2LqzF5WauAw"
    assert tr_title == "Interstellar (2014) | Official Trailer"
    assert movie.trailer_url == yt_url


async def test_app_config_overrides_movie_api_keys() -> None:
    db = Database(":memory:")
    await db.connect()
    try:
        repo = DatabaseRepository(db)
        cfg = Settings(kinopoisk_api_key="env_kp", tmdb_api_key="env_tmdb")
        session = SimpleNamespace(get=lambda *a, **kw: _FakeJsonResponse({}, status=404))
        service = MovieService(cfg, session, repo=repo)  # type: ignore[arg-type]

        keys0 = await service.get_api_keys()
        assert keys0["kinopoisk"] == "env_kp"
        assert keys0["tmdb"] == "env_tmdb"

        await repo.set_app_config("kinopoisk_api_key", "db_kp_secret")
        keys1 = await service.get_api_keys()
        assert keys1["kinopoisk"] == "db_kp_secret"

        await repo.set_app_config("kinopoisk_api_key", None)
        keys2 = await service.get_api_keys()
        assert keys2["kinopoisk"] == "env_kp"
    finally:
        await db.close()


def test_movie_keyboards_layout_and_links() -> None:
    prompt_kb = movie_prompt_keyboard("ru")
    assert prompt_kb.inline_keyboard[0][0].switch_inline_query_current_chat == ""
    assert MovieActionCb.unpack(prompt_kb.inline_keyboard[1][0].callback_data).action == "exit"

    movie = MovieInfo(
        movie_key="imdb:tt0816692",
        title="Interstellar",
        year="2014",
        kinopoisk_url="https://www.kinopoisk.ru/film/258687/",
        imdb_url="https://www.imdb.com/title/tt0816692/",
    )
    res_kb = movie_results_keyboard([movie], ["tok1"], "интерстеллар", "ru")
    assert "Interstellar (2014)" in res_kb.inline_keyboard[0][0].text
    assert MovieActionCb.unpack(res_kb.inline_keyboard[0][0].callback_data).action == "pick"

    card_kb = movie_card_keyboard("ru", movie, "tok1")
    assert card_kb.inline_keyboard[0][0].style == "primary"
    assert MovieActionCb.unpack(card_kb.inline_keyboard[0][0].callback_data).action == "trl"
    assert card_kb.inline_keyboard[1][0].url == "https://www.kinopoisk.ru/film/258687/"
    assert card_kb.inline_keyboard[1][1].url == "https://www.imdb.com/title/tt0816692/"

    trl_kb = movie_trailer_keyboard("ru", "https://www.youtube.com/watch?v=2LqzF5WauAw", "tok1")
    assert MovieActionCb.unpack(trl_kb.inline_keyboard[0][0].callback_data).action == "dltrl"
    assert trl_kb.inline_keyboard[1][0].url == "https://www.youtube.com/watch?v=2LqzF5WauAw"

    cyrillic_movie = MovieInfo(
        movie_key="imdb:tt0816692",
        title="Интерстеллар",
        year="2014",
        imdb_id="tt0816692",
        kinopoisk_url="https://www.kinopoisk.ru/index.php?kp_query=Интерстеллар",
        imdb_url="https://www.imdb.com/title/tt0816692/",
    )
    inl_kb = movie_inline_share_keyboard("ru", cyrillic_movie, "TinglaBot", token="tok9")
    start_url = inl_kb.inline_keyboard[1][0].url or ""
    assert start_url == "https://t.me/TinglaBot?start=mov_imdb_tt0816692"

    no_id_movie = MovieInfo(movie_key="itunes:1", title="Очень длинное русское название фильма")
    inl_kb2 = movie_inline_share_keyboard("ru", no_id_movie, "TinglaBot", token="AbCd1234")
    assert inl_kb2.inline_keyboard[0][0].url == "https://t.me/TinglaBot?start=mov_tok_AbCd1234"
