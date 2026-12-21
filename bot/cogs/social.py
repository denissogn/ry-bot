"""Social: recommend, quiz, battle"""

import asyncio
import io
import logging
import random
import time
from typing import Optional

import discord
from discord.ext import commands, tasks

import config
from bot.client import RyBot
from bot.errors import InvalidInput, NotFound, ServiceError
from bot.group import add_ry_cog
from bot.services import rym
from bot.services.catalog import Album
from bot.services.spotify import require_album
from bot.ui import embeds
from bot.ui.battle import EndButton, VoteButton, battle_view, render
from bot.ui.cards import playing_card
from bot.ui.quiz import PlayAgain, QuizView
from bot.utils import filters
from bot.utils.filters import Filters
from bot.utils.text import clean_query, normalise, safe, split_album

log = logging.getLogger("ry.social")


class Social(commands.Cog):
    def __init__(self, bot: RyBot) -> None:
        self.bot = bot
        self._quizzes: set[int] = set()  # channels with a round in progress

    async def cog_load(self) -> None:
        self.bot.add_dynamic_items(VoteButton, EndButton)
        self.finish_battles.start()

    async def cog_unload(self) -> None:
        self.finish_battles.cancel()

    # ---- Recommend ---------------------------------------------------------
    @commands.command(aliases=["share"], usage="@user", help="Share your current album with someone", extras={"examples": ["@friend"]})
    @commands.cooldown(*config.SLOW, commands.BucketType.user)
    async def recommend(self, ctx: commands.Context, *, member: discord.Member) -> None:
        if member == ctx.author:
            raise InvalidInput("Choose someone other than yourself.")
        if member.bot:
            raise InvalidInput("Bots can't listen to music. Choose a person instead.")
        music = require_album(ctx.author)
        async with ctx.typing():
            embed, view = await playing_card(self.bot, ctx.author, music, ctx.author.id)
        embed.set_author(name=f"Recommended by {ctx.author.display_name}"[:256], icon_url=ctx.author.display_avatar.url)
        view.message = await ctx.send(
            f"{member.mention}, {safe(ctx.author.display_name)} thinks you should hear this.",
            embed=embed, view=view, allowed_mentions=discord.AllowedMentions(users=[member]),
        )

    # ---- Quiz --------------------------------------------------------------
    @commands.command(
        usage="[genre] [year or decade]", help="Guess the album from its cover",
        extras={
            "examples": ["", "hip hop", "1990s"],
            "details": "Everyone in the channel gets one guess. Only the person who started it can skip or play again.",
        },
    )
    @commands.cooldown(*config.SLOW, commands.BucketType.user)
    @commands.bot_has_permissions(attach_files=True)
    async def quiz(self, ctx: commands.Context, *, options: Optional[str] = None) -> None:
        wanted = filters.parse(options)
        pool = self._quiz_pool(wanted)
        await self._quiz_round(ctx, wanted, pool, [])

    def _quiz_pool(self, wanted: Filters) -> list[Album]:
        """Well-known albums only: guessing an obscure cover isn't much fun."""
        pool = self.bot.catalog.matching(wanted, obscure=False)
        if wanted.genre and not pool:
            corrected = self.bot.catalog.closest_genre(wanted.genre)
            if corrected:
                pool = self.bot.catalog.matching(Filters(corrected, wanted.start, wanted.end), obscure=False)
        if len({album.artist for album in pool}) < 2:
            raise NotFound(f"There aren't enough albums for a **{safe(str(wanted))}** quiz. Try a broader genre or a decade.")
        return pool

    async def _quiz_round(self, ctx: commands.Context, wanted: Filters, pool: list[Album], used: list[str]) -> None:
        """Play one round, with at most one at a time in each channel."""
        if ctx.channel.id in self._quizzes:
            raise InvalidInput("There's already a quiz going in this channel. Finish that one first.")
        self._quizzes.add(ctx.channel.id)
        try:
            await self._play_quiz(ctx, wanted, pool, used)
        finally:
            self._quizzes.discard(ctx.channel.id)

    async def _play_quiz(self, ctx: commands.Context, wanted: Filters, pool: list[Album], used: list[str]) -> None:
        async with ctx.typing():
            answer, picture = await self._quiz_cover(pool, used)
        options = [answer, *self.bot.catalog.decoys(answer)]
        random.shuffle(options)
        view = QuizView(ctx.author.id, answer, options)

        ends = int(time.time()) + config.QUIZ_TIMEOUT
        embed = embeds.base(
            "Which album is this?", f"One guess each. Time's up <t:{ends}:R>.", heading=f"Cover quiz · {wanted}" if wanted else "Cover quiz"
        )
        embed.set_image(url="attachment://cover.jpg")
        # The picture is uploaded rather than linked, so its address can't give the answer away.
        message = await ctx.send(embed=embed, view=view, file=discord.File(io.BytesIO(picture), "cover.jpg"))
        try:
            # A fixed time limit. Discord's own would restart with every guess.
            await asyncio.wait_for(view.wait(), config.QUIZ_TIMEOUT)
        except asyncio.TimeoutError:
            view.stop()

        view.reveal()
        link = await self.bot.rym.saved_album(answer.artist, answer.title) or rym.album_search(answer.artist, answer.title)
        embed.title, embed.url = safe(answer.title), link.url
        if view.winner:
            result = f"{safe(view.winner.display_name)} got it."
        else:
            result = "Skipped." if view.skipped else "Time's up. Nobody got it."
        embed.description = f"**{safe(answer.artist)}**\n{answer.year}\n\n{result}"
        after = PlayAgain(ctx.author.id, view, lambda: self._quiz_round(ctx, wanted, pool, used))
        after.message = message
        try:
            await message.edit(embed=embed, view=after)
        except discord.NotFound:
            pass  # the question was deleted

    async def _quiz_cover(self, pool: list[Album], used: list[str]) -> tuple[Album, bytes]:
        """An album whose cover is really available, and the picture itself."""
        for _ in range(5):
            fresh = [album for album in pool if album.key not in used]
            if not fresh:
                used.clear()
                fresh = pool
            album = random.choice(fresh)
            used.append(album.key)
            url = await self.bot.covers.find(album.artist, album.title, album.year)
            if url:
                try:
                    return album, await self.bot.covers.download(url)
                except ServiceError:
                    continue
        raise ServiceError("The album cover service")

    # ---- Battle ------------------------------------------------------------
    @commands.command(
        aliases=["vs"], usage="<album 1> | <album 2>", help="Start a vote between two albums",
        extras={
            "examples": ["Slowdive - Souvlaki | Ride - Nowhere"],
            "details": "Runs for 24 hours. Including the artist finds the right covers. "
            "Only the person who started it, or a moderator, can end it early.",
        },
    )
    @commands.cooldown(*config.SLOW, commands.BucketType.user)
    async def battle(self, ctx: commands.Context, *, albums: str) -> None:
        names = albums.split("|")
        if len(names) != 2:
            raise InvalidInput("Put one `|` between two albums, like `.ry battle Souvlaki | Loveless`.")
        first, second = (clean_query(name, "album name") for name in names)
        if normalise(first) == normalise(second):
            raise InvalidInput("Choose two different albums.")

        async with ctx.typing():
            name_1, url_1, cover_1 = await self._battle_details(first)
            name_2, url_2, cover_2 = await self._battle_details(second)
        if normalise(name_1) == normalise(name_2):
            raise InvalidInput(f"Both of those look like **{safe(name_1)}**. Choose two different albums.")
        battle_id = await self.bot.db.create_battle(
            ctx.channel.id, ctx.author.display_name, ctx.author.id, (name_1, name_2), (url_1, url_2),
            (cover_1, cover_2), int(time.time()) + config.BATTLE_DURATION,
        )
        battle = await self.bot.db.battle(battle_id)
        assert battle is not None
        try:
            message = await ctx.send(embeds=await render(self.bot, battle, finished=False), view=battle_view(battle))
        except discord.HTTPException:
            await self.bot.db.delete_battle(battle_id)
            raise
        await self.bot.db.set_battle_message(battle_id, message.id)

    async def _battle_details(self, typed: str) -> tuple[str, str, Optional[str]]:
        """The name, RYM link and cover for what someone typed.

        An artist is needed to be sure which album is meant: either typed as
        "Artist - Album", or known because the album is in the local list.
        """
        names, year = split_album(typed), None
        if names is None:
            known = self.bot.catalog.by_title(typed)
            if len(known) != 1:
                return typed, rym.search_url(typed, "album"), None
            names, year = (known[0].artist, known[0].title), known[0].year
        else:
            try:  # fix small spelling slips
                options = await self.bot.musicbrainz.suggest_albums(*names)
            except ServiceError:
                options = []
            if options and options[0][1] >= 0.85:
                best = options[0][0]
                link = await self.bot.rym.album(best.artist.name, best.title, year=best.year)
                return f"{best.artists} - {best.title}", link.url, await self.bot.covers.of(best.id)
        artist, title = names
        cover = await self.bot.covers.find(artist, title, year)
        return f"{artist} - {title}", (await self.bot.rym.album(artist, title, year=year)).url, cover

    @tasks.loop(seconds=30)
    async def finish_battles(self) -> None:
        """Post results for battles that have ended, even while the bot was off."""
        try:
            await self._post_results()
        except Exception:
            log.exception("The battle timer hit a problem and will try again shortly")

    async def _post_results(self) -> None:
        for battle in await self.bot.db.finished_battles():
            try:
                if battle["message_id"]:
                    channel = self.bot.get_partial_messageable(battle["channel_id"])
                    await channel.get_partial_message(battle["message_id"]).edit(
                        embeds=await render(self.bot, battle, finished=True), view=None
                    )
            except (discord.NotFound, discord.Forbidden):
                pass  # the message or channel is gone, so there's nothing to update
            except discord.HTTPException as error:
                log.warning("Couldn't finish battle %d yet: %s", battle["id"], error)
                continue
            await self.bot.db.close_battle(battle["id"])

    @finish_battles.before_loop
    async def _wait_for_connection(self) -> None:
        await self.bot.wait_until_ready()


async def setup(bot: RyBot) -> None:
    await add_ry_cog(bot, Social(bot))
