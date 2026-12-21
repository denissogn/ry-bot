"""Slash commands: /ry ...

These contain no features of their own. Each one works out what the matching
typed command would look like, then runs that command. So "/ry discover rec
genre:shoegaze" does exactly what ".ry rec shoegaze" does, with the same checks,
cooldowns and error messages.

Discord allows 25 commands in a group, which is why they are sorted into
smaller groups here.
"""

import hashlib
import json
import logging
from typing import Literal, Optional

import discord
from discord import app_commands
from discord.ext import commands
from discord.ext.commands.view import StringView

from bot.client import RyBot
from bot.utils.text import normalise, shorten

log = logging.getLogger("ry.slash")

Interaction = discord.Interaction
Period = Literal["7d", "30d", "90d", "all"]


async def run(interaction: Interaction, name: str, *arguments: Optional[object]) -> None:
    """Run the typed command `.ry <name> <arguments>` for a slash command."""
    bot = interaction.client
    assert isinstance(bot, RyBot)
    group = bot.get_command("ry")
    assert isinstance(group, commands.Group)
    command = group.get_command(name) if name else group
    assert command is not None

    private = False
    if command.cog_name == "History":
        private = not (await bot.db.user_settings(interaction.user.id))["public_history"]
    await interaction.response.defer(ephemeral=private or name in ("privacy", "tracking", "help"))

    ctx = await commands.Context.from_interaction(interaction)
    # Discord leaves out what someone is playing here, so use the copy the bot
    # keeps up to date itself.
    member = interaction.guild.get_member(interaction.user.id) if interaction.guild else None
    if member is not None:
        ctx.message.author = member
    ctx.command = command
    ctx.view = StringView(" ".join(str(part) for part in arguments if part))
    try:
        if await bot.can_run(ctx, call_once=True):
            await command.invoke(ctx)
    except commands.CommandError as error:
        bot.dispatch("command_error", ctx, error)


# ---- Suggestions while typing ----------------------------------------------
async def _genres(interaction: Interaction, typed: str) -> list[app_commands.Choice[str]]:
    bot = interaction.client
    assert isinstance(bot, RyBot)
    wanted = normalise(typed)
    found = [genre for genre in bot.catalog.genres if wanted in normalise(genre)]
    found.sort(key=lambda genre: (not normalise(genre).startswith(wanted), genre))
    return [app_commands.Choice(name=genre, value=genre) for genre in found[:25]]


async def _saved_albums(interaction: Interaction, typed: str) -> list[app_commands.Choice[str]]:
    bot = interaction.client
    assert isinstance(bot, RyBot)
    wanted = normalise(typed)
    names = [f"{row['artist']} - {row['album']}" for row in await bot.db.wishlist(interaction.user.id)]
    return [app_commands.Choice(name=shorten(n, 100), value=n) for n in names if wanted in normalise(n) and len(n) <= 100][:25]


async def _album_names(interaction: Interaction, typed: str) -> list[app_commands.Choice[str]]:
    bot = interaction.client
    assert isinstance(bot, RyBot)
    wanted = normalise(typed)
    names = [f"{album.artist} - {album.title}" for album in bot.catalog.albums]
    return [app_commands.Choice(name=shorten(n, 100), value=n) for n in names if wanted in normalise(n) and len(n) <= 100][:25]


async def _commands(interaction: Interaction, typed: str) -> list[app_commands.Choice[str]]:
    group = interaction.client.get_command("ry")  # type: ignore[attr-defined]
    names = sorted(command.name for command in group.commands if typed.lower() in command.name)
    return [app_commands.Choice(name=name, value=name) for name in names[:25]]


# ---- The commands ----------------------------------------------------------
ry = app_commands.Group(name="ry", description="Spotify listening and music discovery", guild_only=True)
music = app_commands.Group(name="music", description="What people are playing", parent=ry)
album = app_commands.Group(name="album", description="About the album you're playing", parent=ry)
discover = app_commands.Group(name="discover", description="Find something new", parent=ry)
history = app_commands.Group(name="history", description="Your own listening", parent=ry)
wishlist = app_commands.Group(name="wishlist", description="Albums to come back to", parent=ry)
social = app_commands.Group(name="social", description="With other people", parent=ry)
about = app_commands.Group(name="bot", description="Help and settings", parent=ry)


def simple(parent: app_commands.Group, name: str, description: str, typed: Optional[str] = None) -> None:
    """A slash command with nothing to fill in."""
    async def callback(interaction: Interaction) -> None:
        await run(interaction, typed or name)
    parent.add_command(app_commands.Command(name=name, description=description, callback=callback))


@music.command(name="now", description="See what you, or someone else, is playing")
async def now(interaction: Interaction, member: Optional[discord.Member] = None) -> None:
    await run(interaction, "", member and member.mention)


@music.command(name="artist", description="Link to an artist on RYM")
@app_commands.describe(name="Any artist", member="Whoever this person is playing")
async def artist(interaction: Interaction, name: Optional[str] = None, member: Optional[discord.Member] = None) -> None:
    await run(interaction, "artist", member.mention if member else name)


simple(music, "who", "See who's listening in this server")
simple(music, "lyrics", "Find lyrics for the current song")

simple(album, "cover", "Show the album cover as large as possible")
simple(album, "tracklist", "List the songs on the album")
simple(album, "label", "Show the record label")
simple(album, "credits", "Show who made the album")
simple(album, "links", "Find the album on other music sites")


@album.command(name="discography", description="Browse an artist's releases")
@app_commands.describe(artist="Leave empty for the artist you're playing")
async def discography(interaction: Interaction, artist: Optional[str] = None) -> None:
    await run(interaction, "discography", artist)


@album.command(name="setlink", description="Save the correct RYM page for the current album (editors only)")
async def setlink(interaction: Interaction, url: str) -> None:
    await run(interaction, "setlink", url)


def by_filter(name: str, description: str, parent: app_commands.Group = discover) -> None:
    """A slash command that takes a genre and a year or decade."""
    @app_commands.describe(genre="Such as shoegaze", when="A year or decade, such as 1997 or 1990s")
    @app_commands.autocomplete(genre=_genres)
    async def callback(interaction: Interaction, genre: Optional[str] = None, when: Optional[str] = None) -> None:
        await run(interaction, name, genre, when)
    parent.add_command(app_commands.Command(name=name, description=description, callback=callback))


by_filter("rec", "Get a recommendation. Leave both empty to use what you're playing")
by_filter("roulette", "Spin for a random album")
by_filter("obscure", "Get a lesser-known album")
by_filter("chart", "Open a RYM album chart")
by_filter("quiz", "Guess the album from its cover", social)
simple(discover, "similar", "Find artists like the one you're playing")
simple(discover, "anniversary", "Find albums released on today's date")
simple(discover, "aotd", "See the album of the day")


@discover.command(name="search", description="Search RYM for an album or artist")
async def search(interaction: Interaction, query: str) -> None:
    await run(interaction, "search", query)


@discover.command(name="genre", description="Open a genre on RYM")
@app_commands.autocomplete(genre=_genres)
async def genre(interaction: Interaction, genre: str) -> None:
    await run(interaction, "genre", genre)


@history.command(name="tracking", description="Turn your listening history on or off")
async def tracking(interaction: Interaction, state: Literal["on", "off"]) -> None:
    await run(interaction, "tracking", state)


def by_period(name: str, description: str, typed: str) -> None:
    async def callback(
        interaction: Interaction, period: Optional[Period] = None, member: Optional[discord.Member] = None
    ) -> None:
        await run(interaction, typed, period, member and member.mention)
    history.add_command(app_commands.Command(name=name, description=description, callback=callback))


by_period("recent", "See recently played songs", "recent")
by_period("albums", "See recently played albums", "history")
by_period("topartists", "See your most played artists", "topartists")
by_period("topalbums", "See your most played albums", "topalbums")


@history.command(name="collage", description="Make a picture of your most played albums")
async def collage(
    interaction: Interaction, size: Literal["3x3", "5x5", "7x7"] = "3x3", period: Optional[Period] = None,
    captions: bool = False, member: Optional[discord.Member] = None,
) -> None:
    await run(interaction, "collage", size, period, "captions" if captions else None, member and member.mention)


simple(history, "delete", "Erase your listening history", "deletehistory")


@wishlist.command(name="save", description="Save an album")
@app_commands.describe(album="As artist - album. Leave empty to save what you're playing")
@app_commands.autocomplete(album=_album_names)
async def save(interaction: Interaction, album: Optional[str] = None) -> None:
    await run(interaction, "save", album)


@wishlist.command(name="view", description="See your saved albums, or someone else's")
async def view(interaction: Interaction, member: Optional[discord.Member] = None) -> None:
    await run(interaction, "wishlist", member and member.mention)


@wishlist.command(name="remove", description="Remove an album from your wishlist")
@app_commands.autocomplete(album=_saved_albums)
async def remove(interaction: Interaction, album: str) -> None:
    await run(interaction, "unsave", album)


simple(wishlist, "shuffle", "Pick something from your wishlist")


@social.command(name="recommend", description="Share your current album with someone")
async def recommend(interaction: Interaction, member: discord.Member) -> None:
    await run(interaction, "recommend", member.mention)


@social.command(name="battle", description="Start a vote between two albums")
@app_commands.autocomplete(first=_album_names, second=_album_names)
async def battle(interaction: Interaction, first: str, second: str) -> None:
    await run(interaction, "battle", first.replace("|", " "), "|", second.replace("|", " "))


@about.command(name="help", description="Show every command, or explain one")
@app_commands.autocomplete(command=_commands)
async def show_help(interaction: Interaction, command: Optional[str] = None) -> None:
    await run(interaction, "help", command)


@about.command(name="privacy", description="Choose who can see your history and wishlist")
async def privacy(
    interaction: Interaction, what: Optional[Literal["history", "wishlist"]] = None,
    who: Optional[Literal["public", "private"]] = None,
) -> None:
    await run(interaction, "privacy", *((what, who) if what and who else ()))


@about.command(name="dailychannel", description="Post the album of the day in a channel (administrators only)")
@app_commands.describe(channel="Leave empty to see the current setting", off="Stop the daily posts")
async def dailychannel(
    interaction: Interaction, channel: Optional[discord.TextChannel] = None, off: bool = False
) -> None:
    await run(interaction, "dailychannel", "off" if off else channel and channel.mention)


simple(about, "ping", "Check the bot's response time")
simple(about, "info", "About this bot")


class Slash(commands.Cog):
    def __init__(self, bot: RyBot) -> None:
        self.bot = bot

    @commands.Cog.listener()
    async def on_ready(self) -> None:
        """Tell Discord about the commands, but only when they have changed."""
        described = json.dumps([command.to_dict(self.bot.tree) for command in self.bot.tree.get_commands()], sort_keys=True)
        version = f"{self.bot.application_id}:{hashlib.sha256(described.encode()).hexdigest()}"
        if await self.bot.db.meta("slash_commands") == version:
            return
        try:
            await self.bot.tree.sync()
        except discord.HTTPException as error:
            log.warning("Couldn't register slash commands: %s. Typed commands still work.", error)
            return
        await self.bot.db.set_meta("slash_commands", version)
        log.info("Slash commands registered. Restart Discord if /ry doesn't show up yet.")


async def setup(bot: RyBot) -> None:
    bot.tree.add_command(ry)
    await bot.add_cog(Slash(bot))
