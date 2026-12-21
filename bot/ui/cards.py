"""Album cards with their buttons, used by several commands."""

import asyncio
from typing import TYPE_CHECKING, Awaitable, Callable, Optional, Sequence

import discord

from bot.services import spotify
from bot.services.recommend import Suggestion
from bot.services.spotify import NowPlaying
from bot.ui import embeds
from bot.ui.details import tracklist
from bot.ui.views import AlbumView

if TYPE_CHECKING:
    from bot.client import RyBot

Card = tuple[discord.Embed, AlbumView]


async def playing_card(bot: "RyBot", member: discord.Member, music: NowPlaying, owner_id: int) -> Card:
    """The .ry card."""
    link, facts, colour = await bot.lookup.card(music)
    embed = embeds.playing(member, music, link, colour, facts)

    async def save(user: discord.abc.User) -> str:
        assert music.album is not None
        return await bot.wishlist.add_and_say(
            user.id, music.artist, music.album, artists=music.artist_names, cover=music.cover_url,
            spotify=music.track_url,
        )

    async def tracks() -> discord.Embed:
        return (await tracklist(bot, music))[0]

    view = AlbumView(
        owner_id, save=save if music.album else None, extra=[("Tracklist", tracks)] if music.album else [],
        buttons=[*link.buttons, ("Open on Spotify", music.track_url)],
    )
    return embed, view


async def suggestion_card(
    bot: "RyBot", suggestion: Suggestion, heading: str, owner_id: int,
    again: Optional[Callable[[], Awaitable[Card]]] = None,
    extra: Sequence[tuple[str, Callable[[], Awaitable[discord.Embed]]]] = (),
) -> Card:
    """A suggested album, with Save and links, and Another if it can be repeated."""
    item = suggestion.album

    async def cover() -> Optional[str]:
        if item.mbid:
            return await bot.covers.of(item.mbid)
        return await bot.covers.find(item.artist, item.title, item.year)

    picture, link = await asyncio.gather(cover(), bot.rym.album(item.artist, item.title, year=item.year))
    # A small copy is enough to find the colour, and quicker to fetch.
    colour = await bot.colours.of(picture.replace("front-500", "front-250") if picture else None)

    async def save(user: discord.abc.User) -> str:
        return await bot.wishlist.add_and_say(user.id, item.artist, item.title, cover=picture)

    embed = embeds.album(item, link, heading, picture, colour, suggestion.reason)
    view = AlbumView(
        owner_id, save=save, another=again, extra=extra,
        buttons=[*link.buttons, ("Open on Spotify", spotify.search_url(item.artist, item.title))],
    )
    return embed, view


