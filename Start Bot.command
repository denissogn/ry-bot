#!/bin/bash
# Double-click this file in Finder to start the bot on a Mac. Close the window,
# or press Ctrl+C in it, to stop.
#
# start.sh does the work. This keeps the window open so you can read any message.

cd "$(dirname "$0")" || exit 1

trap : INT # let the bot shut down properly before this window finishes
bash ./start.sh
result=$?

echo
read -n 1 -s -r -p "Press any key to close this window."
echo
exit "$result"
