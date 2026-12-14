"""Movie & series search, enrichment (Kinopoisk/TMDB/IMDb/OMDb), and YouTube trailer lookup."""

from __future__ import annotations

import asyncio
import html
import json
import logging
import re
from typing import Any
from urllib.parse import quote

import aiohttp
import yt_dlp

from bot.config import Settings
from bot.db.repositories import DatabaseRepository
from bot.services.base import MovieInfo

logger = logging.getLogger(__name__)

_LD_JSON_RE = re.compile(
    r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
    re.IGNORECASE | re.DOTALL,
)
_ISO_DURATION_RE = re.compile(r"PT(?:(\d+)H)?(?:(\d+)M)?", re.IGNORECASE)
_CYRILLIC_RE = re.compile(r"[а-яА-ЯёЁ]")

_BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9,ru;q=0.8",
}


def build_imdb_url(imdb_id: str | None, title: str) -> str:
    if imdb_id:
        return f"https://www.imdb.com/title/{imdb_id}/"
    return f"https://www.imdb.com/find/?q={quote(title)}"


def build_kinopoisk_url(kp_id: str | None, title: str) -> str:
    if kp_id:
        return f"https://www.kinopoisk.ru/film/{kp_id}/"
    return f"https://www.kinopoisk.ru/index.php?kp_query={quote(title)}"


def _parse_iso_duration(raw: str | None) -> int | None:
    if not raw:
        return None
    m = _ISO_DURATION_RE.search(raw)
    if not m:
        return None
    hours = int(m.group(1) or 0)
    mins = int(m.group(2) or 0)
    total = hours * 60 + mins
    return total if total > 0 else None


def _extract_names(value: Any, limit: int = 5) -> list[str]:
    if isinstance(value, dict):
        name = value.get("name")
        return [str(name).strip()] if name else []
    if isinstance(value, list):
        names: list[str] = []
        for item in value:
            if isinstance(item, dict) and item.get("name"):
                names.append(str(item["name"]).strip())
            elif isinstance(item, str) and item.strip():
                names.append(item.strip())
            if len(names) >= limit:
                break
        return names
    return []


class MovieService:
    """Searches movies/series and enriches ratings, cast, director, genres, links, and trailers."""

    def __init__(
        self,
        settings: Settings,
        session: aiohttp.ClientSession,
        repo: DatabaseRepository | None = None,
    ) -> None:
        self._settings = settings
        self._session = session
        self._repo = repo

    async def get_api_keys(self) -> dict[str, str]:
        """Resolve API keys preferring SQLite app_config overrides over .env settings."""
        keys = {
            "kinopoisk": self._settings.kinopoisk_api_key.strip(),
            "tmdb": self._settings.tmdb_api_key.strip(),
            "omdb": self._settings.omdb_api_key.strip(),
        }
        if self._repo is not None:
            for name, db_key in (
                ("kinopoisk", "kinopoisk_api_key"),
                ("tmdb", "tmdb_api_key"),
                ("omdb", "omdb_api_key"),
            ):
                override = await self._repo.get_app_config(db_key)
                if override:
                    keys[name] = override.strip()
        return keys

    async def has_rich_keys(self) -> bool:
        keys = await self.get_api_keys()
        return bool(keys["kinopoisk"] or keys["tmdb"])

    @staticmethod
    def _ensure_links(movie: MovieInfo) -> MovieInfo:
        query_title = movie.title or movie.original_title or ""
        if not movie.imdb_url:
            movie.imdb_url = build_imdb_url(movie.imdb_id, query_title)
        if not movie.kinopoisk_url:
            movie.kinopoisk_url = build_kinopoisk_url(movie.kp_id, query_title)
        return movie

    async def search_movies(
        self, query: str, *, lang: str = "ru", limit: int = 8
    ) -> list[MovieInfo]:
        """Search films & series via Kinopoisk, TMDB, IMDb Suggestion, or iTunes."""
        clean_query = query.strip()
        if not clean_query:
            return []

        keys = await self.get_api_keys()
        results: list[MovieInfo] = []

        if keys["kinopoisk"]:
            results = await self._search_kinopoisk(clean_query, keys["kinopoisk"], limit)

        if not results and keys["tmdb"]:
            results = await self._search_tmdb(clean_query, keys["tmdb"], lang, limit)

        if not results:
            results = await self._search_imdb_suggestion(clean_query, limit)

        if not results:
            results = await self._search_itunes_movies(clean_query, limit)

        return [self._ensure_links(m) for m in results[:limit]]

    async def get_movie_details(
        self, movie: MovieInfo, *, lang: str = "ru"
    ) -> MovieInfo:
        """Fetch full details (ratings, genres, director, cast, plot, duration, links)."""
        keys = await self.get_api_keys()

        if movie.kp_id and keys["kinopoisk"]:
            await self._enrich_kinopoisk(movie, keys["kinopoisk"])

        if keys["tmdb"]:
            await self._enrich_tmdb(movie, keys["tmdb"], lang)

        if movie.imdb_id and keys["omdb"]:
            await self._enrich_omdb(movie, keys["omdb"])

        if movie.imdb_id and (
            not movie.rating_imdb
            or not movie.director
            or not movie.genres
            or not movie.description
            or not movie.duration_min
            or len(movie.actors) < 3
        ):
            await self._enrich_from_cinemeta(movie)

        if movie.imdb_id and (
            not movie.rating_imdb
            or not movie.director
            or not movie.genres
            or not movie.description
        ):
            await self._enrich_from_imdb_page(movie)

        return self._ensure_links(movie)

    async def find_trailer(
        self, movie: MovieInfo, *, lang: str = "ru", force_search: bool = False
    ) -> tuple[str | None, str | None]:
        """Return (youtube_url, trailer_title) for a movie."""
        if (
            not force_search
            and movie.trailer_url
            and ("youtube.com/" in movie.trailer_url or "youtu.be/" in movie.trailer_url)
        ):
            return movie.trailer_url, movie.title

        title = movie.original_title or movie.title
        year_part = f" {movie.year}" if movie.year else ""
        if lang == "ru" and _CYRILLIC_RE.search(movie.title):
            search_q = f"{movie.title}{year_part} официальный трейлер"
        else:
            search_q = f"{title}{year_part} official trailer"

        try:
            info = await asyncio.wait_for(
                asyncio.to_thread(self._ytdlp_search_trailer_sync, search_q),
                timeout=20,
            )
        except Exception as exc:
            logger.info("YouTube trailer search failed for '%s': %s", search_q, exc)
            return None, None

        if not info:
            return None, None

        entries = info.get("entries") if isinstance(info, dict) else None
        entry = entries[0] if entries else info
        if not isinstance(entry, dict):
            return None, None

        yt_url = entry.get("webpage_url") or entry.get("url")
        if not yt_url and entry.get("id"):
            yt_url = f"https://www.youtube.com/watch?v={entry['id']}"
        if not yt_url:
            return None, None

        movie.trailer_url = str(yt_url)
        return str(yt_url), str(entry.get("title") or movie.title)

    @staticmethod
    def _ytdlp_search_trailer_sync(query: str) -> dict[str, Any]:
        opts: dict[str, Any] = {
            "quiet": True,
            "no_warnings": True,
            "skip_download": True,
            "extract_flat": True,
            "noplaylist": True,
            "socket_timeout": 12,
        }
        with yt_dlp.YoutubeDL(opts) as ydl:
            return ydl.extract_info(f"ytsearch1:{query}", download=False) or {}

    async def _search_kinopoisk(
        self, query: str, api_key: str, limit: int
    ) -> list[MovieInfo]:
        url = (
            "https://kinopoiskapiunofficial.tech/api/v2.1/films/search-by-keyword"
            f"?keyword={quote(query)}&page=1"
        )
        headers = {"X-API-KEY": api_key, "Accept": "application/json"}
        try:
            async with self._session.get(
                url, headers=headers, timeout=aiohttp.ClientTimeout(total=10)
            ) as resp:
                if resp.status != 200:
                    return []
                data = await resp.json(content_type=None)
        except Exception as exc:
            logger.warning("Kinopoisk search error: %s", exc)
            return []

        items: list[MovieInfo] = []
        for film in (data.get("films") or [])[:limit]:
            kp_id = str(film.get("filmId") or "")
            title = film.get("nameRu") or film.get("nameEn")
            if not kp_id or not title:
                continue
            rating = film.get("rating")
            rating_kp = str(rating) if rating and str(rating) != "null" else None
            genres = [g["genre"] for g in (film.get("genres") or []) if g.get("genre")]
            countries = [
                c["country"] for c in (film.get("countries") or []) if c.get("country")
            ]
            items.append(
                MovieInfo(
                    movie_key=f"kp:{kp_id}",
                    title=str(title),
                    original_title=film.get("nameEn") or None,
                    year=str(film.get("year") or "") or None,
                    kind=str(film.get("type") or "").lower() or None,
                    genres=genres,
                    rating_kp=rating_kp,
                    countries=countries,
                    description=film.get("description") or None,
                    poster_url=film.get("posterUrl") or film.get("posterUrlPreview"),
                    kp_id=kp_id,
                    kinopoisk_url=f"https://www.kinopoisk.ru/film/{kp_id}/",
                    source="kinopoisk",
                )
            )
        return items

    async def _enrich_kinopoisk(self, movie: MovieInfo, api_key: str) -> None:
        if not movie.kp_id:
            return
        headers = {"X-API-KEY": api_key, "Accept": "application/json"}
        timeout = aiohttp.ClientTimeout(total=10)
        try:
            async with self._session.get(
                f"https://kinopoiskapiunofficial.tech/api/v2.2/films/{movie.kp_id}",
                headers=headers,
                timeout=timeout,
            ) as resp:
                if resp.status == 200:
                    data = await resp.json(content_type=None)
                    movie.title = data.get("nameRu") or data.get("nameOriginal") or movie.title
                    movie.original_title = data.get("nameOriginal") or data.get("nameEn") or movie.original_title
                    if data.get("year"):
                        movie.year = str(data["year"])
                    if data.get("ratingKinopoisk"):
                        movie.rating_kp = str(data["ratingKinopoisk"])
                    if data.get("ratingImdb"):
                        movie.rating_imdb = str(data["ratingImdb"])
                    if data.get("imdbId"):
                        movie.imdb_id = str(data["imdbId"])
                        movie.imdb_url = build_imdb_url(movie.imdb_id, movie.title)
                    if data.get("filmLength"):
                        movie.duration_min = int(data["filmLength"])
                    if data.get("description"):
                        movie.description = str(data["description"]).strip()
                    if data.get("genres"):
                        movie.genres = [g["genre"] for g in data["genres"] if g.get("genre")]
                    if data.get("countries"):
                        movie.countries = [
                            c["country"] for c in data["countries"] if c.get("country")
                        ]
                    movie.poster_url = data.get("posterUrl") or movie.poster_url
                    movie.kinopoisk_url = data.get("webUrl") or movie.kinopoisk_url

            async with self._session.get(
                f"https://kinopoiskapiunofficial.tech/api/v1/staff?filmId={movie.kp_id}",
                headers=headers,
                timeout=timeout,
            ) as staff_resp:
                if staff_resp.status == 200:
                    staff = await staff_resp.json(content_type=None)
                    if isinstance(staff, list):
                        directors = [
                            s.get("nameRu") or s.get("nameEn")
                            for s in staff
                            if s.get("professionKey") == "DIRECTOR"
                            and (s.get("nameRu") or s.get("nameEn"))
                        ]
                        actors = [
                            s.get("nameRu") or s.get("nameEn")
                            for s in staff
                            if s.get("professionKey") == "ACTOR"
                            and (s.get("nameRu") or s.get("nameEn"))
                        ]
                        if directors:
                            movie.director = ", ".join(str(d) for d in directors[:2])
                        if actors:
                            movie.actors = [str(a) for a in actors[:5]]

            async with self._session.get(
                f"https://kinopoiskapiunofficial.tech/api/v2.2/films/{movie.kp_id}/videos",
                headers=headers,
                timeout=timeout,
            ) as vid_resp:
                if vid_resp.status == 200:
                    vdata = await vid_resp.json(content_type=None)
                    for v in vdata.get("items") or []:
                        vurl = str(v.get("url") or "")
                        if "youtube.com" in vurl or "youtu.be" in vurl:
                            movie.trailer_url = vurl
                            break
        except Exception as exc:
            logger.debug("Kinopoisk enrichment error for %s: %s", movie.kp_id, exc)

    async def _search_tmdb(
        self, query: str, api_key: str, lang: str, limit: int
    ) -> list[MovieInfo]:
        tmdb_lang = {"ru": "ru-RU", "uz": "ru-RU", "en": "en-US"}.get(lang, "ru-RU")
        headers, params = self._tmdb_auth(api_key, {"query": query, "language": tmdb_lang})
        try:
            async with self._session.get(
                "https://api.themoviedb.org/3/search/multi",
                headers=headers,
                params=params,
                timeout=aiohttp.ClientTimeout(total=10),
            ) as resp:
                if resp.status != 200:
                    return []
                data = await resp.json(content_type=None)
        except Exception as exc:
            logger.warning("TMDB search error: %s", exc)
            return []

        items: list[MovieInfo] = []
        for row in data.get("results") or []:
            media_type = row.get("media_type")
            if media_type not in ("movie", "tv"):
                continue
            tid = str(row.get("id") or "")
            title = row.get("title") or row.get("name")
            if not tid or not title:
                continue
            raw_date = row.get("release_date") or row.get("first_air_date") or ""
            year = raw_date[:4] if len(raw_date) >= 4 else None
            poster_path = row.get("poster_path")
            vote = row.get("vote_average")
            items.append(
                MovieInfo(
                    movie_key=f"tmdb:{media_type}:{tid}",
                    title=str(title),
                    original_title=row.get("original_title") or row.get("original_name"),
                    year=year,
                    kind="TV series" if media_type == "tv" else "feature",
                    rating_tmdb=f"{float(vote):.1f}" if vote else None,
                    description=row.get("overview") or None,
                    poster_url=f"https://image.tmdb.org/t/p/w780{poster_path}"
                    if poster_path
                    else None,
                    tmdb_id=f"{media_type}:{tid}",
                    source="tmdb",
                )
            )
            if len(items) >= limit:
                break
        return items

    async def _enrich_tmdb(self, movie: MovieInfo, api_key: str, lang: str) -> None:
        tmdb_lang = {"ru": "ru-RU", "uz": "ru-RU", "en": "en-US"}.get(lang, "ru-RU")
        try:
            media_type: str | None = None
            tid: str | None = None
            if movie.tmdb_id and ":" in movie.tmdb_id:
                media_type, tid = movie.tmdb_id.split(":", 1)
            elif movie.imdb_id:
                headers, params = self._tmdb_auth(
                    api_key, {"external_source": "imdb_id", "language": tmdb_lang}
                )
                async with self._session.get(
                    f"https://api.themoviedb.org/3/find/{movie.imdb_id}",
                    headers=headers,
                    params=params,
                    timeout=aiohttp.ClientTimeout(total=10),
                ) as f_resp:
                    if f_resp.status == 200:
                        fdata = await f_resp.json(content_type=None)
                        if fdata.get("movie_results"):
                            media_type = "movie"
                            tid = str(fdata["movie_results"][0]["id"])
                        elif fdata.get("tv_results"):
                            media_type = "tv"
                            tid = str(fdata["tv_results"][0]["id"])

            if not media_type or not tid:
                return

            headers, params = self._tmdb_auth(
                api_key,
                {
                    "language": tmdb_lang,
                    "append_to_response": "credits,videos,external_ids",
                },
            )
            async with self._session.get(
                f"https://api.themoviedb.org/3/{media_type}/{tid}",
                headers=headers,
                params=params,
                timeout=aiohttp.ClientTimeout(total=10),
            ) as resp:
                if resp.status != 200:
                    return
                data = await resp.json(content_type=None)

            if data.get("title") or data.get("name"):
                movie.title = str(data.get("title") or data.get("name"))
            if data.get("overview") and not movie.description:
                movie.description = str(data["overview"]).strip()
            if data.get("vote_average") and not movie.rating_tmdb:
                movie.rating_tmdb = f"{float(data['vote_average']):.1f}"
            if data.get("genres") and not movie.genres:
                movie.genres = [str(g["name"]) for g in data["genres"] if g.get("name")]
            if data.get("runtime") and not movie.duration_min:
                movie.duration_min = int(data["runtime"])
            if data.get("poster_path") and not movie.poster_url:
                movie.poster_url = f"https://image.tmdb.org/t/p/w780{data['poster_path']}"

            ext_ids = data.get("external_ids") or {}
            imdb_id = data.get("imdb_id") or ext_ids.get("imdb_id")
            if imdb_id and not movie.imdb_id:
                movie.imdb_id = str(imdb_id)
                movie.imdb_url = build_imdb_url(movie.imdb_id, movie.title)

            credits_data = data.get("credits") or {}
            if not movie.director:
                directors = [
                    c["name"]
                    for c in (credits_data.get("crew") or [])
                    if c.get("job") == "Director" and c.get("name")
                ]
                if directors:
                    movie.director = ", ".join(str(d) for d in directors[:2])
            if not movie.actors:
                actors = [
                    str(c["name"])
                    for c in (credits_data.get("cast") or [])[:5]
                    if c.get("name")
                ]
                if actors:
                    movie.actors = actors

            if not movie.trailer_url:
                for v in (data.get("videos") or {}).get("results") or []:
                    if v.get("site") == "YouTube" and v.get("key"):
                        if v.get("type") in ("Trailer", "Teaser"):
                            movie.trailer_url = f"https://www.youtube.com/watch?v={v['key']}"
                            break
        except Exception as exc:
            logger.debug("TMDB enrichment error: %s", exc)

    @staticmethod
    def _tmdb_auth(
        api_key: str, extra_params: dict[str, str]
    ) -> tuple[dict[str, str], dict[str, str]]:
        headers = {"Accept": "application/json"}
        params = dict(extra_params)
        if api_key.startswith("eyJ") or len(api_key) > 64:
            headers["Authorization"] = f"Bearer {api_key}"
        else:
            params["api_key"] = api_key
        return headers, params

    async def _enrich_omdb(self, movie: MovieInfo, api_key: str) -> None:
        if not movie.imdb_id:
            return
        url = f"https://www.omdbapi.com/?i={quote(movie.imdb_id)}&apikey={quote(api_key)}&plot=short"
        try:
            async with self._session.get(
                url, timeout=aiohttp.ClientTimeout(total=8)
            ) as resp:
                if resp.status != 200:
                    return
                data = await resp.json(content_type=None)
            if data.get("Response") != "True":
                return
            if data.get("imdbRating") and data["imdbRating"] != "N/A" and not movie.rating_imdb:
                movie.rating_imdb = str(data["imdbRating"])
            if data.get("Director") and data["Director"] != "N/A" and not movie.director:
                movie.director = str(data["Director"])
            if data.get("Actors") and data["Actors"] != "N/A" and not movie.actors:
                movie.actors = [a.strip() for a in str(data["Actors"]).split(",") if a.strip()][:5]
            if data.get("Genre") and data["Genre"] != "N/A" and not movie.genres:
                movie.genres = [
                    g.strip() for g in str(data["Genre"]).split(",") if g.strip()
                ]
            if data.get("Plot") and data["Plot"] != "N/A" and not movie.description:
                movie.description = str(data["Plot"])
            if data.get("Poster") and data["Poster"] != "N/A" and not movie.poster_url:
                movie.poster_url = str(data["Poster"])
        except Exception as exc:
            logger.debug("OMDb enrichment error for %s: %s", movie.imdb_id, exc)

    async def _search_imdb_suggestion(self, query: str, limit: int) -> list[MovieInfo]:
        url = f"https://v3.sg.media-imdb.com/suggestion/x/{quote(query)}.json"
        try:
            async with self._session.get(
                url, headers=_BROWSER_HEADERS, timeout=aiohttp.ClientTimeout(total=10)
            ) as resp:
                if resp.status != 200:
                    return []
                data = await resp.json(content_type=None)
        except Exception as exc:
            logger.warning("IMDb suggestion search error: %s", exc)
            return []

        items: list[MovieInfo] = []
        for entry in data.get("d") or []:
            imdb_id = str(entry.get("id") or "")
            if not imdb_id.startswith("tt"):
                continue
            title = entry.get("l")
            if not title:
                continue
            cast_raw = entry.get("s") or ""
            actors = [a.strip() for a in str(cast_raw).split(",") if a.strip()][:5]
            img = entry.get("i") or {}
            poster_url = img.get("imageUrl") if isinstance(img, dict) else None
            year = entry.get("y")
            items.append(
                MovieInfo(
                    movie_key=f"imdb:{imdb_id}",
                    title=str(title),
                    year=str(year) if year else None,
                    kind=str(entry.get("q") or "") or None,
                    actors=actors,
                    poster_url=poster_url,
                    imdb_id=imdb_id,
                    imdb_url=f"https://www.imdb.com/title/{imdb_id}/",
                    source="imdb",
                )
            )
            if len(items) >= limit:
                break
        return items

    async def _search_itunes_movies(self, query: str, limit: int) -> list[MovieInfo]:
        url = f"https://itunes.apple.com/search?term={quote(query)}&entity=movie&limit={limit}"
        try:
            async with self._session.get(
                url, timeout=aiohttp.ClientTimeout(total=10)
            ) as resp:
                if resp.status != 200:
                    return []
                data = await resp.json(content_type=None)
        except Exception as exc:
            logger.warning("iTunes movie search error: %s", exc)
            return []

        items: list[MovieInfo] = []
        for row in data.get("results") or []:
            title = row.get("trackName")
            if not title:
                continue
            tid = str(row.get("trackId") or title)
            release = str(row.get("releaseDate") or "")
            year = release[:4] if len(release) >= 4 else None
            artwork = row.get("artworkUrl100")
            if isinstance(artwork, str):
                artwork = artwork.replace("100x100bb", "600x600bb")
            ms = row.get("trackTimeMillis")
            items.append(
                MovieInfo(
                    movie_key=f"itunes:{tid}",
                    title=str(title),
                    year=year,
                    kind="feature",
                    genres=[str(row["primaryGenreName"])]
                    if row.get("primaryGenreName")
                    else [],
                    director=str(row["artistName"]) if row.get("artistName") else None,
                    duration_min=int(ms // 60000) if ms else None,
                    description=row.get("longDescription") or row.get("shortDescription"),
                    poster_url=artwork,
                    source="itunes",
                )
            )
        return items

    async def _enrich_from_cinemeta(self, movie: MovieInfo) -> None:
        if not movie.imdb_id:
            return
        kind_l = (movie.kind or "").lower()
        order = ("series", "movie") if ("tv" in kind_l or "series" in kind_l) else ("movie", "series")
        meta: dict[str, Any] | None = None

        for media_type in order:
            url = f"https://v3-cinemeta.strem.io/meta/{media_type}/{movie.imdb_id}.json"
            try:
                async with self._session.get(
                    url, timeout=aiohttp.ClientTimeout(total=8)
                ) as resp:
                    if resp.status != 200:
                        continue
                    payload = await resp.json(content_type=None)
                    candidate = payload.get("meta") if isinstance(payload, dict) else None
                    if isinstance(candidate, dict) and candidate.get("name"):
                        meta = candidate
                        break
            except Exception as exc:
                logger.debug("Cinemeta fetch error for %s (%s): %s", movie.imdb_id, media_type, exc)

        if not meta:
            return

        if meta.get("name") and (not movie.title or movie.title == movie.imdb_id):
            movie.title = str(meta["name"])
        if meta.get("year") and not movie.year:
            movie.year = str(meta["year"])[:4]
        if meta.get("imdbRating") and not movie.rating_imdb:
            movie.rating_imdb = str(meta["imdbRating"])
        if isinstance(meta.get("genres"), list) and not movie.genres:
            movie.genres = [str(g) for g in meta["genres"] if g]
        if not movie.director:
            directors = meta.get("director")
            if isinstance(directors, list) and directors:
                movie.director = ", ".join(str(d) for d in directors[:2] if d)
            elif isinstance(directors, str) and directors.strip():
                movie.director = directors.strip()
        if isinstance(meta.get("cast"), list):
            cast = [str(a) for a in meta["cast"] if a][:5]
            if len(cast) > len(movie.actors):
                movie.actors = cast
        if meta.get("description") and not movie.description:
            movie.description = str(meta["description"]).strip()
        if meta.get("runtime") and not movie.duration_min:
            m = re.search(r"(\d+)", str(meta["runtime"]))
            if m:
                movie.duration_min = int(m.group(1))
        if meta.get("poster") and not movie.poster_url:
            movie.poster_url = str(meta["poster"])
        if not movie.trailer_url and isinstance(meta.get("trailers"), list):
            for tr in meta["trailers"]:
                if isinstance(tr, dict) and tr.get("source"):
                    movie.trailer_url = f"https://www.youtube.com/watch?v={tr['source']}"
                    break

    async def _enrich_from_imdb_page(self, movie: MovieInfo) -> None:
        if not movie.imdb_id:
            return
        url = f"https://www.imdb.com/title/{movie.imdb_id}/"
        try:
            async with self._session.get(
                url, headers=_BROWSER_HEADERS, timeout=aiohttp.ClientTimeout(total=10)
            ) as resp:
                if resp.status != 200:
                    return
                raw_html = await resp.text(errors="ignore")
        except Exception as exc:
            logger.debug("IMDb page fetch error for %s: %s", movie.imdb_id, exc)
            return

        match = _LD_JSON_RE.search(raw_html)
        if not match:
            return
        try:
            ld = json.loads(match.group(1))
        except Exception:
            return
        if not isinstance(ld, dict):
            return

        agg = ld.get("aggregateRating")
        if isinstance(agg, dict) and agg.get("ratingValue") and not movie.rating_imdb:
            movie.rating_imdb = str(agg["ratingValue"])

        raw_genres = ld.get("genre")
        if raw_genres and not movie.genres:
            if isinstance(raw_genres, list):
                movie.genres = [str(g) for g in raw_genres if g]
            elif isinstance(raw_genres, str):
                movie.genres = [raw_genres]

        if not movie.director:
            dirs = _extract_names(ld.get("director"), limit=2)
            if dirs:
                movie.director = ", ".join(dirs)

        acts = _extract_names(ld.get("actor"), limit=5)
        if len(acts) > len(movie.actors):
            movie.actors = acts

        if ld.get("description") and not movie.description:
            movie.description = html.unescape(str(ld["description"])).strip()

        if ld.get("duration") and not movie.duration_min:
            movie.duration_min = _parse_iso_duration(str(ld["duration"]))

        if ld.get("image") and not movie.poster_url:
            movie.poster_url = str(ld["image"])
