"""Start the bot from here:  python main.py"""

import sys

if sys.version_info < (3, 10):
    sys.exit(
        "This bot needs Python 3.10 or newer, but you are running "
        + sys.version.split()[0]
        + ".\nInstall a newer version from https://www.python.org/downloads/"
        + " and create the virtual environment again."
    )

import os

try:
    import certifi

    # Python on macOS often can't find the system's security certificates.
    # This must run before discord is imported.
    os.environ.setdefault("SSL_CERT_FILE", certifi.where())

    import aiohttp
    import discord
    import aiosqlite  # noqa: F401  (imported early so a missing install is caught here)
    import dotenv  # noqa: F401
    import PIL  # noqa: F401
except ModuleNotFoundError as missing:
    sys.exit(
        f"The package '{'Pillow' if missing.name == 'PIL' else missing.name}' isn't installed in this Python.\n"
        "Activate the virtual environment, then run:\n"
        "    python -m pip install -r requirements.txt"
    )

import asyncio

import config
from bot.client import RyBot


def only_one_copy():
    """Two copies running at once would answer everything twice."""
    try:
        import fcntl
    except ImportError:
        return None  # Windows doesn't have this kind of lock
    config.DATA_DIR.mkdir(exist_ok=True)
    lock = open(config.DATA_DIR / "bot.lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        raise config.ConfigError(
            "The bot is already running in another window. Stop that one first with Ctrl+C."
        ) from None
    return lock  # held until the program ends


async def run() -> None:
    settings = config.load_settings()
    lock = only_one_copy()  # noqa: F841
    discord.utils.setup_logging()
    # This bot doesn't join voice channels, so don't warn about the parts for that.
    discord.VoiceClient.warn_nacl = False
    discord.VoiceClient.warn_dave = False
    async with RyBot(settings) as bot:
        await bot.start(settings.token)


def main() -> None:
    try:
        asyncio.run(run())
    except KeyboardInterrupt:
        print("Bot stopped.")
    except config.ConfigError as error:
        sys.exit(f"\nSetup problem: {error}")
    except discord.LoginFailure:
        sys.exit(
            "\nDiscord rejected the bot token. In the Developer Portal open "
            "Bot > Reset Token, then put the new token in your .env file."
        )
    except aiohttp.ClientConnectionError as error:
        sys.exit(f"\nCouldn't reach Discord. Check your internet connection.\nDetails: {error}")
    except discord.PrivilegedIntentsRequired:
        sys.exit(
            "\nThe bot's intents are switched off. In the Developer Portal open "
            "Bot > Privileged Gateway Intents, turn on Presence, Server Members "
            "and Message Content, save, then start the bot again."
        )


if __name__ == "__main__":
    main()
