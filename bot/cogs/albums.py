"""Album: cover, tracklist, label, credits, discography, links, setlink"""

from typing import Optional

from discord.ext import commands

import config
from bot.client import RyBot
from bot.errors import NotAllowed, NotFound
from bot.group import add_ry_cog
from bot.services import covers, platforms, rym
from bot.services.spotify import require_album, require_now_playing
from bot.ui import details, embeds
from bot.ui.views import Pages, links
from bot.utils.text import clean_query, safe, strip_edition


class Album(commands.Cog):
    def __init__(self, bot: RyBot) -> None:
        self.bot = bot

    @commands.command(aliases=["album", "art"], help="Show the album cover as large as possible")
    @commands.cooldown(*config.QUICK, commands.BucketType.user)
    async def cover(self, ctx: commands.Context) -> None:
        music = require_now_playing(ctx.author)
        async with ctx.typing():
            link, _, colour = await self.bot.lookup.card(music)
            picture, full, note = music.cover_url, music.cover_url, "From Spotify"
            # The archive often has a bigger scan. A special edition can have
            # different artwork, so then Spotify's picture is the right one.
            if music.album and strip_edition(music.album) == music.album.strip():
                match = await self.bot.background.within(
                    config.LINK_WAIT, self.bot.musicbrainz.search_album(music.artist, music.album, song=music.song)
                )
                if match and match.match:
                    larger = await self.bot.background.within(
                        config.LINK_WAIT, self.bot.covers.of(match.match.id, "-1200")
                    )
                    if larger:
                        picture, full = larger, covers.address(match.match.id, "")
                        note = "From the Cover Art Archive"
        if not picture:
            raise NotFound("There's no artwork available for this track.")
        embed = embeds.base(
            safe(music.album or music.song), f"**{safe(music.artist_names)}**", url=link.url, colour=colour, footer=note
        )
        embed.set_image(url=picture)
        await ctx.send(embed=embed, view=links(("Full size", full), *link.buttons))

    @commands.command(aliases=["tracks", "tl"], help="List the songs on the current album")
    @commands.cooldown(*config.SLOW, commands.BucketType.user)
    async def tracklist(self, ctx: commands.Context) -> None:
        music = require_album(ctx.author)
        async with ctx.typing():
            pages = await details.tracklist(self.bot, music)
        await Pages.of(ctx.author.id, pages).start(ctx)

    @commands.command(help="Show the current album's record label")
    @commands.cooldown(*config.SLOW, commands.BucketType.user)
    async def label(self, ctx: commands.Context) -> None:
        music = require_album(ctx.author)
        async with ctx.typing():
            embed = await details.label(self.bot, music)
        await ctx.send(embed=embed)

    @commands.command(name="credits", help="Show who made the current album")
    @commands.cooldown(*config.SLOW, commands.BucketType.user)
    async def show_credits(self, ctx: commands.Context) -> None:
        music = require_album(ctx.author)
        async with ctx.typing():
            embed = await details.credits(self.bot, music)
        await ctx.send(embed=embed)

    @commands.command(
        aliases=["disco"], usage="[artist]", help="Browse an artist's releases", extras={"examples": ["", "Slowdive"]}
    )
    @commands.cooldown(*config.SLOW, commands.BucketType.user)
    async def discography(self, ctx: commands.Context, *, artist: Optional[str] = None) -> None:
        music = None if artist else require_now_playing(ctx.author)
        name = clean_query(artist, "artist name") if artist else music.artist  # type: ignore[union-attr]
        async with ctx.typing():
            match = await self.bot.musicbrainz.find_artist(name, music.album if music else None)
            if match is None:
                raise NotFound(f"MusicBrainz has no artist called **{safe(name)}**. Check the spelling.")
            items = await self.bot.musicbrainz.discography(match.id)
            if not items:
                raise NotFound(f"MusicBrainz doesn't list any releases for **{safe(match.name)}** yet.")
            note = None
            if not match.exact:
                note = f"Closest match for “{safe(name, 80)}”"
            elif not match.certain:
                about = f" ({safe(match.comment, 80)})" if match.comment else ""
                note = f"Several artists have this name. Showing the best match{about}."
            link = await self.bot.rym.artist(match.name, album=music.album if music else None)
            cover = music.cover_url if music else None
            sections, totals = details.discography(
                match, items, link.url, await self.bot.colours.of(cover), cover, note
            )
        await Pages(ctx.author.id, sections, totals).start(ctx)

    @commands.command(name="links", aliases=["platforms"], help="Find the current album on other music sites")
    @commands.cooldown(*config.SLOW, commands.BucketType.user)
    async def show_links(self, ctx: commands.Context) -> None:
        music = require_album(ctx.author)
        assert music.album is not None
        async with ctx.typing():
            link, facts, colour = await self.bot.lookup.card(music)
            recorded = list(facts.urls) if facts else []
            if facts:
                # Streaming links are recorded on one edition rather than the album.
                recorded += await self.bot.background.within(config.LINK_WAIT, self._edition_links(facts.id, music.album)) or []
        sites = platforms.album_links(music.artist, strip_edition(music.album), recorded)
        exact = [site.name for site in sites if site.exact]
        searches = [site.name for site in sites if not site.exact]
        embed = embeds.base(
            safe(music.album),
            embeds.lines(
                f"**{safe(music.artist_names)}**", "",
                f"Album pages: {', '.join(exact)}" if exact else None,
                f"Searches: {', '.join(searches)}" if searches else None,
                "" if not link.exact else None,
                embeds.unconfirmed(link),
            ),
            url=link.url, colour=colour, heading="Find this album", thumbnail=music.cover_url,
        )
        await ctx.send(
            embed=embed,
            view=links(
                *link.buttons, ("This song everywhere", platforms.every_platform(music.track_id)),
                *((site.name, site.url) for site in sites),
            ),
        )

    async def _edition_links(self, album_id: str, album: str) -> list[str]:
        edition = self.bot.musicbrainz.choose_edition(await self.bot.musicbrainz.editions(album_id), album)
        return list((await self.bot.musicbrainz.edition_details(edition.id)).urls) if edition else []

    @commands.command(
        usage="<RYM address or remove>", help="Save the correct RYM page for the current album",
        extras={
            "examples": ["https://rateyourmusic.com/release/album/slowdive/souvlaki/", "remove"],
            "details": "Only the bot's owner and people listed in LINK_EDITORS can use this, because it changes the "
            "link for everyone. An artist page works too, and is saved for the current artist.",
        },
    )
    @commands.cooldown(*config.QUICK, commands.BucketType.user)
    async def setlink(self, ctx: commands.Context, *, url: str) -> None:
        if ctx.author.id not in self.bot.settings.link_editors and not await self.bot.is_owner(ctx.author):
            raise NotAllowed("Only the bot's owner and its chosen link editors can save RYM pages.")
        music = require_album(ctx.author)
        assert music.album is not None

        if url.strip().lower() == "remove":
            if not await self.bot.rym.forget_checked(music.artist, music.album, music.cover_url):
                raise NotFound("There's no saved page for this album.")
            await ctx.send(embed=embeds.message("Page removed", f"I'll look for **{safe(music.album)}** automatically again."))
            return

        kind, page = rym.read_page_url(url)
        async with ctx.typing():
            await self.bot.rym.save_checked(kind, page, ctx.author.id, music.artist, music.album, music.cover_url)
        name = music.album if kind == "album" else music.artist
        embed = embeds.base(
            safe(name), "This RYM page is now used for everyone.", url=page, heading="Page saved",
            thumbnail=music.cover_url, colour=await self.bot.colours.of(music.cover_url),
        )
        await ctx.send(embed=embed, view=links(("Open on RYM", page)))


async def setup(bot: RyBot) -> None:
    await add_ry_cog(bot, Album(bot))
