"""Gathers everything known about what someone is playing, all at once."""

import asyncio
from typing import Optional

import config
from bot.errors import NotFound
from bot.services.colours import Colours
from bot.services.musicbrainz import AlbumFacts, AlbumMatch, MusicBrainz
from bot.services.rym import RymLink, RymLinks, artist_search
from bot.services.spotify import NowPlaying
from bot.utils.background import Background
from bot.utils.text import safe, same_title


class Lookup:
    def __init__(self, musicbrainz: MusicBrainz, rym: RymLinks, colours: Colours, background: Background) -> None:
        self._mb = musicbrainz
        self._rym = rym
        self._colours = colours
        self._background = background

    async def link(self, music: NowPlaying) -> RymLink:
        if not music.album:
            return artist_search(music.artist)
        return await self._rym.album(music.artist, music.album, song=music.song, cover=music.cover_url)

    async def facts(self, music: NowPlaying) -> Optional[AlbumFacts]:
        if not music.album:
            return None
        match = (await self._mb.search_album(music.artist, music.album, song=music.song)).match
        if match is None or (match.has_single and same_title(music.song, music.album)):
            return None  # it could be the album or the single, so don't guess
        return await self._mb.album_facts(match.id)

    async def card(self, music: NowPlaying) -> tuple[RymLink, Optional[AlbumFacts], int]:
        """Link, details and colour. Anything slow is left out this time, but
        still finishes in the background so it's ready for the next command."""
        link, facts, colour = await asyncio.gather(
            self.link(music),
            self._background.within(config.LINK_WAIT, self.facts(music)),
            self._colours.of(music.cover_url),
        )
        return link, facts, colour

    async def require_album(self, music: NowPlaying) -> AlbumMatch:
        """The album's MusicBrainz entry, or a clear explanation."""
        assert music.album is not None
        found = await self._mb.search_album(music.artist, music.album, song=music.song)
        if found.match is None:
            raise NotFound(
                f"**{safe(music.artist)}** has more than one release called **{safe(music.album)}**, and I can't tell "
                "which one this is." if found.shared else
                f"MusicBrainz doesn't have a clear match for **{safe(music.album)}** by **{safe(music.artist)}** yet."
            )
        return found.match
