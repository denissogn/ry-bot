"""Utility: help, ping, info"""

import difflib
import math
import platform
import time
from typing import Any, Optional

import discord
from discord.ext import commands

import config
from bot.client import RyBot
from bot.errors import NotFound
from bot.group import add_ry_cog
from bot.ui import embeds
from bot.ui.views import BaseView
from bot.utils.text import safe

CATEGORY_NOTES = {
    "Spotify": "What people are playing",
    "Album": "About the current album",
    "Discovery": "Find something new",
    "History": "Your own listening, if you turn it on",
    "Wishlist": "Albums to come back to",
    "Social": "With other people",
    "Server": "For administrators",
    "Utility": "About the bot",
}


class CategoryMenu(discord.ui.Select["HelpView"]):
    def __init__(self, names: list[str]) -> None:
        super().__init__(
            placeholder="Choose a category",
            options=[
                discord.SelectOption(label="Overview", description="Every command"),
                *(discord.SelectOption(label=name, description=CATEGORY_NOTES.get(name)) for name in names),
            ],
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        assert self.view is not None
        for option in self.options:
            option.default = option.label == self.values[0]
        await interaction.response.edit_message(embed=self.view.pages[self.values[0]], view=self.view)


class HelpView(BaseView):
    def __init__(self, owner_id: int, pages: dict[str, discord.Embed]) -> None:
        super().__init__(owner_id)
        self.pages = pages
        self.add_item(CategoryMenu([name for name in pages if name != "Overview"]))


def written(command: commands.Command[Any, Any, Any], arguments: Optional[str] = None) -> str:
    """How a command is typed: `.ry rec shoegaze`"""
    name = "ry" if command.name == "ry" else f"ry {command.name}"
    return f"`.{' '.join(part for part in (name, arguments) if part)}`"


class Utility(commands.Cog):
    def __init__(self, bot: RyBot) -> None:
        self.bot = bot

    @property
    def _group(self) -> commands.Group[Any, Any, Any]:
        ry = self.bot.get_command("ry")
        assert isinstance(ry, commands.Group)
        return ry

    def _categories(self) -> dict[str, list[commands.Command[Any, Any, Any]]]:
        """The menu is built from the commands themselves, so it's never out of date."""
        result = {}
        for name, cog in self.bot.cogs.items():
            # Commands have no fixed order, so sort by where each one appears in its file.
            found = sorted(
                (command for command in self._group.commands if command.cog is cog),
                key=lambda command: command.callback.__code__.co_firstlineno,
            )
            if name == "Spotify":
                found.insert(0, self._group)
            if found:
                result[name] = found
        return result

    @commands.command(
        name="help", aliases=["h", "commands"], usage="[command]", help="Show every command, or explain one",
        extras={"examples": ["", "collage"]},
    )
    @commands.cooldown(*config.QUICK, commands.BucketType.user)
    async def show_help(self, ctx: commands.Context, *, name: Optional[str] = None) -> None:
        if name:
            await ctx.send(embed=self._explain(name))
            return
        categories = self._categories()
        overview = embeds.base(
            "Commands", "Spotify listening, music discovery and Rate Your Music.\nMore about one: `.ry help collage`",
            footer="Every command also works as a slash command: /ry" if self.bot.settings.slash_commands else None,
        )
        pages = {"Overview": overview}
        for category, found in categories.items():
            overview.add_field(
                name=category, value=" ".join(written(c).replace(".ry ", "") for c in found), inline=False
            )
            pages[category] = embeds.base(
                category,
                "\n\n".join(f"{written(c, c.usage)}\n{c.help}" for c in found),
                footer="[ ] can be left out. < > is needed. Don't type the brackets.",
            )
        view = HelpView(ctx.author.id, pages)
        view.message = await ctx.send(embed=overview, view=view)

    def _explain(self, name: str) -> discord.Embed:
        name = name.lower().strip().lstrip(".").removeprefix("ry").strip()
        command = self._group.get_command(name) if name else self._group
        if command is None:
            words = [word for c in self._group.commands for word in (c.name, *c.aliases)]
            close = difflib.get_close_matches(name, words, n=1)
            hint = f" Did you mean `.ry help {close[0]}`?" if close else " See `.ry help`."
            raise NotFound(f"There's no command called **{safe(name, 40)}**.{hint}")
        embed = embeds.base(
            written(command).strip("`"), embeds.lines(command.help, "", command.extras.get("details")), heading="Help"
        )
        embed.add_field(name="How to type it", value=written(command, command.usage), inline=False)
        examples = command.extras.get("examples")
        if examples:
            embed.add_field(name="Examples", value="\n".join(written(command, text) for text in examples), inline=False)
        if command.aliases:
            embed.add_field(name="Short names", value=" ".join(f"`{alias}`" for alias in command.aliases), inline=False)
        return embed

    @commands.command(help="Check the bot's response time")
    @commands.cooldown(*config.QUICK, commands.BucketType.user)
    async def ping(self, ctx: commands.Context) -> None:
        started = time.perf_counter()
        message = await ctx.send(embed=embeds.message("Ping", "Measuring..."))
        reply = (time.perf_counter() - started) * 1000
        latency = self.bot.latency
        gateway = f"{latency * 1000:.0f} ms" if math.isfinite(latency) else "not measured yet"
        await message.edit(embed=embeds.message("Ping", f"Connection **{gateway}**\nReply **{reply:.0f} ms**"))

    @commands.command(aliases=["about"], help="About this bot")
    @commands.cooldown(*config.QUICK, commands.BucketType.user)
    async def info(self, ctx: commands.Context) -> None:
        embed = embeds.base(
            "About this bot",
            "Shows what your server is playing on Spotify, links it to Rate Your Music and helps you find more. "
            "It isn't affiliated with either.",
            thumbnail=self.bot.user.display_avatar.url if self.bot.user else None,
            footer=f"Version {config.VERSION} · Python {platform.python_version()} · discord.py {discord.__version__}",
        )
        embed.add_field(name="Servers", value=str(len(self.bot.guilds)))
        embed.add_field(name="Online since", value=discord.utils.format_dt(self.bot.started_at, "R"))
        embed.add_field(name="Album list", value=f"{len(self.bot.catalog)} albums")
        embed.add_field(
            name="Where information comes from",
            value="[MusicBrainz](https://musicbrainz.org): dates, genres, labels, tracklists, credits\n"
            "[ListenBrainz](https://listenbrainz.org): similar artists\n"
            "[Cover Art Archive](https://coverartarchive.org): artwork\n"
            f"[Wikidata](https://www.wikidata.org): RYM addresses{'' if self.bot.wikidata.enabled else ' (off, CONTACT is empty)'}\n"
            "Rate Your Music: links only. Nothing is read from it.",
            inline=False,
        )
        await ctx.send(embed=embed)


async def setup(bot: RyBot) -> None:
    await add_ry_cog(bot, Utility(bot))
