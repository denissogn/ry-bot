"""History: tracking, recent, history, topartists, topalbums, collage, privacy, deletehistory"""

import io
import logging
import time
from dataclasses import dataclass
from typing import Optional

import discord
from discord.ext import commands, tasks

import config
from bot.client import RyBot
from bot.errors import InvalidInput, NotFound, Private
from bot.group import add_ry_cog
from bot.services import rym
from bot.services.collage import Tile, make_collage
from bot.services.spotify import NowPlaying, now_playing
from bot.ui import embeds
from bot.ui.details import linked
from bot.ui.views import Confirm, Pages, chunks, deliver
from bot.utils.filters import Span, span
from bot.utils.text import count, safe

log = logging.getLogger("ry.history")

INCOMPLETE = "Only counts songs played while the bot was online and could see your Spotify status."
PERIOD_HELP = "[7d, 30d, 90d or all] [@user]"
PERIOD_DETAILS = (
    "Your history is private, so typed commands reply in your direct messages and slash commands reply invisibly. "
    "Change that with `.ry privacy history public`. You can only see other people's if they've made it public."
)


@dataclass(frozen=True)
class Request:
    """Whose history to show, for how long, and who may see the reply."""

    owner: discord.Member
    period: Span
    private: bool
    rest: list[str]


class History(commands.Cog):
    def __init__(self, bot: RyBot) -> None:
        self.bot = bot

    async def cog_load(self) -> None:
        self.save_plays.start()

    async def cog_unload(self) -> None:
        self.save_plays.cancel()

    # ---- Following along ---------------------------------------------------
    def _current(self, user_id: int) -> Optional[NowPlaying]:
        """What someone shows as playing in any server they share with the bot.

        They may hide activity in one server and show it in another. Checking
        all of them stops that looking like constant pausing.
        """
        for guild in self.bot.guilds:
            member = guild.get_member(user_id)
            music = now_playing(member) if member else None
            if music is not None:
                return music
        return None

    @commands.Cog.listener()
    async def on_presence_update(self, _: discord.Member, after: discord.Member) -> None:
        # Anyone who hasn't opted in is ignored right here.
        if after.id in self.bot.history.enabled:
            music = now_playing(after) or self._current(after.id)
            await self.bot.history.observe(after.id, music, time.time())

    @commands.Cog.listener()
    async def on_ready(self) -> None:
        """Pick up songs that were already playing when the bot (re)connected."""
        for user_id in list(self.bot.history.enabled):
            await self.bot.history.observe(user_id, self._current(user_id), time.time())

    @tasks.loop(seconds=10)
    async def save_plays(self) -> None:
        try:
            await self.bot.history.tick(time.time())
        except Exception:
            log.exception("Couldn't save listening history just now")

    # ---- Settings ----------------------------------------------------------
    @commands.command(
        usage="<on or off>", help="Turn your listening history on or off",
        extras={
            "examples": ["on", "off"],
            "details": f"Off unless you turn it on. A song counts after {config.MIN_LISTEN_SECONDS} seconds of listening, "
            f"or half its length if that's shorter. {INCOMPLETE}",
        },
    )
    @commands.cooldown(*config.QUICK, commands.BucketType.user)
    async def tracking(self, ctx: commands.Context, state: Optional[str] = None) -> None:
        user_id = ctx.author.id
        state = (state or "").lower()
        if state == "on":
            if user_id in self.bot.history.enabled:
                await ctx.send(embed=embeds.message("Listening history is already on", "See it with `.ry recent`."))
                return
            await self.bot.history.turn_on(user_id)
            await self.bot.history.observe(user_id, self._current(user_id), time.time())
            await ctx.send(
                embed=embeds.message(
                    "Listening history is on",
                    f"From now on I'll keep a list of the songs you play on Spotify: the song, artist, album and time.\n\n"
                    f"- A song counts after {config.MIN_LISTEN_SECONDS} seconds, or half its length if that's shorter\n"
                    "- Only you can see it, unless you run `.ry privacy history public`\n"
                    "- Stop with `.ry tracking off`, and erase it with `.ry deletehistory`\n\n"
                    + embeds.small(INCOMPLETE),
                )
            )
        elif state == "off":
            was_on = user_id in self.bot.history.enabled
            await self.bot.history.turn_off(user_id)
            await ctx.send(
                embed=embeds.message(
                    "Listening history is off",
                    "Nothing new is being saved."
                    + (" What's already there is kept until you run `.ry deletehistory`." if was_on else ""),
                )
            )
        elif state == "":
            on = user_id in self.bot.history.enabled
            await ctx.send(
                embed=embeds.message(
                    f"Listening history is {'on' if on else 'off'}",
                    f"Turn it {'off' if on else 'on'} with `.ry tracking {'off' if on else 'on'}`.",
                )
            )
        else:
            raise InvalidInput("Use `.ry tracking on` or `.ry tracking off`.")

    @commands.command(
        usage="[history or wishlist] [public or private]", help="Choose who can see your history and wishlist",
        extras={"examples": ["", "history public", "wishlist private"]},
    )
    @commands.cooldown(*config.QUICK, commands.BucketType.user)
    async def privacy(self, ctx: commands.Context, what: Optional[str] = None, who: Optional[str] = None) -> None:
        if what is not None:
            what, who = what.lower(), (who or "").lower()
            if what not in ("history", "wishlist") or who not in ("public", "private"):
                raise InvalidInput("Use it like `.ry privacy history public` or `.ry privacy wishlist private`.")
            await self.bot.db.set_user_setting(ctx.author.id, f"public_{what}", who == "public")
        settings = await self.bot.db.user_settings(ctx.author.id)

        def state(public: bool) -> str:
            return "**Public.** Anyone here can look at it." if public else "**Private.** Only you can look it up."

        embed = embeds.message("Your privacy" if what is None else "Privacy updated")
        embed.add_field(name="Listening history", value=state(settings["public_history"]), inline=False)
        embed.add_field(name="Wishlist", value=state(settings["public_wishlist"]), inline=False)
        await ctx.send(embed=embed)

    @commands.command(aliases=["clearhistory"], help="Erase your listening history")
    @commands.cooldown(*config.QUICK, commands.BucketType.user)
    async def deletehistory(self, ctx: commands.Context) -> None:
        private = not (await self.bot.db.user_settings(ctx.author.id))["public_history"]
        total = await self.bot.db.play_count(ctx.author.id)
        if not total:
            raise NotFound("You don't have any listening history to delete.")
        view = Confirm(ctx.author.id, "Delete it all")
        message = await deliver(
            ctx, private=private, view=view,
            embed=embeds.message(
                "Delete your listening history?", f"This erases {count(total, 'play')} and can't be undone. Your wishlist isn't affected."
            ),
        )
        await view.wait()
        if view.confirmed:
            removed = await self.bot.history.forget(ctx.author.id)
            still_on = ctx.author.id in self.bot.history.enabled
            result = embeds.message(
                "History deleted",
                f"{count(removed, 'play')} erased."
                + (" Tracking is still on, so new plays will be saved. Stop with `.ry tracking off`." if still_on else ""),
            )
        else:
            result = embeds.message("Nothing was deleted", "Your listening history is unchanged.")
        if message is not None:
            await message.edit(embed=result, view=None)

    # ---- Looking at it -----------------------------------------------------
    async def _read(self, ctx: commands.Context, options: Optional[str], default: str) -> Request:
        """Understand "[period] [@user]" in any order, and check permission."""
        owner, period, rest = ctx.author, Span(default), []
        for word in (options or "").split():
            chosen = span(word)
            if chosen:
                period = chosen
            elif word.startswith("<@"):
                owner = await commands.MemberConverter().convert(ctx, word)
            else:
                rest.append(word.lower())
        public = (await self.bot.db.user_settings(owner.id))["public_history"]
        if owner != ctx.author and not public:
            raise Private(f"**{safe(owner.display_name)}** hasn't made their listening history public.")
        return Request(owner, period, private=not public, rest=rest)

    async def _simple(self, ctx: commands.Context, options: Optional[str], default: str) -> Request:
        request = await self._read(ctx, options, default)
        if request.rest:
            raise InvalidInput(f"I don't understand `{request.rest[0][:30].replace('`', '')}`. Use `7d`, `30d`, `90d` or `all`.")
        return request

    def _nothing(self, request: Request) -> NotFound:
        if request.owner.id not in self.bot.history.enabled:
            return NotFound("There's no listening history here. Start one with `.ry tracking on`.")
        return NotFound(f"Nothing recorded for {request.period.label} yet. {INCOMPLETE}")

    async def _colour(self, rows: list) -> tuple[Optional[str], int]:
        cover = next((row["cover_url"] for row in rows if row["cover_url"]), None)
        return cover, await self.bot.colours.of(cover)

    @commands.command(aliases=["rc"], usage=PERIOD_HELP, help="See recently played songs", extras={"examples": ["", "7d"], "details": PERIOD_DETAILS})
    @commands.cooldown(*config.QUICK, commands.BucketType.user)
    async def recent(self, ctx: commands.Context, *, options: Optional[str] = None) -> None:
        request = await self._simple(ctx, options, "all")
        rows = await self.bot.db.recent_plays(request.owner.id, request.period.since, config.RECENT_TOTAL)
        if not rows:
            raise self._nothing(request)
        pages = []
        for group in chunks(rows, config.LIST_PER_PAGE):
            cover, colour = await self._colour(list(group))
            pages.append(
                embeds.base(
                    "Recently played",
                    "\n\n".join(
                        f"**{linked(row['song'], row['spotify_url']) if row['spotify_url'] else safe(row['song'], 80)}**\n"
                        f"{safe(row['artists'], 80)} · <t:{row['played_at']}:R>"
                        for row in group
                    ),
                    heading=request.owner.display_name, member=request.owner, thumbnail=cover, colour=colour,
                    footer=INCOMPLETE,
                )
            )
        await Pages.of(ctx.author.id, pages).start(ctx, private=request.private)

    @commands.command(name="history", aliases=["recentalbums"], usage=PERIOD_HELP, help="See recently played albums", extras={"examples": ["", "30d"], "details": PERIOD_DETAILS})
    @commands.cooldown(*config.QUICK, commands.BucketType.user)
    async def show_history(self, ctx: commands.Context, *, options: Optional[str] = None) -> None:
        request = await self._simple(ctx, options, "all")
        rows = await self.bot.db.recent_albums(request.owner.id, request.period.since, config.RECENT_TOTAL)
        await self._albums(ctx, request, rows, "Recent albums", ranked=False)

    @commands.command(aliases=["tb"], usage=PERIOD_HELP, help="See your most played albums", extras={"examples": ["", "90d", "all"], "details": PERIOD_DETAILS})
    @commands.cooldown(*config.QUICK, commands.BucketType.user)
    async def topalbums(self, ctx: commands.Context, *, options: Optional[str] = None) -> None:
        request = await self._simple(ctx, options, "30d")
        rows = await self.bot.db.top_albums(request.owner.id, request.period.since, config.TOP_TOTAL)
        await self._albums(ctx, request, rows, f"Top albums · {request.period.label}", ranked=True)

    async def _albums(self, ctx: commands.Context, request: Request, rows: list, title: str, *, ranked: bool) -> None:
        if not rows:
            raise self._nothing(request)
        pages = []
        for group in chunks(list(enumerate(rows, start=1)), config.LIST_PER_PAGE):
            cover, colour = await self._colour([row for _, row in group])
            blocks = []
            for number, row in group:
                link = await self.bot.rym.saved_album(
                    row["artist"], row["album"], cover=row["cover_url"]
                ) or rym.album_search(row["artist"], row["album"])
                name = f"**{linked(row['album'], link.url)}**"
                blocks.append(
                    f"`{number:>2}` {name}\n{safe(row['artist'], 70)} · {count(row['plays'], 'play')}" if ranked
                    else f"{name}\n{safe(row['artist'], 70)} · <t:{row['last']}:R>"
                )
            pages.append(
                embeds.base(
                    title, "\n\n".join(blocks), heading=request.owner.display_name, member=request.owner,
                    thumbnail=cover, colour=colour, footer=INCOMPLETE,
                )
            )
        await Pages.of(ctx.author.id, pages).start(ctx, private=request.private)

    @commands.command(aliases=["ta"], usage=PERIOD_HELP, help="See your most played artists", extras={"examples": ["", "7d", "all"], "details": PERIOD_DETAILS})
    @commands.cooldown(*config.QUICK, commands.BucketType.user)
    async def topartists(self, ctx: commands.Context, *, options: Optional[str] = None) -> None:
        request = await self._simple(ctx, options, "30d")
        rows = await self.bot.db.top_artists(request.owner.id, request.period.since, config.TOP_TOTAL)
        if not rows:
            raise self._nothing(request)
        pages = []
        for group in chunks(list(enumerate(rows, start=1)), 10):
            cover, colour = await self._colour([row for _, row in group])
            pages.append(
                embeds.base(
                    f"Top artists · {request.period.label}",
                    "\n".join(
                        f"`{number:>2}` **{linked(row['artist'], rym.artist_search(row['artist']).search)}** · {count(row['plays'], 'play')}"
                        for number, row in group
                    ),
                    heading=request.owner.display_name, member=request.owner, thumbnail=cover, colour=colour,
                    footer=INCOMPLETE,
                )
            )
        await Pages.of(ctx.author.id, pages).start(ctx, private=request.private)

    @commands.command(
        usage="[3x3, 5x5 or 7x7] [7d, 30d, 90d or all] [captions]", help="Make a picture of your most played albums",
        extras={"examples": ["3x3", "5x5 90d", "7x7 all captions"], "details": PERIOD_DETAILS},
    )
    @commands.cooldown(*config.HEAVY, commands.BucketType.user)
    @commands.max_concurrency(1, commands.BucketType.user)
    @commands.bot_has_permissions(attach_files=True)
    async def collage(self, ctx: commands.Context, *, options: Optional[str] = None) -> None:
        request = await self._read(ctx, options, "30d")
        size, captions = "3x3", False
        for word in request.rest:
            if word in config.COLLAGE_SIZES:
                size = word
            elif word in ("captions", "caption", "names"):
                captions = True
            else:
                raise InvalidInput("Use it like `.ry collage 5x5 30d captions`. Sizes are 3x3, 5x5 and 7x7.")
        grid = config.COLLAGE_SIZES[size]
        rows = await self.bot.db.top_albums(request.owner.id, request.period.since, grid * grid)
        if not rows:
            raise self._nothing(request)

        async with ctx.typing():
            tiles = [Tile(row["album"], row["artist"], row["plays"], row["cover_url"]) for row in rows]
            picture = await make_collage(self.bot.covers, tiles, grid, captions)
            _, colour = await self._colour(rows)
        missing = grid * grid - len(rows)
        embed = embeds.base(
            f"{size} · {request.period.label}",
            embeds.small(f"{count(len(rows), 'album')} so far. {missing} more would fill the grid.") if missing else None,
            heading=request.owner.display_name, member=request.owner, colour=colour,
        )
        embed.set_image(url="attachment://collage.jpg")
        await deliver(ctx, private=request.private, embed=embed, file=discord.File(io.BytesIO(picture), "collage.jpg"))


async def setup(bot: RyBot) -> None:
    await add_ry_cog(bot, History(bot))
