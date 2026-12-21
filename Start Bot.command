#!/bin/bash
# Double-click this file in Finder to start the bot. Close the window, or press
# Ctrl+C in it, to stop.

cd "$(dirname "$0")" || exit 1

finish() {
    echo
    read -n 1 -s -r -p "Press any key to close this window."
    echo
    exit "${1:-0}"
}

# Use the virtual environment that is already here.
python=""
for folder in .venv .venv-1 venv; do
    if [ -x "$folder/bin/python" ] && "$folder/bin/python" -c "" 2>/dev/null; then
        python="$folder/bin/python"
        break
    fi
done

if [ -z "$python" ]; then
    echo "Setting up for the first time. This takes a minute."
    for version in python3.13 python3.12 python3.14 python3; do
        if command -v "$version" >/dev/null && "$version" -m venv .venv; then
            python=".venv/bin/python"
            break
        fi
    done
    if [ -z "$python" ]; then
        echo "Python isn't installed. Get it from https://www.python.org/downloads/"
        finish 1
    fi
fi

if ! "$python" -c "import discord, aiohttp, aiosqlite, dotenv, certifi, tzdata, PIL" 2>/dev/null; then
    echo "Installing what the bot needs..."
    if ! "$python" -m pip install --quiet --disable-pip-version-check -r requirements.txt; then
        echo "The packages couldn't be installed. Check your internet connection and try again."
        finish 1
    fi
fi

echo "Starting the bot. Press Ctrl+C to stop it."
echo
trap : INT  # let the bot shut down properly before this window finishes

# caffeinate stops the Mac going to sleep on its own while the bot is running.
if command -v caffeinate >/dev/null; then
    caffeinate -i "$python" main.py
else
    "$python" main.py
fi
finish $?
