"""Spotify: .ry, artist, who, lyrics"""

import difflib
import re
from typing import Optional
from urllib.parse import quote, quote_plus

import discord
from discord.ext import commands

import config
from bot.client import RyBot
from bot.errors import NotFound, UnknownCommand
from bot.services import rym
from bot.services.spotify import now_playing, require_now_playing
from bot.ui import embeds
from bot.ui.cards import playing_card
from bot.ui.details import linked
from bot.ui.views import Pages, chunks, links
from bot.utils.text import clean_query, join_within, normalise, safe, shorten, strip_edition, strip_featuring

# How Discord sends an @mention of a person: <@123> or <@!123>
MENTION = re.compile(r"<@!?\d+>")
# Endings that stop a lyrics site from finding a song: "- Live at ...", "- Radio Edit"
_VERSION = re.compile(r"\s+-\s+(?:.*\b(?:live|edit|version|mix|remix|mono|stereo|acoustic|demo|from)\b.*)$", re.I)


class Spotify(commands.Cog):
    def __init__(self, bot: RyBot) -> None:
        self.bot = bot

    @commands.group(
        name="ry", invoke_without_command=True, case_insensitive=True, usage="[@user]",
        help="See what you, or someone else, is playing",
        extras={"examples": ["", "@friend"]},
    )
    @commands.cooldown(*config.QUICK, commands.BucketType.user)
    async def ry(self, ctx: commands.Context, *, target: Optional[str] = None) -> None:
        member = ctx.author
        if target:
            try:
                member = await commands.MemberConverter().convert(ctx, target.strip())
            except commands.MemberNotFound:
                raise UnknownCommand(self._suggestion(target)) from None

        music = require_now_playing(member, is_self=member == ctx.author)
        async with ctx.typing():
            embed, view = await playing_card(self.bot, member, music, ctx.author.id)
        view.message = await ctx.send(embed=embed, view=view)

    def _suggestion(self, target: str) -> str:
        """Find the command someone meant, including by its short names."""
        words = {name: command.name for command in self.ry.commands for name in (command.name, *command.aliases)}
        typed = target.split()[0].lower()
        close = difflib.get_close_matches(typed, words, n=3, cutoff=0.6)
        names = list(dict.fromkeys(words[word] for word in close))[:2]
        text = f"`{shorten(typed, 40).replace('`', '')}` isn't a command or a member of this server."
        if not names:
            return f"{text} See `.ry help`."
        return f"{text} Did you mean {' or '.join(f'`.ry {name}`' for name in names)}?"

    @ry.command(
        usage="[artist or @user]", help="Link to your current artist, someone else's, or any artist by name",
        extras={"examples": ["", "Cocteau Twins", "@friend"]},
    )
    @commands.cooldown(*config.QUICK, commands.BucketType.user)
    async def artist(self, ctx: commands.Context, *, target: Optional[str] = None) -> None:
        target = (target or "").strip()
        if not target:
            await self._playing_artist(ctx, ctx.author)
        elif MENTION.fullmatch(target):
            # Only a real @mention means a person. Plain text is always an artist,
            # so a member who happens to be called "Prince" doesn't get in the way.
            await self._playing_artist(ctx, await commands.MemberConverter().convert(ctx, target))
        else:
            await self._named_artist(ctx, clean_query(target, "artist name"))

    async def _named_artist(self, ctx: commands.Context, typed: str) -> None:
        """An artist someone typed. Doesn't need Spotify."""
        async with ctx.typing():
            link = await self.bot.rym.artist(typed)
            match = await self.bot.background.within(config.LINK_WAIT, self.bot.musicbrainz.find_artist(typed))
            name, note = typed, None
            if match is not None and normalise(match.name) != normalise(typed):
                if not match.exact:  # a likely misspelling
                    note = f"Closest match for “{safe(typed, 80)}”"
                    link = await self.bot.rym.artist(match.name)
                name = match.name
            elif match is not None:
                name = match.name  # the artist's own capitals
        about = safe(match.comment) if match is not None and match.certain and match.comment else None
        embed = embeds.base(
            safe(name),
            embeds.lines(
                about, embeds.small(note) if note else None,
                embeds.small("Several artists share this name, so use the search.")
                if match is not None and match.exact and not match.certain and not link.exact else
                embeds.unconfirmed(link),
            ) or "Artist page on Rate Your Music",
            url=link.url, heading="RYM artist",
        )
        await ctx.send(embed=embed, view=links(*link.buttons))

    async def _playing_artist(self, ctx: commands.Context, member: discord.Member) -> None:
        """The artist a member is playing on Spotify."""
        music = require_now_playing(member, is_self=member == ctx.author)
        async with ctx.typing():
            link = await self.bot.rym.artist(music.artist, album=music.album)
            colour = await self.bot.colours.of(music.cover_url)

        embed = embeds.base(
            safe(music.artist),
            embeds.lines(
                f"Now playing: {safe(music.song)}", "" if not link.exact else None,
                embeds.unconfirmed(link),
            ),
            url=link.url, colour=colour, heading=member.display_name, member=member, thumbnail=music.cover_url,
        )
        if len(music.artists) > 1:
            others = [linked(name, rym.artist_search(name).search, 60) for name in music.artists[1:6]]
            embed.add_field(name="Also on this track", value=join_within(others, 1024), inline=False)
        await ctx.send(embed=embed, view=links(*link.buttons))

    @ry.command(aliases=["listening"], help="See who's listening in this server")
    @commands.cooldown(*config.QUICK, commands.BucketType.user)
    async def who(self, ctx: commands.Context) -> None:
        listeners = [(m, now_playing(m)) for m in ctx.guild.members if not m.bot]
        listeners = [(m, music) for m, music in listeners if music is not None]
        if not listeners:
            raise NotFound("Nobody here is showing Spotify activity right now.")
        listeners.sort(key=lambda pair: pair[0].display_name.casefold())

        pages = []
        for group in chunks(listeners, config.LIST_PER_PAGE):
            blocks = []
            for member, music in group:
                # Only links already on record: looking up a whole server would be slow.
                link = None
                if music.album:
                    link = await self.bot.rym.saved_album(
                        music.artist, music.album, song=music.song, cover=music.cover_url
                    ) or rym.album_search(music.artist, music.album)
                link = link or rym.artist_search(music.artist)
                song = linked(music.song, music.track_url, 70) if music.track_url else safe(music.song, 70)
                blocks.append(
                    f"**{safe(member.display_name, 40)}**\n"
                    f"{song} by {safe(music.artist_names, 70)}\n"
                    f"{linked(music.album or music.artist, link.url, 70)}"
                )
            cover = next((music.cover_url for _, music in group if music.cover_url), None)
            pages.append(
                embeds.base(
                    "Listening now", "\n\n".join(blocks), thumbnail=cover, colour=await self.bot.colours.of(cover),
                    footer=f"{len(listeners)} listening · Songs open Spotify, albums open RYM",
                )
            )
        await Pages.of(ctx.author.id, pages).start(ctx)

    @ry.command(aliases=["ly"], help="Find lyrics for the current song")
    @commands.cooldown(*config.QUICK, commands.BucketType.user)
    async def lyrics(self, ctx: commands.Context) -> None:
        music = require_now_playing(ctx.author)
        song = strip_featuring(strip_edition(music.song))
        song = _VERSION.sub("", song).strip() or song
        words = f"{music.artist} {song}"
        genius = "https://genius.com/search?q=" + quote(words, safe="")
        # Quotation marks ask the search engine for this exact song and artist.
        web = "https://duckduckgo.com/?q=" + quote_plus(f'"{song}" "{music.artist}" lyrics')
        embed = embeds.base(
            safe(music.song), f"**{safe(music.artist_names)}**", url=genius, heading="Lyrics search",
            colour=await self.bot.colours.of(music.cover_url), thumbnail=music.cover_url,
        )
        await ctx.send(embed=embed, view=links(("Search Genius", genius), ("Search the web", web)))


async def setup(bot: RyBot) -> None:
    # This cog owns the .ry group, so it is added normally.
    await bot.add_cog(Spotify(bot))
