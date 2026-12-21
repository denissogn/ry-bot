"""Every setting in one place. Change limits, timings and looks here.

Private or per-install settings (token, contact, colour) belong in .env.
"""

import os
import re
from dataclasses import dataclass
from datetime import time
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

# ---- Files -----------------------------------------------------------------
ROOT = Path(__file__).resolve().parent
ENV_FILE = ROOT / ".env"
DATA_DIR = ROOT / "data"
DATABASE_FILE = DATA_DIR / "ry.db"
ALBUMS_FILE = DATA_DIR / "albums.json"
RYM_LINKS_FILE = DATA_DIR / "rym_links.json"

# ---- Bot -------------------------------------------------------------------
VERSION = "2.0.0"
PREFIX = "."

# Loaded in this order, which is also the order of the help menu.
# Spotify must stay first: it creates the .ry group the others attach to.
EXTENSIONS = (
    "bot.cogs.spotify",
    "bot.cogs.albums",
    "bot.cogs.discovery",
    "bot.cogs.history",
    "bot.cogs.wishlist",
    "bot.cogs.social",
    "bot.cogs.server",
    "bot.cogs.utility",
    "bot.cogs.errors",
)
SLASH_EXTENSION = "bot.cogs.slash"

# ---- Look ------------------------------------------------------------------
DEFAULT_COLOUR = 0x1F3B73  # dark blue, used when a cover has no clear colour
COLOURS_FROM_COVERS = True  # False = always use the default colour

# ---- Limits ----------------------------------------------------------------
MAX_QUERY_LENGTH = 150
MAX_WISHLIST = 500
LIST_PER_PAGE = 8
SIMILAR_TOTAL = 32
TOP_TOTAL = 50
RECENT_TOTAL = 100
FIRST_YEAR = 1900
COLLAGE_SIZES = {"3x3": 3, "5x5": 5, "7x7": 7}

# ---- Listening history -----------------------------------------------------
# A play counts after this many seconds, or half the song if that is shorter.
MIN_LISTEN_SECONDS = 30

# ---- Timings (seconds) -----------------------------------------------------
HTTP_TIMEOUT = 12
HTTP_ATTEMPTS = 3
LINK_WAIT = 4  # how long a command waits for exact details before replying without them
COLOUR_WAIT = 2.5
MENU_TIMEOUT = 300
QUIZ_TIMEOUT = 30
BATTLE_DURATION = 24 * 60 * 60
DONT_REPEAT_DAYS = 45  # how long before the same album can be suggested to you again

# Cooldowns: (number of uses, per this many seconds), counted for each user.
QUICK = (4, 10)
SLOW = (3, 15)
HEAVY = (1, 20)  # collages


class ConfigError(Exception):
    """A setup mistake the user can fix."""


@dataclass(frozen=True)
class Settings:
    token: str
    contact: str = ""
    timezone: ZoneInfo = ZoneInfo("UTC")
    colour: int = DEFAULT_COLOUR
    link_editors: frozenset[int] = frozenset()
    daily_time: time = time(9, 0)
    slash_commands: bool = True
    database: Path = DATABASE_FILE

    @property
    def user_agent(self) -> str:
        """How the bot introduces itself to the music data services."""
        return f"RyDiscordBot/{VERSION} ({self.contact or 'self-hosted Discord bot'})"


def _contact(text: str) -> str:
    """An email or web address the data services will accept, or ''."""
    text = text.strip()
    if not text:
        return ""
    if re.fullmatch(r"[^@\s()]+@[^@\s()]+\.[^@\s()]+", text) or re.fullmatch(r"https?://[^\s()]+\.[^\s()]+", text):
        return text
    if re.fullmatch(r"[\w-]+(\.[\w-]+)+(/[^\s()]*)?", text):
        return f"https://{text}"  # Wikimedia only accepts full addresses
    raise ConfigError("CONTACT must be an email address or a web address, or be left empty.")


def _colour(text: str) -> int:
    text = text.strip().lstrip("#").removeprefix("0x")
    if not text:
        return DEFAULT_COLOUR
    if not re.fullmatch(r"[0-9a-fA-F]{6}", text):
        raise ConfigError("EMBED_COLOUR must be a hex colour such as 1F3B73.")
    return int(text, 16)


def _ids(text: str) -> frozenset[int]:
    parts = [part for part in re.split(r"[,\s]+", text) if part]
    if not all(part.isdigit() for part in parts):
        raise ConfigError("LINK_EDITORS must be Discord user IDs separated by commas.")
    return frozenset(int(part) for part in parts)


def _daily_time(text: str) -> time:
    match = re.fullmatch(r"(\d{1,2}):(\d{2})", text.strip() or "09:00")
    if not match or int(match[1]) > 23 or int(match[2]) > 59:
        raise ConfigError("DAILY_TIME must look like 09:00.")
    return time(int(match[1]), int(match[2]))


def load_settings() -> Settings:
    """Read .env, or real environment variables on a hosting service."""
    if ENV_FILE.exists():
        load_dotenv(ENV_FILE, override=True, encoding="utf-8-sig")
    elif not os.getenv("DISCORD_TOKEN"):
        if (ROOT / ".env.txt").exists():
            raise ConfigError('Your file is named ".env.txt". Rename it to ".env".')
        raise ConfigError('No .env file found. Copy ".env.example" and name the copy ".env".')

    token = os.getenv("DISCORD_TOKEN", "").strip()
    if not token or token == "paste-your-token-here":
        raise ConfigError("Open .env and put your bot token after DISCORD_TOKEN=, then save.")

    zone_name = os.getenv("AOTD_TIMEZONE", "").strip() or "UTC"
    try:
        zone = ZoneInfo(zone_name)
    except Exception:
        raise ConfigError(
            f'AOTD_TIMEZONE "{zone_name}" isn\'t a time zone. Try Europe/London or UTC.'
        ) from None

    database = os.getenv("DATABASE_PATH", "").strip()
    return Settings(
        token=token,
        contact=_contact(os.getenv("CONTACT", "")),
        timezone=zone,
        colour=_colour(os.getenv("EMBED_COLOUR", "")),
        link_editors=_ids(os.getenv("LINK_EDITORS", "")),
        daily_time=_daily_time(os.getenv("DAILY_TIME", "")),
        slash_commands=os.getenv("SLASH_COMMANDS", "on").strip().lower() not in ("off", "false", "no", "0"),
        database=Path(database).expanduser() if database else DATABASE_FILE,
    )
