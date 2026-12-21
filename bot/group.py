"""Keeps every command under .ry, even though they live in several files."""

from typing import TYPE_CHECKING

from discord.ext import commands

if TYPE_CHECKING:
    from bot.client import RyBot


async def add_ry_cog(bot: "RyBot", cog: commands.Cog) -> None:
    """Load a cog and move its commands into the .ry group.

    A plain @commands.command() would become ".search". This turns it into
    ".ry search". It runs before the bot connects, so ".search" never exists.
    """
    await bot.add_cog(cog)
    ry = bot.get_command("ry")
    assert isinstance(ry, commands.Group), "bot.cogs.spotify must load first"
    for command in cog.get_commands():
        bot.remove_command(command.name)
        ry.add_command(command)
