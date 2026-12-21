"""Links to Rate Your Music.

This file never opens rateyourmusic.com. RYM has no public API and doesn't
allow scraping, so a link comes from the first of these that has one:

  1. a page someone checked: .ry setlink, or data/rym_links.json
  2. MusicBrainz, whose editors record RYM pages
  3. Wikidata, whose editors record RYM identifiers
  4. an address built from the names. It may not exist, so it is always
     labelled as unconfirmed and shown next to number 5
  5. a RYM search, which always works
"""

import json
import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Optional
from urllib.parse import quote, urlencode, urlsplit

import config
from bot.database.db import Database
from bot.errors import InvalidInput, ServiceError
from bot.services.http import DAY
from bot.services.musicbrainz import MusicBrainz
from bot.services.wikidata import ARTIST_ID, RELEASE_ID, Wikidata
from bot.utils.background import Background
from bot.utils.text import album_key, normalise, same_title, slug, strip_edition

log = logging.getLogger("ry.rym")

SITE = "https://rateyourmusic.com"

# The part of a RYM address that says what kind of release it is.
_SECTIONS = {
    "Album": "album", "EP": "ep", "Single": "single", "Live": "live", "Compilation": "comp",
    "Soundtrack": "album", "Mixtape/Street": "mixtape", "DJ-mix": "djmix",
}


@dataclass(frozen=True)
class RymLink:
    search: str
    page: Optional[str] = None  # a confirmed page
    suggested: Optional[str] = None  # an unconfirmed guess
    source: Optional[str] = None  # who confirmed the page

    @property
    def exact(self) -> bool:
        return self.page is not None

    @property
    def url(self) -> str:
        """The safest single address: never an unconfirmed one."""
        return self.page or self.search

    @property
    def buttons(self) -> list[tuple[str, Optional[str]]]:
        if self.page:
            return [("Open on RYM", self.page)]
        return [("Search on RYM", self.search), ("Suggested RYM page", self.suggested)]


# ---- Building addresses ----------------------------------------------------
def search_url(query: str, kind: Optional[str] = None) -> str:
    """A RYM search. kind is "album", "artist" or None for everything."""
    params = {"searchterm": query}
    if kind is not None:
        params["searchtype"] = {"album": "l", "artist": "a"}[kind]
    return f"{SITE}/search?{urlencode(params)}"


def album_search(artist: str, album: str, section: Optional[str] = None) -> RymLink:
    title = strip_edition(album)
    artist_slug, album_slug = slug(artist), slug(title)
    guess = f"{SITE}/release/{section or 'album'}/{artist_slug}/{album_slug}/" if artist_slug and album_slug else None
    return RymLink(search_url(f"{artist} {title}", "album"), suggested=guess)


def artist_search(artist: str) -> RymLink:
    artist_slug = slug(artist)
    return RymLink(
        search_url(artist, "artist"), suggested=f"{SITE}/artist/{artist_slug}" if artist_slug else None
    )


def chart_url(period: Optional[str], genre_slug: Optional[str] = None) -> str:
    """period is a year, a decade like 1990s, or None for all time."""
    url = f"{SITE}/charts/top/album/{period or 'all-time'}/"
    # RYM writes hyphens inside a genre name as %2d in chart addresses.
    return f"{url}g:{quote(genre_slug).replace('-', '%2d')}/" if genre_slug else url


def read_page_url(text: str) -> tuple[str, str]:
    """Check an address someone pasted. Returns ("album" or "artist", clean address)."""
    parts = urlsplit(text.strip().strip("<>"))
    if parts.scheme not in ("http", "https") or parts.hostname not in ("rateyourmusic.com", "www.rateyourmusic.com"):
        raise InvalidInput("That isn't a Rate Your Music address. It should start with `https://rateyourmusic.com/`.")
    path = parts.path.rstrip("/")
    if re.fullmatch(r"/release/[a-z]+/[^/\s]+/[^/\s]+(/[^/\s]+)?", path):
        return "album", f"{SITE}{path}/"
    if re.fullmatch(r"/artist/[^/\s]+", path):
        return "artist", f"{SITE}{path}"
    raise InvalidInput(
        "That isn't an album or artist page. Open the page on RYM and copy its address, "
        "like `https://rateyourmusic.com/release/album/...`."
    )


def _recorded_page(urls: Iterable[str], section: str) -> Optional[str]:
    """The RYM page among some links, if there is one."""
    for url in urls:
        parts = urlsplit(url)
        if parts.hostname in ("rateyourmusic.com", "www.rateyourmusic.com") and parts.path.startswith(f"/{section}/"):
            return f"{SITE}{parts.path}"
    return None


def _album_keys(artist: str, album: str, cover: Optional[str]) -> list[str]:
    """Where an album's link may be saved, most specific first.

    The cover tells apart albums that share a title, like Weezer's.
    """
    key = album_key(artist, album)
    return [f"{key}#{cover.rsplit('/', 1)[-1]}", key] if cover else [key]


class RymLinks:
    def __init__(
        self, db: Database, musicbrainz: MusicBrainz, wikidata: Wikidata, background: Background, links_file: Path
    ) -> None:
        self._db = db
        self._mb = musicbrainz
        self._wikidata = wikidata
        self._background = background
        self._genres_loaded = False

        known = json.loads(links_file.read_text(encoding="utf-8"))
        self._albums = {album_key(a["artist"], a["album"]): a["url"] for a in known["albums"]}
        self._artists = {normalise(name): url for name, url in known["artists"].items()}
        self._genres = {normalise(name): urlsplit(url).path.split("/")[2] for name, url in known["genres"].items()}

    # ---- Albums ------------------------------------------------------------
    async def album(
        self, artist: str, album: str, *, song: Optional[str] = None, year: Optional[int] = None,
        cover: Optional[str] = None, wait: float = config.LINK_WAIT,
    ) -> RymLink:
        """The confirmed page if it can be found within `wait` seconds."""
        saved = await self.saved_album(artist, album, song=song, cover=cover)
        if saved is not None:
            return saved
        link = await self._background.within(wait, self._look_up_album(artist, album, song, year, cover))
        return link or album_search(artist, album)

    async def saved_album(
        self, artist: str, album: str, *, song: Optional[str] = None, cover: Optional[str] = None
    ) -> Optional[RymLink]:
        """What is already known, without going online."""
        keys = _album_keys(artist, album, cover)
        search = album_search(artist, album)
        checked = await self._db.verified_link("album", keys) or self._albums.get(keys[-1])
        if checked:
            return RymLink(search.search, checked, source="checked by hand")
        row = await self._db.rym_link("album", keys)
        if row is None:
            return None
        return self._choose(artist, album, song, row["url"], row["source"], bool(row["has_single"]), row["section"])

    async def _look_up_album(
        self, artist: str, album: str, song: Optional[str], year: Optional[int], cover: Optional[str]
    ) -> RymLink:
        found = await self._mb.search_album(artist, album, year=year, song=song)
        match, url, source, section = found.match, None, None, None
        complete = True
        if match is not None:
            section = _SECTIONS.get(match.kind)
            facts = await self._mb.album_facts(match.id)
            url, source = _recorded_page(facts.urls, "release"), "MusicBrainz"
            if url is None:
                url, source, complete = await self._from_wikidata(facts.urls, RELEASE_ID, "release")

        keys = _album_keys(artist, album, cover)
        has_single = bool(match and match.has_single)
        # When the title is shared, only remember the answer for this exact cover.
        if complete and (not found.shared or cover):
            await self._db.set_rym_link(
                "album", keys[0] if found.shared else keys[-1], url, source=source, section=section,
                has_single=has_single, keep_for=90 * DAY if url else 7 * DAY,
            )
        return self._choose(artist, album, song, url, source, has_single, section)

    async def _from_wikidata(
        self, urls: Iterable[str], prop: str, section: str
    ) -> tuple[Optional[str], Optional[str], bool]:
        """(address, source, whether the answer is final)"""
        try:
            value = await self._wikidata.identifier(urls, prop)
        except ServiceError:
            return None, None, False  # ask again next time
        if not value:
            return None, None, True
        path = quote(value.strip("/"), safe="/_-~%.,!'()*")
        return f"{SITE}/{section}/{path}" + ("/" if section == "release" else ""), "Wikidata", True

    @staticmethod
    def _choose(
        artist: str, album: str, song: Optional[str], url: Optional[str], source: Optional[str],
        has_single: bool, section: Optional[str],
    ) -> RymLink:
        search = album_search(artist, album, section)
        # Playing the title track of an album that also has a single of the same
        # name: Discord doesn't say which release it is, so don't claim to know.
        unclear = has_single and song is not None and same_title(song, album)
        if url and unclear:
            return RymLink(search.search, suggested=url)
        return RymLink(search.search, url, source=source) if url else search

    # ---- Artists -----------------------------------------------------------
    async def artist(
        self, name: str, *, album: Optional[str] = None, wait: float = config.LINK_WAIT
    ) -> RymLink:
        search = artist_search(name)
        checked = await self._db.verified_link("artist", [normalise(name)]) or self._artists.get(normalise(name))
        if checked:
            return RymLink(search.search, checked, source="checked by hand")
        # Artists can share a name, so the album is part of what is remembered.
        key = album_key(name, album or "")
        row = await self._db.rym_link("artist", [key])
        if row is not None:
            return RymLink(search.search, row["url"], source=row["source"]) if row["url"] else search
        return await self._background.within(wait, self._look_up_artist(name, album, key)) or search

    async def _look_up_artist(self, name: str, album: Optional[str], key: str) -> RymLink:
        match = await self._mb.find_artist(name, album)
        url, source, complete = None, None, True
        if match and match.certain and match.exact:
            urls = await self._mb.artist_urls(match.id)
            url, source = _recorded_page(urls, "artist"), "MusicBrainz"
            if url is None:
                url, source, complete = await self._from_wikidata(urls, ARTIST_ID, "artist")
        if complete:
            await self._db.set_rym_link(
                "artist", key, url, source=source, section=None, has_single=False,
                keep_for=90 * DAY if url else 7 * DAY,
            )
        search = artist_search(name)
        return RymLink(search.search, url, source=source) if url else search

    # ---- Links checked by a person -----------------------------------------
    async def save_checked(
        self, kind: str, url: str, user_id: int, artist: str, album: Optional[str], cover: Optional[str]
    ) -> None:
        if kind == "artist":
            await self._db.set_verified_link("artist", normalise(artist), url, user_id)
            return
        assert album is not None
        keys = _album_keys(artist, album, cover)
        found = await self._background.within(config.LINK_WAIT, self._mb.search_album(artist, album))
        await self._db.set_verified_link("album", keys[0] if found and found.shared else keys[-1], url, user_id)

    async def forget_checked(self, artist: str, album: str, cover: Optional[str]) -> bool:
        return await self._db.remove_verified_link("album", _album_keys(artist, album, cover))

    # ---- Genres ------------------------------------------------------------
    @property
    def genre_count(self) -> int:
        return len(set(self._genres.values()))

    async def load_genres(self) -> None:
        if self._genres_loaded:
            return
        rows = await self._wikidata.genres()
        # RYM's own name for a genre wins over Wikidata's label, then nicknames.
        for address, _, _ in rows:
            self._genres.setdefault(normalise(address), address)
        for address, label, _ in rows:
            self._genres.setdefault(normalise(label), address)
        for address, _, others in rows:
            for other in others:
                self._genres.setdefault(normalise(other), address)
        self._genres_loaded = True

    async def genre_slug(self, name: str) -> Optional[str]:
        """RYM's address name for a genre, if it is on record."""
        def known() -> Optional[str]:
            key = normalise(name)
            return self._genres.get(key) or self._genres.get(key.removesuffix(" music"))

        if known() is None and not self._genres_loaded:
            await self._background.within(config.LINK_WAIT, self.load_genres())
        return known()

    async def genre(self, name: str) -> RymLink:
        address = await self.genre_slug(name)
        if address:
            return RymLink(search_url(name), f"{SITE}/genre/{quote(address)}/", source="Wikidata")
        guess = slug(name)
        return RymLink(search_url(name), suggested=f"{SITE}/genre/{guess}/" if guess else None)
