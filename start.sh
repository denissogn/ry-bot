#!/usr/bin/env bash
# Starts the bot on Linux or macOS:  ./start.sh
#
# The first run creates a virtual environment in .venv and installs what the bot
# needs. Later runs go straight to starting it. Existing settings, databases and
# environments are never overwritten or deleted.

cd "$(dirname "${BASH_SOURCE[0]}")" || exit 1

packages="import discord, aiohttp, aiosqlite, dotenv, certifi, tzdata, PIL"

stop() {
    printf '\n%s\n' "$*" >&2
    exit 1
}

# ---- Settings --------------------------------------------------------------
# Hosting services can set DISCORD_TOKEN directly, and then no .env is needed.
if [ ! -e .env ] && [ -z "${DISCORD_TOKEN:-}" ]; then
    [ -e .env.txt ] && stop 'Your settings file is named ".env.txt". Rename it to ".env", then start again.'
    [ -e .env.example ] || stop "The file .env.example is missing. Download the project again."
    cp .env.example .env && chmod 600 .env
    stop "I made a settings file called .env in this folder.
Open it, put your bot token after DISCORD_TOKEN=, save it, then start again.
Files starting with a dot are hidden. On a Mac, press Cmd+Shift+. in Finder to see them."
fi

# ---- Virtual environment ---------------------------------------------------
works() { [ -x "$1/bin/python" ] && "$1/bin/python" -c "" 2>/dev/null; }

python=""
fallback=""
for folder in .venv .venv-* venv; do
    works "$folder" || continue
    if "$folder/bin/python" -c "$packages" 2>/dev/null; then
        python="$folder/bin/python" # already has everything
        break
    fi
    [ -n "$fallback" ] || fallback="$folder/bin/python"
done
[ -n "$python" ] || python="$fallback"

if [ -z "$python" ]; then
    newest=""
    for version in python3.13 python3.14 python3.12 python3.11 python3.10 python3 python; do
        if command -v "$version" >/dev/null 2>&1 &&
            "$version" -c "import sys; sys.exit(sys.version_info < (3, 10))" 2>/dev/null; then
            newest="$version"
            break
        fi
    done
    [ -n "$newest" ] || stop "Python 3.10 or newer isn't installed. Get it from https://www.python.org/downloads/"

    echo "Setting up for the first time. This takes a minute."
    "$newest" -m venv .venv || stop "The virtual environment couldn't be created.
On Ubuntu, Debian or Raspberry Pi OS, run this and try again:
    sudo apt install python3-venv"
    python=".venv/bin/python"
fi

# ---- Packages --------------------------------------------------------------
if ! "$python" -c "$packages" 2>/dev/null; then
    echo "Installing what the bot needs..."
    "$python" -m pip install --quiet --disable-pip-version-check -r requirements.txt ||
        stop "The packages couldn't be installed. Check your internet connection and try again."
fi

# ---- Start -----------------------------------------------------------------
echo "Starting the bot. Press Ctrl+C to stop it."
echo
# caffeinate stops a Mac going to sleep on its own while the bot is running.
if [ "$(uname)" = "Darwin" ] && command -v caffeinate >/dev/null 2>&1; then
    exec caffeinate -i "$python" main.py
fi
exec "$python" main.py
