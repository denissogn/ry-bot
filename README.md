# ry: a music companion for Discord

Shows what your server is playing on Spotify, links it to Rate Your Music (RYM), and helps
people find something new. Every command starts with `.ry`.

It's free to run. There is no Spotify, Last.fm or RYM key to get.

- **[COMMANDS.md](COMMANDS.md)**: every command, with its slash version and short names
- **[HOSTING.md](HOSTING.md)**: keeping it online, and backing up your data

## Updating from version 1

1. **Stop the bot** with Ctrl+C.
2. **Replace the files.** Keep your `.env` and your `data/ry.db`.
3. **Install the one new package**, Pillow, which reads and draws pictures. `Start
   Bot.command` does this for you. Or, with the virtual environment active:
   `python -m pip install -r requirements.txt`
4. **Add a contact to `.env`**. See [CONTACT](#settings) below. This fixes the Wikidata 403.
5. **Start the bot.** It updates `data/ry.db` the first time, and saves a copy in
   `data/backups/` before it does. Wishlists, battles and albums of the day are all kept.

If the update fails, nothing in the database is changed.

## Setting it up from scratch

You need a Discord application that is already in your server.

1. **Install Python 3.13** from [python.org/downloads](https://www.python.org/downloads/).
   On Windows, tick **Add python.exe to PATH**.
2. **Turn on the intents.** In the [Developer Portal](https://discord.com/developers/applications)
   open your app, then **Bot**. Switch on **Presence**, **Server Members** and **Message
   Content**, and save.
3. **Make your settings file.** Copy `.env.example` and name the copy `.env`.
4. **Add your token.** On the **Bot** page choose **Reset Token**, copy it, and put it after
   `DISCORD_TOKEN=` in `.env`. Never post it anywhere, including in an AI chat.
5. **Start it.**
   - **Mac:** double-click `Start Bot.command`. It sets everything else up by itself.
   - **Windows, or by hand:**
     ```
     python -m venv .venv
     .venv\Scripts\activate        (Mac: source .venv/bin/activate)
     python -m pip install -r requirements.txt
     python main.py
     ```

It's online when you see `Ready. Logged in as ...`. Press **Ctrl+C** to stop. Restart it
after changing any file, because code is only read at startup.

In each channel the bot needs **View Channel**, **Send Messages**, **Embed Links** and
**Attach Files**. To be seen, people need Spotify linked in Discord under **Settings >
Connections**, with **Display Spotify as your status** on.

## Settings

All of these go in `.env`. Only the token is required.

| Name | What it does |
| --- | --- |
| `DISCORD_TOKEN` | Your bot's password |
| `CONTACT` | An email or web page of yours, such as a GitHub profile. **Wikidata refuses requests without one**, so it stays off until this is set. Sent only to the music data services. |
| `AOTD_TIMEZONE` | Decides what "today" is, such as `Europe/London` |
| `DAILY_TIME` | When the album of the day is posted, such as `09:00` |
| `EMBED_COLOUR` | Colour used when a cover has none, such as `1F3B73` |
| `LINK_EDITORS` | Who else may use `.ry setlink`. Discord user IDs, separated by commas |
| `SLASH_COMMANDS` | `on` or `off` |
| `DATABASE_PATH` | Where to keep saved data. Mostly for hosting services |

Limits, timings and cooldowns are in `config.py`.

## How RYM links work

RYM has no public API and doesn't allow scraping, so this bot never opens the site. For each
album or artist it uses the first of these that has an answer:

1. A page someone checked, with `.ry setlink` or in `data/rym_links.json`
2. The page recorded by MusicBrainz's editors
3. The page recorded by Wikidata's editors
4. If none is on record, two buttons: **Search on RYM**, which always works, and
   **Suggested RYM page**, an address built from the names. It may not exist, and always says so.

**Open on RYM** only ever appears for pages from 1 to 3. The bot also won't claim to be sure
when it can't be, such as a title track that was also released as a single.

If a link is wrong or missing, play the album, open the right page on RYM, and use
`.ry setlink <address>`. Undo it with `.ry setlink remove`.

## Where information comes from

| Information | Source |
| --- | --- |
| Song, artist, album, cover | Spotify, through Discord |
| Release dates, genres on `.ry`, labels, tracklists, credits, discographies | MusicBrainz |
| Similar artists | ListenBrainz |
| Larger covers | Cover Art Archive |
| Genres on suggestions | This bot's own list, or MusicBrainz tags. Each card says which. |
| RYM | Links only. Nothing is ever read from it. |

These are kept by volunteers, so some albums have gaps. The bot says so rather than guessing.

`.ry obscure` uses a hand-picked list, because no free service shares dependable popularity
numbers.

## Listening history and privacy

History is **off for everyone** until they run `.ry tracking on` themselves.

- **What's saved:** song, artist, album, cover, link and time. Nothing else.
- **What counts as a play:** 30 seconds of listening, or half the song if that's shorter.
  Paused time doesn't count. Playing a song again from the start is a new play.
- **Who sees it:** only you. Typed commands answer in your direct messages, and slash
  commands answer invisibly. Share it with `.ry privacy history public`.
- **Stopping:** `.ry tracking off` stops at once. `.ry deletehistory` erases everything.
- **It's never complete.** The bot only sees songs while it's online and Discord shows your
  Spotify status. It never works around anyone's Discord privacy settings.

Whoever runs the bot can open the database file, so only turn this on with a host you trust.
If you're the host, tell people that too.

## Folder structure

```
ry-bot/
├── Start Bot.command       Double-click to start, on a Mac
├── main.py                 Starts the bot and explains setup mistakes
├── config.py               Limits, timings and looks
├── requirements.txt        The packages to install
├── .env.example            Template for your private .env
├── data/
│   ├── albums.json         The album list
│   ├── rym_links.json      RYM pages checked by hand
│   ├── ry.db               Saved data. Appears on first run
│   └── backups/            Copies of ry.db
├── scripts/backup.py       Saves a copy of ry.db
└── bot/
    ├── client.py           The bot: intents, startup, shutdown
    ├── group.py            Attaches commands to .ry
    ├── errors.py           Problems the bot can explain, and their wording
    ├── cogs/               The commands
    │   ├── spotify.py      .ry, artist, who, lyrics
    │   ├── albums.py       cover, tracklist, label, credits, discography, links, setlink
    │   ├── discovery.py    rec, roulette, obscure, anniversary, similar, aotd, search, chart, genre
    │   ├── history.py      tracking, privacy, recent, history, top lists, collage, deletehistory
    │   ├── wishlist.py     save, wishlist, shuffle, unsave
    │   ├── social.py       recommend, quiz, battle
    │   ├── server.py       dailychannel, and the daily post itself
    │   ├── utility.py      help, ping, info
    │   ├── slash.py        /ry commands, which run the typed ones
    │   └── errors.py       Friendly messages when something goes wrong
    ├── services/           Where information comes from
    │   ├── spotify.py      Reads Spotify activity from Discord
    │   ├── lookup.py       Gathers everything about the current album at once
    │   ├── rym.py          Finds and builds RYM links
    │   ├── musicbrainz.py  Albums, artists, tracklists, credits
    │   ├── wikidata.py     RYM addresses
    │   ├── listenbrainz.py Similar artists
    │   ├── covers.py       Larger artwork
    │   ├── colours.py      Picks a colour from a cover
    │   ├── platforms.py    Links to other music sites
    │   ├── catalog.py      Reads albums.json
    │   ├── recommend.py    Chooses albums to suggest
    │   ├── history.py      Decides what counts as a play
    │   ├── collage.py      Draws collages
    │   ├── wishlist.py     Saves albums
    │   └── http.py         Time limits, retries, caching, rate limits
    ├── database/
    │   ├── schema.sql      The tables
    │   ├── migrations.py   Updates older databases safely
    │   └── db.py           All reading and writing
    ├── ui/                 Embeds, buttons, pages, quiz and battle
    └── utils/              Names, filters and background work
```

## Make it yours

- **Add an album:** copy a line in `data/albums.json` and edit it. Every line except the
  last ends with a comma. Add `"obscure": true` to use it for `.ry obscure`.
- **Add a command:** copy a short one, such as `search` in `bot/cogs/discovery.py`. It joins
  `.ry` and the help menu by itself. For a slash version, add a line to `bot/cogs/slash.py`.

## If something goes wrong

| Problem | Fix |
| --- | --- |
| `The package ... isn't installed` | Use `Start Bot.command`, or activate `.venv` and run the install line again |
| `The bot is already running in another window` | Stop the other one first |
| `Discord rejected the bot token` | Reset the token and put the new one in `.env` |
| `The bot's intents are switched off` | Do step 2 of the setup |
| `Wikidata refused the request (403)` | Set `CONTACT` in `.env` to a real email or full web address |
| `CONTACT is empty` at startup | Not an error. Set it to find more exact RYM pages |
| Online, but silent | Check the channel permissions above |
| "No Spotify activity" while playing | Check your Spotify connection, and that you aren't set to Invisible |
| `/ry` doesn't appear | Restart Discord. If it's still missing, invite the bot again with the `applications.commands` scope |
| History commands say they can't message you | Allow direct messages from the server, or use the slash version |
| Replies are slow the first time | MusicBrainz allows about one request a second. Answers are then saved |
