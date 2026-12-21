"""Chooses albums to suggest, and says honestly why."""

import random
from dataclasses import dataclass, replace
from datetime import date
from typing import Collection, Optional

from bot.errors import NotFound, ServiceError
from bot.services.catalog import Album, AlbumCatalog
from bot.services.listenbrainz import ListenBrainz
from bot.services.musicbrainz import AlbumMatch, MusicBrainz
from bot.utils.filters import Filters
from bot.utils.text import safe

LOCAL = "From this bot's album list"


@dataclass(frozen=True)
class Suggestion:
    album: Album
    reason: str
    genre_source: str = ""  # who says the album has these genres


def _from_match(match: AlbumMatch, genre: Optional[str] = None) -> Album:
    return Album(match.artists, match.title, match.year, (genre,) if genre else (), mbid=match.id)


def _fresh(albums: list[Album], avoid: Collection[str]) -> list[Album]:
    return [album for album in albums if album.key not in avoid]


class Recommender:
    def __init__(self, catalog: AlbumCatalog, musicbrainz: MusicBrainz, listenbrainz: ListenBrainz) -> None:
        self._catalog = catalog
        self._mb = musicbrainz
        self._lb = listenbrainz

    # ---- Based on an artist ------------------------------------------------
    async def for_artist(self, artist: str, playing_album: Optional[str], avoid: Collection[str]) -> Suggestion:
        """1. Pick an album by someone people play alongside this artist.
        2. If that isn't possible, use a shared genre from the local list."""
        failure: Optional[ServiceError] = None
        try:
            result = await self._from_listeners(artist, playing_album, avoid)
            if result is not None:
                return result
        except ServiceError as error:
            failure = error

        options = self._catalog.sharing_genre(artist)
        if options:
            return Suggestion(
                random.choice(_fresh(options, avoid) or options),
                f"Shares a genre with {safe(artist)} in this bot's album list", LOCAL,
            )
        if failure is not None:
            raise failure
        raise NotFound(
            f"There isn't enough listening data for **{safe(artist)}** to recommend something. "
            "Try a genre instead, like `.ry rec shoegaze`."
        )

    async def _from_listeners(
        self, artist: str, playing_album: Optional[str], avoid: Collection[str]
    ) -> Optional[Suggestion]:
        match = await self._mb.find_artist(artist, playing_album)
        if match is None:
            return None
        closest = (await self._lb.similar_artists(match.id))[:30]
        spare: Optional[Suggestion] = None
        for similar in random.sample(closest, min(4, len(closest))):
            albums = self._catalog.by_artist(similar.name) or [
                _from_match(album) for album in await self._mb.well_known_albums(similar.id)
            ]
            if not albums:
                continue
            fresh = _fresh(albums, avoid)
            result = Suggestion(
                random.choice(fresh or albums),
                f"{safe(similar.name)} is often played alongside {safe(match.name)}, according to ListenBrainz",
                LOCAL,
            )
            if fresh:
                return result
            spare = spare or result
        return spare

    # ---- Based on a genre, year or decade ----------------------------------
    async def filtered(self, filters: Filters, avoid: Collection[str]) -> Suggestion:
        """Mixes the local list with MusicBrainz's much larger one."""
        if filters.genre:
            corrected = self._catalog.closest_genre(filters.genre)
            if corrected and not self._catalog.matching(Filters(filters.genre)):
                filters = replace(filters, genre=corrected)

        local = self._catalog.matching(filters)
        failure: Optional[ServiceError] = None
        found: list[tuple[AlbumMatch, int]] = []
        try:
            found = await self._mb.albums_tagged(filters.genre, filters.start, filters.end)
        except ServiceError as error:
            failure = error

        fresh_local = _fresh(local, avoid)
        fresh_found = [pair for pair in found if _from_match(pair[0]).key not in avoid]
        # The local list is hand-picked, so lean on it, but only while it has
        # enough choice to not feel repetitive.
        if fresh_local and (not fresh_found or random.random() < min(0.6, len(fresh_local) / 15)):
            return Suggestion(random.choice(fresh_local), LOCAL, LOCAL)
        if fresh_found:
            weights = [min(editions, 12) for _, editions in fresh_found]
            match = random.choices(fresh_found, weights)[0][0]
            reason = f"Tagged {filters.genre} on MusicBrainz" if filters.genre else "Found on MusicBrainz"
            return Suggestion(_from_match(match, filters.genre and filters.genre.lower()), reason, "MusicBrainz tag")
        if local:
            return Suggestion(random.choice(local), LOCAL, LOCAL)
        if failure is not None:
            raise failure
        raise NotFound(f"I couldn't find any albums for **{safe(str(filters))}**. Try a broader genre or a decade.")

    def obscure(self, filters: Filters, avoid: Collection[str]) -> Suggestion:
        """Lesser-known picks come only from the hand-picked list. The free music
        services don't share dependable popularity numbers, so nothing is guessed."""
        options = self._catalog.matching(filters, obscure=True)
        if not options:
            raise NotFound(
                f"There are no lesser-known picks for **{safe(str(filters))}** in this bot's list yet. "
                "Try `.ry obscure` on its own."
            )
        return Suggestion(random.choice(_fresh(options, avoid) or options), "A lesser-known pick from this bot's list", LOCAL)

    # ---- Based on the date -------------------------------------------------
    async def anniversary(self, day: date, avoid: Collection[str]) -> tuple[Suggestion, list[AlbumMatch]]:
        """One album released on this day of the year, and the best known of the rest."""
        found = [match for match, _ in await self._mb.released_on(day)]
        if not found:
            raise NotFound(f"MusicBrainz has no well-documented albums released on {day.day} {day:%B}.")
        shortlist = found[:25]
        fresh = [match for match in shortlist if _from_match(match).key not in avoid]
        match = random.choice(fresh or shortlist)
        years = day.year - (match.year or day.year)
        reason = f"Released {years} year{'' if years == 1 else 's'} ago today, according to MusicBrainz"
        return Suggestion(_from_match(match), reason), [other for other in found[:40] if other.id != match.id]
