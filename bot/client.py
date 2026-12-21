"""The bot itself: what it may see, what it loads, how it starts and stops."""

import logging

import discord
from discord.ext import commands

import config
from bot.database.db import Database
from bot.services.catalog import AlbumCatalog
from bot.services.colours import Colours
from bot.services.covers import Covers
from bot.services.history import HistoryTracker
from bot.services.http import HttpClient
from bot.services.listenbrainz import ListenBrainz
from bot.services.lookup import Lookup
from bot.services.musicbrainz import MusicBrainz
from bot.services.recommend import Recommender
from bot.services.rym import RymLinks
from bot.services.wikidata import Wikidata
from bot.services.wishlist import Wishlist
from bot.ui import embeds
from bot.utils.background import Background

log = logging.getLogger("ry")


class RyBot(commands.Bot):
    def __init__(self, settings: config.Settings) -> None:
        intents = discord.Intents.default()
        intents.message_content = True  # read ".ry" commands
        intents.presences = True  # see Spotify activity
        intents.members = True  # find server members

        super().__init__(
            command_prefix=config.PREFIX,
            intents=intents,
            help_command=None,  # replaced by .ry help
            case_insensitive=True,
            allowed_mentions=discord.AllowedMentions.none(),
            activity=discord.Activity(type=discord.ActivityType.listening, name=".ry help"),
        )
        self.settings = settings
        self.started_at = discord.utils.utcnow()
        self._announced = False
        embeds.set_default_colour(settings.colour)

        self.background = Background()
        self.db = Database(settings.database)
        self.http_client = HttpClient(self.db, settings.user_agent)
        self.catalog = AlbumCatalog(config.ALBUMS_FILE)
        self.musicbrainz = MusicBrainz(self.http_client)
        self.listenbrainz = ListenBrainz(self.http_client)
        self.wikidata = Wikidata(self.http_client, settings.contact)
        self.covers = Covers(self.http_client, self.musicbrainz)
        self.colours = Colours(self.http_client, self.background, settings.colour)
        self.rym = RymLinks(self.db, self.musicbrainz, self.wikidata, self.background, config.RYM_LINKS_FILE)
        self.lookup = Lookup(self.musicbrainz, self.rym, self.colours, self.background)
        self.recommender = Recommender(self.catalog, self.musicbrainz, self.listenbrainz)
        self.wishlist = Wishlist(self.db)
        self.history = HistoryTracker(self.db)

        self.add_check(self._can_run)

    async def setup_hook(self) -> None:
        """Runs once, before the bot connects."""
        log.info("Starting version %s", config.VERSION)
        await self.db.connect()
        await self.history.load()
        await self.http_client.start()
        log.info("Saved data: %s", self.settings.database)
        for extension in config.EXTENSIONS:
            await self.load_extension(extension)
        if self.settings.slash_commands:
            await self.load_extension(config.SLASH_EXTENSION)

        ry = self.get_command("ry")
        assert isinstance(ry, commands.Group)
        log.info("Loaded %d commands and %d albums", len(ry.commands) + 1, len(self.catalog))
        if self.wikidata.enabled:
            self.background.start(self.rym.load_genres())
        else:
            log.warning(
                "CONTACT is empty in .env, so Wikidata is switched off. Exact RYM links will be found less "
                "often. Add an email or web address to turn it on."
            )

    async def close(self) -> None:
        log.info("Stopping")
        await super().close()
        await self.background.close()
        await self.http_client.close()
        await self.db.close()

    async def on_ready(self) -> None:
        if self._announced:
            log.info("Reconnected to Discord")
            return
        self._announced = True
        log.info("Ready. Logged in as %s in %d server(s)", self.user, len(self.guilds))
        log.info("Listening history is on for %d person(s)", len(self.history.enabled))

    @staticmethod
    async def _can_run(ctx: commands.Context) -> bool:
        """Checked before every command."""
        if ctx.guild is None:
            raise commands.NoPrivateMessage()
        if not ctx.bot_permissions.embed_links:
            raise commands.BotMissingPermissions(["embed_links"])
        return True
