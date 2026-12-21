"""Turns anything that goes wrong in a command into a clear message."""

import logging
import math
from typing import Optional

import discord
from discord.ext import commands

from bot.client import RyBot
from bot.errors import InvalidInput, RyError
from bot.ui import embeds
from bot.utils.text import safe

log = logging.getLogger("ry.errors")


def _usage(command: Optional[commands.Command]) -> str:
    if command is None:
        return "See `.ry help` for every command."
    text = f"Use it like this: `.{command.qualified_name} {command.usage or ''}".rstrip() + "`"
    example = next((text for text in command.extras.get("examples", ()) if text), None)
    return f"{text}\nFor example: `.{command.qualified_name} {example}`" if example else text


def _permissions(names: list[str]) -> str:
    return ", ".join(f"**{name.replace('_', ' ').title()}**" for name in names)


def explain(ctx: commands.Context, error: Exception) -> Optional[tuple[str, str]]:
    """A title and message for a known problem, or None for a bug."""
    if isinstance(error, RyError):
        return error.title, str(error)
    if isinstance(error, commands.NoPrivateMessage):
        return "Servers only", "I can only see Spotify activity in a server, so use this command there."
    if isinstance(error, commands.MissingRequiredArgument):
        return "Something's missing", _usage(ctx.command)
    if isinstance(error, commands.MemberNotFound):
        return "Member not found", f"I can't find **{safe(error.argument, 60)}** in this server. Try mentioning them with @."
    if isinstance(error, commands.ChannelNotFound):
        return "Channel not found", f"I can't find **{safe(error.argument, 60)}**. Choose a text channel, like `#music`."
    if isinstance(error, commands.MissingPermissions):
        return "Not allowed", f"You need the {_permissions(error.missing_permissions)} permission to do that."
    if isinstance(error, commands.UserInputError):
        return "Check that command", _usage(ctx.command)
    if isinstance(error, commands.CommandOnCooldown):
        seconds = math.ceil(error.retry_after)
        return "Slow down a little", f"Try again in {seconds} second{'' if seconds == 1 else 's'}."
    if isinstance(error, commands.MaxConcurrencyReached):
        return "Already running", "Wait for the one that's already running to finish."
    if isinstance(error, commands.BotMissingPermissions):
        return "Missing permission", f"I need the {_permissions(error.missing_permissions)} permission in this channel."
    if isinstance(error, discord.Forbidden):
        return "Missing permission", "Discord didn't let me do that. Check my permissions in this channel."
    if isinstance(error, discord.HTTPException):
        log.warning("Discord refused a request: %s", error)
        return "Discord had a problem", "That didn't go through. Please try again in a moment."
    return None


class Errors(commands.Cog):
    def __init__(self, bot: RyBot) -> None:
        self.bot = bot

    @commands.Cog.listener()
    async def on_command_error(self, ctx: commands.Context, error: commands.CommandError) -> None:
        if isinstance(error, commands.CommandNotFound):
            return  # some other word starting with ".", so not for this bot
        problem = error.original if isinstance(error, commands.CommandInvokeError) else error

        known = explain(ctx, problem)
        if known is None:
            log.error("Bug in .%s", ctx.command, exc_info=problem)
            known = "Something went wrong", "That's a problem on my side. The details are in the bot's terminal."
        title, message = known
        if ctx.command and isinstance(problem, (InvalidInput, commands.UserInputError)):
            ctx.command.reset_cooldown(ctx)  # a typo shouldn't use up a turn
        try:
            if ctx.guild is None or ctx.bot_permissions.embed_links:
                await ctx.send(embed=embeds.message(title, message))
            else:
                await ctx.send(f"**{title}**\n{message}")
        except discord.HTTPException:
            log.warning("Couldn't reply in channel %s. Does the bot have Send Messages there?", ctx.channel.id)


async def setup(bot: RyBot) -> None:
    await bot.add_cog(Errors(bot))
