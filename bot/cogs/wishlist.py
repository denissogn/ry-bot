"""Wishlist: save, wishlist, unsave, shuffle"""

import random
from typing import Optional

import discord
from aiosqlite import Row
from discord.ext import commands

import config
from bot.client import RyBot
from bot.errors import InvalidInput, NotFound, Private, ServiceError
from bot.group import add_ry_cog
from bot.services import rym, spotify
from bot.services.musicbrainz import AlbumMatch
from bot.services.spotify import require_album
from bot.ui import embeds
from bot.ui.cards import Card
from bot.ui.details import linked
from bot.ui.views import AlbumView, Choose, Pages, chunks
from bot.utils.text import clean_query, count, normalise, safe, similarity, split_album, strip_edition


def main_artist(row: Row) -> str:
    """The first artist of a saved album: "Tyler, the Creator" from
    "Tyler, the Creator, Kali Uchis". The simplified key says where to stop."""
    wanted = row["album_key"].split("|")[0]
    parts = row["artist"].split(", ")
    names = (", ".join(parts[:length]) for length in range(1, len(parts) + 1))
    return next((name for name in names if normalise(name) == wanted), row["artist"])


class Wishlist(commands.Cog):
    def __init__(self, bot: RyBot) -> None:
        self.bot = bot

    async def _saved(self, ctx: commands.Context, album: str, artist: str, cover: Optional[str], added: bool) -> discord.Embed:
        return embeds.base(
            safe(album), f"**{safe(artist)}**", thumbnail=cover, colour=await self.bot.colours.of(cover),
            heading="Saved to your wishlist" if added else "Already on your wishlist", member=ctx.author,
        )

    @commands.command(
        aliases=["add"], usage="[artist - album]", help="Save an album to your wishlist",
        extras={"examples": ["", "Slowdive - Souvlaki"], "details": "On its own, it saves what you're playing."},
    )
    @commands.cooldown(*config.QUICK, commands.BucketType.user)
    async def save(self, ctx: commands.Context, *, album: Optional[str] = None) -> None:
        if album:
            await self._save_typed(ctx, clean_query(album, "album name"))
            return
        music = require_album(ctx.author)
        assert music.album is not None
        added = await self.bot.wishlist.add(
            ctx.author.id, music.artist, music.album, artists=music.artist_names, cover=music.cover_url,
            spotify=music.track_url,
        )
        await ctx.send(embed=await self._saved(ctx, music.album, music.artist_names, music.cover_url, added))

    async def _save_typed(self, ctx: commands.Context, typed: str) -> None:
        """Save something typed by hand, checking the spelling first."""
        names = split_album(typed)
        if names is None:
            known = self.bot.catalog.by_title(typed)
            if len(known) != 1:
                raise InvalidInput("Include the artist, like `.ry save Slowdive - Souvlaki`.")
            names = known[0].artist, known[0].title
        artist, title = names

        async with ctx.typing():
            try:
                options = await self.bot.musicbrainz.suggest_albums(artist, title)
            except ServiceError:
                options = []  # save it as typed
        prompt: Optional[discord.Message] = None
        chosen: Optional[AlbumMatch] = None
        if options and self._obvious(options, artist, title):
            chosen = options[0][0]
        elif options:
            view = Choose(
                ctx.author.id,
                [
                    *((match.title, " · ".join(filter(None, (match.artists, str(match.year or ""), match.kind)))) for match, _ in options),
                    (f"Save “{title}” as typed", f"By {artist}"),
                ],
                "Choose an album",
            )
            prompt = await ctx.send(embed=embeds.message("Which album did you mean?", f"You typed **{safe(typed)}**."), view=view)
            await view.wait()
            if view.choice is None:
                await prompt.edit(embed=embeds.message("Nothing was saved", "No album was chosen in time."), view=None)
                return
            chosen = options[view.choice][0] if view.choice < len(options) else None

        cover = None
        if chosen is not None:
            artist, title = chosen.artists, chosen.title
            cover = await self.bot.covers.of(chosen.id)
        added = await self.bot.wishlist.add(ctx.author.id, chosen.artist.name if chosen else artist, title, artists=artist, cover=cover)
        embed = await self._saved(ctx, title, artist, cover, added)
        if prompt is not None:
            await prompt.edit(embed=embed, view=None)
        else:
            await ctx.send(embed=embed)

    @staticmethod
    def _obvious(options: list[tuple[AlbumMatch, float]], artist: str, title: str) -> bool:
        """True when the best suggestion is what was typed, and nothing else is."""
        def same(match: AlbumMatch) -> bool:
            return similarity(strip_edition(match.title), strip_edition(title)) == 1 and (
                similarity(match.artist.name, artist) == 1 or similarity(match.artists, artist) == 1
            )
        exact = [match for match, _ in options if same(match)]
        albums = [match for match in exact if match.kind == "Album"]
        return bool(exact) and options[0][0] in exact and (len(exact) == 1 or len(albums) == 1)

    @commands.command(
        aliases=["wl"], usage="[@user]", help="See your saved albums, or someone else's",
        extras={"examples": ["", "@friend"], "details": "You can see someone else's if they've run `.ry privacy wishlist public`."},
    )
    @commands.cooldown(*config.QUICK, commands.BucketType.user)
    async def wishlist(self, ctx: commands.Context, *, target: Optional[str] = None) -> None:
        owner = await commands.MemberConverter().convert(ctx, target.strip()) if target else ctx.author
        mine = owner == ctx.author
        if not mine and not (await self.bot.db.user_settings(owner.id))["public_wishlist"]:
            raise Private(f"**{safe(owner.display_name)}** hasn't made their wishlist public.")
        rows = await self.bot.db.wishlist(owner.id)
        if not rows:
            raise NotFound(
                "Your wishlist is empty. Play something on Spotify and use `.ry save`." if mine
                else f"**{safe(owner.display_name)}**'s wishlist is empty."
            )

        pages = []
        for group in chunks(list(enumerate(rows, start=1)), config.LIST_PER_PAGE):
            blocks = []
            for number, row in group:
                link = await self.bot.rym.saved_album(main_artist(row), row["album"], cover=row["cover_url"])
                link = link or rym.album_search(main_artist(row), row["album"])
                listen = row["spotify_url"] or spotify.search_url(row["artist"], row["album"])
                blocks.append(
                    f"`#{number}` **{linked(row['album'], link.url)}**\n{safe(row['artist'], 80)} · [Spotify]({listen})"
                )
            cover = next((row["cover_url"] for _, row in group if row["cover_url"]), None)
            pages.append(
                embeds.base(
                    "Wishlist", "\n\n".join(blocks), heading=owner.display_name, member=owner, thumbnail=cover,
                    colour=await self.bot.colours.of(cover), footer=f"{count(len(rows), 'album')} · Titles open RYM",
                )
            )
        await Pages.of(ctx.author.id, pages).start(ctx)

    @commands.command(aliases=["pick"], help="Pick something from your wishlist")
    @commands.cooldown(*config.QUICK, commands.BucketType.user)
    async def shuffle(self, ctx: commands.Context) -> None:
        last: list[int] = []

        async def card() -> Card:
            rows = await self.bot.db.wishlist(ctx.author.id)
            if not rows:
                raise NotFound("Your wishlist is empty. Play something on Spotify and use `.ry save`.")
            row = random.choice([row for row in rows if row["id"] not in last] or rows)
            last[:] = [*last, row["id"]][-min(20, len(rows) - 1):] if len(rows) > 1 else []
            link = await self.bot.rym.album(main_artist(row), row["album"], cover=row["cover_url"])
            embed = embeds.base(
                safe(row["album"]),
                embeds.lines(
                    f"**{safe(row['artist'])}**", f"Saved <t:{row['saved_at']}:R>", "" if not link.exact else None,
                    embeds.unconfirmed(link),
                ),
                url=link.url, heading="From your wishlist", member=ctx.author,
                colour=await self.bot.colours.of(row["cover_url"]),
            )
            if row["cover_url"]:
                embed.set_image(url=row["cover_url"])
            listen = row["spotify_url"] or spotify.search_url(row["artist"], row["album"])
            return embed, AlbumView(
                ctx.author.id, another=card, another_label="Shuffle again", buttons=[*link.buttons, ("Open on Spotify", listen)]
            )

        async with ctx.typing():
            embed, view = await card()
        view.message = await ctx.send(embed=embed, view=view)

    @commands.command(
        aliases=["remove"], usage="<album or #number>", help="Remove an album from your wishlist",
        extras={"examples": ["Souvlaki", "#3"]},
    )
    @commands.cooldown(*config.QUICK, commands.BucketType.user)
    async def unsave(self, ctx: commands.Context, *, album: str) -> None:
        query = clean_query(album, "album name")
        rows = await self.bot.db.wishlist(ctx.author.id)
        if not rows:
            raise NotFound("Your wishlist is already empty.")

        matches = self._find_saved(rows, query)
        if not matches:
            close = max(rows, key=lambda row: similarity(row["album"], query))
            hint = f" Did you mean **{safe(close['album'])}**?" if similarity(close["album"], query) > 0.6 else " Use `.ry wishlist` to see what is."
            raise NotFound(f"**{safe(query)}** isn't on your wishlist.{hint}")
        prompt: Optional[discord.Message] = None
        row = matches[0][1]
        if len(matches) > 1:
            shown = matches[:25]  # the most a Discord menu can hold
            view = Choose(ctx.author.id, [(row["album"], row["artist"]) for _, row in shown], "Choose an album to remove")
            prompt = await ctx.send(embed=embeds.message("Which one?", f"{count(len(matches), 'saved album')} match."), view=view)
            await view.wait()
            if view.choice is None:
                await prompt.edit(embed=embeds.message("Nothing was removed", "No album was chosen in time."), view=None)
                return
            row = shown[view.choice][1]

        await self.bot.db.remove_album(ctx.author.id, row["id"])
        embed = embeds.base(
            safe(row["album"]), f"**{safe(row['artist'])}**", heading="Removed from your wishlist", member=ctx.author,
            thumbnail=row["cover_url"], colour=await self.bot.colours.of(row["cover_url"]),
        )
        if prompt is not None:
            await prompt.edit(embed=embed, view=None)
        else:
            await ctx.send(embed=embed)

    @staticmethod
    def _find_saved(rows: list[Row], query: str) -> list[tuple[int, Row]]:
        """Exact names first, then "#3", then part of a name."""
        numbered = list(enumerate(rows, start=1))
        wanted = normalise(query)
        base = normalise(strip_edition(query))

        def titles(row: Row) -> set[str]:
            return {normalise(row["album"]), normalise(f"{row['artist']} - {row['album']}")}

        exact = [pair for pair in numbered if wanted in titles(pair[1])]
        if exact:
            return exact
        if query.startswith("#"):
            return [pair for pair in numbered if query[1:].strip() == str(pair[0])]
        same = [pair for pair in numbered if base == normalise(strip_edition(pair[1]["album"]))]
        return same or [pair for pair in numbered if any(wanted in title for title in titles(pair[1]))]


async def setup(bot: RyBot) -> None:
    await add_ry_cog(bot, Wishlist(bot))
