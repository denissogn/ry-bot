"""Server: dailychannel, for administrators"""

import logging
from datetime import datetime
from typing import TYPE_CHECKING, Optional, cast

import discord
from discord.ext import commands, tasks

import config
from bot.client import RyBot
from bot.errors import InvalidInput
from bot.group import add_ry_cog
from bot.ui import embeds

if TYPE_CHECKING:
    from bot.cogs.discovery import Discovery

log = logging.getLogger("ry.server")


class Server(commands.Cog):
    def __init__(self, bot: RyBot) -> None:
        self.bot = bot

    async def cog_load(self) -> None:
        self.post_daily.start()

    async def cog_unload(self) -> None:
        self.post_daily.cancel()

    @commands.command(
        usage="[#channel or off]", help="Post the album of the day in a channel",
        extras={"examples": ["#music", "off"], "details": "For server administrators. On its own, it shows the current setting."},
    )
    @commands.has_permissions(administrator=True)
    @commands.cooldown(*config.QUICK, commands.BucketType.user)
    async def dailychannel(self, ctx: commands.Context, *, target: Optional[str] = None) -> None:
        at = f"{self.bot.settings.daily_time:%H:%M} ({self.bot.settings.timezone.key})"
        if target is None:
            current = await self.bot.db.daily_channel(ctx.guild.id)
            text = f"It's posted in <#{current}> at {at}." if current else "It isn't being posted. Choose a channel with `.ry dailychannel #channel`."
            await ctx.send(embed=embeds.message("Album of the day", text))
            return
        if target.strip().lower() == "off":
            await self.bot.db.set_daily_channel(ctx.guild.id, None, None)
            await ctx.send(embed=embeds.message("Daily posts are off", "`.ry aotd` still works."))
            return

        channel = await commands.TextChannelConverter().convert(ctx, target.strip())
        allowed = channel.permissions_for(ctx.guild.me)
        if not (allowed.view_channel and allowed.send_messages and allowed.embed_links):
            raise InvalidInput(f"I need **View Channel**, **Send Messages** and **Embed Links** in {channel.mention} first.")
        now = datetime.now(self.bot.settings.timezone)
        started = now.time() >= self.bot.settings.daily_time
        # If today's time has already passed, begin tomorrow instead of posting at once.
        await self.bot.db.set_daily_channel(ctx.guild.id, channel.id, now.date().isoformat() if started else None)
        await ctx.send(
            embed=embeds.message(
                "Daily posts are on", f"The album of the day will appear in {channel.mention} at {at}, starting {'tomorrow' if started else 'today'}."
            )
        )

    @tasks.loop(minutes=1)
    async def post_daily(self) -> None:
        now = datetime.now(self.bot.settings.timezone)
        if now.time() < self.bot.settings.daily_time:
            return
        try:
            await self._post(now.date().isoformat())
        except Exception:
            log.exception("The daily post hit a problem and will try again in a minute")

    async def _post(self, day: str) -> None:
        discovery = cast("Discovery", self.bot.get_cog("Discovery"))
        for row in await self.bot.db.daily_due(day):
            channel = self.bot.get_channel(row["daily_channel"])
            if channel is None and self.bot.get_guild(row["guild_id"]) is None:
                continue  # that server is unavailable right now, so try again later
            if isinstance(channel, discord.abc.Messageable):
                embed, view = await discovery.daily_card()
                try:
                    view.message = await channel.send(embed=embed, view=view)
                except discord.Forbidden:
                    log.warning("No permission to post the album of the day in channel %d", row["daily_channel"])
                except discord.HTTPException as error:
                    log.warning("Couldn't post the album of the day yet: %s", error)
                    continue
            else:
                log.warning("The daily channel in server %d is gone, so daily posts are off there", row["guild_id"])
                await self.bot.db.set_daily_channel(row["guild_id"], None, None)
            await self.bot.db.daily_posted(row["guild_id"], day)

    @post_daily.before_loop
    async def _wait_for_connection(self) -> None:
        await self.bot.wait_until_ready()


async def setup(bot: RyBot) -> None:
    await add_ry_cog(bot, Server(bot))
