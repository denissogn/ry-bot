"""Discovery: search, chart, genre, rec, similar, obscure, roulette, anniversary, aotd"""

import asyncio
import random
from datetime import datetime
from typing import Any, Awaitable, Callable, Optional, Sequence

import discord
from discord.ext import commands

import config
from bot.client import RyBot
from bot.errors import NotFound
from bot.group import add_ry_cog
from bot.services import rym
from bot.services.catalog import Album
from bot.services.recommend import Suggestion
from bot.services.spotify import require_now_playing
from bot.ui import embeds
from bot.ui.cards import Card, suggestion_card
from bot.ui.details import linked
from bot.ui.views import Pages, chunks, links
from bot.utils import filters
from bot.utils.text import clean_query, safe, slug

Chooser = Callable[[set[str]], Awaitable[Suggestion]]


class Discovery(commands.Cog):
    def __init__(self, bot: RyBot) -> None:
        self.bot = bot
        self._daily_lock = asyncio.Lock()

    async def _suggest(self, ctx: commands.Context, heading: str, choose: Chooser, extra: Sequence[Any] = ()) -> None:
        """Send a suggestion with an "Another" button that runs `choose` again.

        Suggestions are remembered for each person, so they don't come back soon.
        """
        user_id = ctx.author.id

        async def card() -> Card:
            suggestion = await choose(await self.bot.db.suggested(user_id, config.DONT_REPEAT_DAYS))
            await self.bot.db.add_suggestion(user_id, suggestion.album.key)
            return await suggestion_card(self.bot, suggestion, heading, user_id, again=card, extra=extra)

        async with ctx.typing():
            embed, view = await card()
        view.message = await ctx.send(embed=embed, view=view)

    # ---- Suggestions -------------------------------------------------------
    @commands.command(
        aliases=["r"], usage="[genre] [year or decade]", help="Get a recommendation",
        extras={
            "examples": ["", "shoegaze", "1990s", "trip hop 90s"],
            "details": "On its own, it's based on the artist you're playing. "
            "With a genre, year or decade it doesn't need Spotify.",
        },
    )
    @commands.cooldown(*config.SLOW, commands.BucketType.user)
    async def rec(self, ctx: commands.Context, *, options: Optional[str] = None) -> None:
        wanted = filters.parse(options)
        if wanted:
            await self._suggest(
                ctx, f"Recommended · {wanted}", lambda avoid: self.bot.recommender.filtered(wanted, avoid)
            )
            return
        music = require_now_playing(ctx.author)
        await self._suggest(
            ctx, f"Because you're playing {music.artist}",
            lambda avoid: self.bot.recommender.for_artist(music.artist, music.album, avoid),
        )

    @commands.command(
        aliases=["random"], usage="[genre] [year or decade]", help="Spin for a random album",
        extras={"examples": ["", "ambient", "1997"]},
    )
    @commands.cooldown(*config.SLOW, commands.BucketType.user)
    async def roulette(self, ctx: commands.Context, *, options: Optional[str] = None) -> None:
        wanted = filters.parse(options)

        async def choose(avoid: set[str]) -> Suggestion:
            if wanted:
                return await self.bot.recommender.filtered(wanted, avoid)
            return Suggestion(self.bot.catalog.pick(avoid), "From this bot's album list")

        await self._suggest(ctx, f"Roulette · {wanted}" if wanted else "Roulette", choose)

    @commands.command(
        usage="[genre] [year or decade]", help="Get a lesser-known album",
        extras={
            "examples": ["", "post-punk"],
            "details": "These are hand-picked. No free service shares dependable popularity numbers, so none are used.",
        },
    )
    @commands.cooldown(*config.SLOW, commands.BucketType.user)
    async def obscure(self, ctx: commands.Context, *, options: Optional[str] = None) -> None:
        wanted = filters.parse(options)

        async def choose(avoid: set[str]) -> Suggestion:
            return self.bot.recommender.obscure(wanted, avoid)

        await self._suggest(ctx, f"Lesser known · {wanted}" if wanted else "Lesser known", choose)

    @commands.command(aliases=["onthisday"], help="Find albums released on today's date")
    @commands.cooldown(*config.SLOW, commands.BucketType.user)
    async def anniversary(self, ctx: commands.Context) -> None:
        today = datetime.now(self.bot.settings.timezone).date()

        async def choose(avoid: set[str]) -> Suggestion:
            return (await self.bot.recommender.anniversary(today, avoid))[0]

        async def more() -> discord.Embed:
            _, others = await self.bot.recommender.anniversary(today, set())
            rows = [
                f"`{match.year}` {linked(match.title, rym.album_search(match.artists, match.title).search, 60)} "
                f"by {safe(match.artists, 50)}"
                for match in sorted(others[:18], key=lambda match: match.year or 0)
            ]
            return embeds.base(
                f"Released on {today.day} {today:%B}", "\n".join(rows) or "Nothing else found.", footer="MusicBrainz · Titles search RYM"
            )

        await self._suggest(ctx, f"On this day · {today.day} {today:%B}", choose, extra=[("More from this day", more)])

    @commands.command(aliases=["sim"], help="Find artists like the one you're playing")
    @commands.cooldown(*config.SLOW, commands.BucketType.user)
    async def similar(self, ctx: commands.Context) -> None:
        music = require_now_playing(ctx.author)
        async with ctx.typing():
            match = await self.bot.musicbrainz.find_artist(music.artist, music.album)
            if match is None or not match.exact:
                raise NotFound(f"MusicBrainz has no clear match for **{safe(music.artist)}**, so I can't compare them.")
            artists = await self.bot.listenbrainz.similar_artists(match.id)
            colour = await self.bot.colours.of(music.cover_url)
        if not artists:
            raise NotFound(f"ListenBrainz doesn't have enough listening data for **{safe(match.name)}** yet.")

        pages = []
        for group in chunks(list(enumerate(artists[: config.SIMILAR_TOTAL], start=1)), config.LIST_PER_PAGE):
            rows = [
                f"`{number:>2}` **{linked(artist.name, rym.artist_search(artist.name).search)}**"
                + (f" · {safe(artist.comment, 60)}" if artist.comment else "")
                for number, artist in group
            ]
            pages.append(
                embeds.base(
                    f"Similar to {safe(match.name)}", "\n".join(rows), colour=colour, thumbnail=music.cover_url,
                    footer="Often played together · ListenBrainz · Names search RYM",
                )
            )
        await Pages.of(ctx.author.id, pages).start(ctx)

    # ---- Album of the day --------------------------------------------------
    @commands.command(help="See the album of the day")
    @commands.cooldown(*config.SLOW, commands.BucketType.user)
    async def aotd(self, ctx: commands.Context) -> None:
        async with ctx.typing():
            embed, view = await self.daily_card()
        view.message = await ctx.send(embed=embed, view=view)

    async def daily_card(self) -> Card:
        """Also used by the daily post in bot/cogs/server.py."""
        today = datetime.now(self.bot.settings.timezone).date()
        album = await self._album_for(today.isoformat())
        reason = "A lesser-known pick from this bot's list" if album.obscure else "From this bot's album list"
        return await suggestion_card(
            self.bot, Suggestion(album, reason), f"Album of the day · {today.day} {today:%B %Y}", owner_id=0
        )

    async def _album_for(self, day: str) -> Album:
        """The day's album. It is saved, so restarts don't change it."""
        async with self._daily_lock:
            key = await self.bot.db.daily_album(day)
            album = self.bot.catalog.get(key) if key else None
            if album is None:
                # Don't repeat an album until most of the list has been used, and
                # avoid the artists and main genres of the last few days.
                recent = await self.bot.db.recent_daily_albums(len(self.bot.catalog) * 3 // 4)
                lately = [found for found in map(self.bot.catalog.get, recent[:5]) if found]
                artists = {item.artist for item in lately}
                genres = {item.genres[0] for item in lately[:3] if item.genres}
                close = {
                    item.key for item in self.bot.catalog.albums
                    if item.artist in artists or (item.genres and item.genres[0] in genres)
                }
                album = self.bot.catalog.pick(avoid={*recent, *close}, rng=random.Random(day))
                await self.bot.db.set_daily_album(day, album.key)
            return album

    # ---- Links to RYM ------------------------------------------------------
    @commands.command(aliases=["s"], usage="<query>", help="Search RYM for an album or artist", extras={"examples": ["souvlaki"]})
    @commands.cooldown(*config.QUICK, commands.BucketType.user)
    async def search(self, ctx: commands.Context, *, query: str) -> None:
        query = clean_query(query)
        embed = embeds.base(
            safe(query), "Search Rate Your Music for this name.", heading="RYM search", url=rym.search_url(query)
        )
        await ctx.send(
            embed=embed,
            view=links(("Albums", rym.search_url(query, "album")), ("Artists", rym.search_url(query, "artist"))),
        )

    @commands.command(
        aliases=["charts"], usage="[genre] [year or decade]", help="Open a RYM album chart",
        extras={
            "examples": ["1997", "1990s", "shoegaze", "shoegaze 1990s"],
            "details": "On its own, it opens this year's chart. Without a year, a genre's chart covers all time.",
        },
    )
    @commands.cooldown(*config.QUICK, commands.BucketType.user)
    async def chart(self, ctx: commands.Context, *, options: Optional[str] = None) -> None:
        wanted = filters.parse(options)
        period = wanted.period
        if not wanted:
            period = str(datetime.now(self.bot.settings.timezone).year)
        genre_slug, note, name = None, None, wanted.genre
        if name:
            async with ctx.typing():
                genre_slug = await self.bot.rym.genre_slug(name)
                corrected = self.bot.catalog.closest_genre(name)
                if genre_slug is None and corrected:
                    name, genre_slug = corrected, await self.bot.rym.genre_slug(corrected)
            if genre_slug is None:
                genre_slug = slug(name)
                note = "I couldn't confirm that RYM has this genre, so the chart may be empty."
            if genre_slug is None:
                raise NotFound(f"I don't recognise the genre **{safe(name)}**.")
        title = f"Top {name.lower() + ' ' if name else ''}albums of {'the ' + period if period and period.endswith('s') else period or 'all time'}"
        url = rym.chart_url(period, genre_slug)
        embed = embeds.base(
            title, embeds.lines("The current chart, live on Rate Your Music.", embeds.small(note) if note else None),
            url=url, heading="RYM chart",
        )
        buttons = [("Open chart", url)]
        if period:
            buttons.append(("All time", rym.chart_url(None, genre_slug)))
        if genre_slug and not note:
            buttons.append(("About this genre", f"{rym.SITE}/genre/{genre_slug}/"))
        await ctx.send(embed=embed, view=links(*buttons))

    @commands.command(aliases=["g"], usage="<genre>", help="Open a genre on RYM", extras={"examples": ["dream pop"]})
    @commands.cooldown(*config.QUICK, commands.BucketType.user)
    async def genre(self, ctx: commands.Context, *, genre: str) -> None:
        genre = clean_query(genre, "genre")
        async with ctx.typing():
            link = await self.bot.rym.genre(genre)
            corrected = self.bot.catalog.closest_genre(genre)
            if not link.exact and corrected:
                better = await self.bot.rym.genre(corrected)
                if better.exact:
                    genre, link = corrected, better
        text = "Genre page on Rate Your Music." if link.exact else embeds.small("I couldn't confirm that RYM has this genre.")
        embed = embeds.base(
            safe(genre.title() if genre.islower() else genre), text, url=link.url, heading="RYM genre"
        )
        await ctx.send(embed=embed, view=links(*link.buttons))


async def setup(bot: RyBot) -> None:
    await add_ry_cog(bot, Discovery(bot))
