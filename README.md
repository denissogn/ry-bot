<p align="center">
  <img src="assets/banner.jpeg" alt="ry banner: a turquoise wave logo on midnight blue" width="100%">
</p>

<h1 align="center">ry</h1>

<p align="center">
  <strong>A music companion for Discord.</strong><br>
  See what your server is playing on Spotify, look it up on Rate Your Music, and find the next album.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.10%2B-1F7DBD?style=flat-square&labelColor=0D1031&logo=python&logoColor=49B5C3" alt="Python 3.10 or newer">
  <img src="https://img.shields.io/badge/discord.py-2.7%2B-1F7DBD?style=flat-square&labelColor=0D1031&logo=discord&logoColor=49B5C3" alt="discord.py 2.7 or newer">
  <img src="https://img.shields.io/badge/SQLite-storage-1F7DBD?style=flat-square&labelColor=0D1031&logo=sqlite&logoColor=49B5C3" alt="SQLite storage">
  <a href="LICENSE"><img src="https://img.shields.io/badge/Licence-MIT-1F7DBD?style=flat-square&labelColor=0D1031" alt="MIT licence"></a>
</p>

<p align="center">
  <a href="#features">Features</a> ·
  <a href="#commands">Commands</a> ·
  <a href="#installation">Installation</a> ·
  <a href="#configuration">Configuration</a> ·
  <a href="#privacy">Privacy</a> ·
  <a href="#troubleshooting">Troubleshooting</a> ·
  <a href="HOSTING.md">Hosting</a> ·
  <a href="CHANGELOG.md">Changelog</a>
</p>

---

ry reads the Spotify status that Discord already shows on people's profiles. From that it can
link the album on Rate Your Music (RYM), show its tracklist and credits, suggest something
similar, or save it for later.

It's free to run. Apart from your own Discord bot token, there are no keys to get: not for
Spotify, Last.fm or RYM.

> [!NOTE]
> **Self-hosted project:** ry is distributed as a self-hosted Discord bot. No publicly hosted
> instance is provided. Users are responsible for configuring and running their own instances.

## Features

**Now playing**
- Album cards for you or anyone in the server, coloured to match the cover
- A list of everyone listening right now
- Links to the album on other music sites, and lyrics searches

**Album details**
- Tracklists, record labels, credits and full discographies
- Cover art at the largest size available

**Discovery**
- Recommendations from the artist you're playing, or by genre, year or decade
- Similar artists, lesser-known picks, and albums released on today's date
- An album of the day, which can be posted to a channel automatically
- RYM charts filtered by genre, year and decade

**Your listening**
- An optional, private history of songs and albums, with top artists and albums
- Collages of your most played covers, at 3×3, 5×5 or 7×7
- A wishlist you can shuffle, or share if you choose

**With friends**
- A cover-guessing quiz, 24-hour album votes, and direct recommendations

Every command works typed (`.ry`) or as a slash command (`/ry`). Lists have page buttons, and
misspelt commands get a suggestion.

## Screenshots

<!--
  To show screenshots: put them in assets/screenshots/ with the names used below. Then delete
  everything from the start of this comment to END OF NOTE, the closing arrow after the
  table, and the sentence saying they haven't been added.
  END OF NOTE

<table>
  <tr>
    <td width="50%" align="center"><img src="assets/screenshots/now-playing.png" alt="Now playing card"><br><sub><code>.ry</code></sub></td>
    <td width="50%" align="center"><img src="assets/screenshots/recommendation.png" alt="Album recommendation"><br><sub><code>.ry rec shoegaze 90s</code></sub></td>
  </tr>
  <tr>
    <td width="50%" align="center"><img src="assets/screenshots/tracklist.png" alt="Album tracklist"><br><sub><code>.ry tracklist</code></sub></td>
    <td width="50%" align="center"><img src="assets/screenshots/collage.png" alt="Album cover collage"><br><sub><code>.ry collage 3x3</code></sub></td>
  </tr>
  <tr>
    <td width="50%" align="center"><img src="assets/screenshots/quiz.png" alt="Album cover quiz"><br><sub><code>.ry quiz</code></sub></td>
    <td width="50%" align="center"><img src="assets/screenshots/help.png" alt="Help menu"><br><sub><code>.ry help</code></sub></td>
  </tr>
</table>
-->

Screenshots haven't been added yet.

## Commands

A few to start with. **[COMMANDS.md](COMMANDS.md)** has all of them, with slash versions and
short names.

| Command | What it does |
| --- | --- |
| `.ry` | Show what you're playing |
| `.ry @user` | Show what someone else is playing |
| `.ry who` | See who's listening in the server |
| `.ry tracklist` | List the songs on the current album |
| `.ry discography Slowdive` | Browse an artist's releases |
| `.ry rec` | Get an album based on who you're playing |
| `.ry rec trip hop 90s` | Get an album by genre and decade |
| `.ry chart shoegaze 1990s` | Open a RYM chart |
| `.ry save` | Save the current album to your wishlist |
| `.ry quiz 1990s` | Guess albums from their covers |
| `.ry battle Slowdive - Souvlaki \| Ride - Nowhere` | Start a vote |
| `.ry help collage` | Explain one command |

## Installation

### 1. Create the bot in Discord

1. In the [Discord Developer Portal](https://discord.com/developers/applications), create an
   application and open its **Bot** page.
2. Under **Privileged Gateway Intents**, turn on **Presence**, **Server Members** and
   **Message Content**, then save.
3. Invite it to your server from the **OAuth2** page, with the `bot` and
   `applications.commands` scopes and these permissions: **View Channels**, **Send Messages**,
   **Embed Links** and **Attach Files**.

### 2. Download it

1. Install [Python](https://www.python.org/downloads/) 3.10 or newer. 3.13 is recommended. On
   Windows, tick **Add python.exe to PATH** in the installer.
2. Open the [latest release](https://github.com/denissogn/ry-bot/releases/latest) and download **Source
   code (zip)**.
3. Unzip it somewhere permanent, such as your Documents folder.

Or clone it with Git:

```
git clone https://github.com/denissogn/ry-bot.git
```

### 3. Run the launcher

| System | Launcher | How to run it |
| --- | --- | --- |
| Windows | `Start Bot.bat` | Double-click it |
| macOS | `Start Bot.command` | Double-click it |
| Linux | `start.sh` | Run `./start.sh` in a terminal in the project folder |

The first run makes your settings file, `.env`, and stops so you can fill it in. It never replaces
one that already exists.

- **Windows** may show a SmartScreen warning. Choose **More info > Run anyway**.
- **macOS** may block it. Choose **System Settings > Privacy & Security > Open Anyway**.

### 4. Add your token and start

1. On the **Bot** page in the Developer Portal, choose **Reset Token** and copy the token.
2. Open `.env` in a text editor, put the token after `DISCORD_TOKEN=`, and save. Files starting with
   a dot are hidden on macOS. Press **Cmd + Shift + .** in Finder to see them.
3. Run the launcher again. It creates a virtual environment in `.venv`, installs what the bot needs,
   and starts it.

The bot is online when you see `Ready. Logged in as ...`. Press **Ctrl+C** to stop it, and restart it
after changing any file.

> [!CAUTION]
> The token gives full control of your bot. Never post it, screenshot it or commit it. If it
> leaks, use **Reset Token** straight away, which stops the old one working.

<details>
<summary><strong>Setting it up by hand instead</strong></summary>

Copy `.env.example` to `.env` and add your token, then:

**Windows**

```
py -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
python main.py
```

**macOS and Linux**

```
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python main.py
```

</details>

### 5. Let the bot see your Spotify

Discord has two separate settings for this, and the second is easy to miss:

1. **Your account:** in **User Settings > Connections**, link Spotify and turn on **Display
   Spotify as your status**.
2. **Each server:** right-click the server's name, choose **Privacy Settings** and turn on
   **Activity Status**. If it's off, your music can show everywhere else while the bot sees
   nothing in that server.

Then play something and send `.ry`.

### Updating

Read the [changelog](CHANGELOG.md), stop the bot, and download the new release. Copy your `.env`,
`data/ry.db` and any other files starting with `ry.db` into the new folder, then run the launcher. If you changed the files in `data/`, copy
those too. With Git, run `git pull` instead.

## Configuration

Settings live in `.env`. Only the token is required.

| Name | Default | What it does |
| --- | --- | --- |
| `DISCORD_TOKEN` | | Your bot's token |
| `CONTACT` | Empty | An email or web page of yours. Wikidata refuses requests without one, so it stays off until this is set. Sent only to the services the bot requests data from. |
| `AOTD_TIMEZONE` | `UTC` | Decides what "today" is, such as `Europe/London` |
| `DAILY_TIME` | `09:00` | When the album of the day is posted |
| `EMBED_COLOUR` | `1F3B73` | Used when a cover has no clear colour |
| `LINK_EDITORS` | Empty | User IDs, besides the owner, who may use `.ry setlink` |
| `SLASH_COMMANDS` | `on` | `on` or `off` |
| `DATABASE_PATH` | `data/ry.db` | Where saved data is kept |

Limits, timings and cooldowns are in [`config.py`](config.py). The album list is
[`data/albums.json`](data/albums.json), and you can add your own.

## Hosting

The bot is online only while it's running. **[HOSTING.md](HOSTING.md)** covers keeping it up on a
Mac, a Linux server, a Raspberry Pi or an app hosting service, along with backups and token safety.

To back up saved data at any time, run `python scripts/backup.py`.

## Rate Your Music links

RYM has no public API and doesn't allow scraping, so **the bot never opens the site**. It can't
show ratings, rankings or reviews. It only links to pages, using the first of these that has an
answer:

1. A page checked by hand, saved with `.ry setlink` or listed in `data/rym_links.json`
2. The page recorded by MusicBrainz
3. The page recorded by Wikidata
4. Two buttons: **Search on RYM**, and **Suggested RYM page**, an address built from the names

**Open on RYM** appears only for the first three. A suggested page may not exist, and the card
says so. The bot also falls back to a search when it can't be certain, such as when a title
track was released as a single too. Expect searches to be common.

## Privacy

Listening history is **off for everyone** until they turn it on with `.ry tracking on`.
**[PRIVACY.md](PRIVACY.md)** lists everything the bot stores and sends, and what to tell people if you
run it for others.

| Question | Answer |
| --- | --- |
| **What's saved** | Song, artist, album, cover, link and time |
| **What counts** | 30 seconds of listening, or half the song if that's shorter |
| **Who can see it** | Only you, unless you run `.ry privacy history public` |
| **Where replies go** | Your direct messages, or invisibly with slash commands |
| **How to stop** | `.ry tracking off` stops it, and `.ry deletehistory` erases it |

- History is never complete. The bot only sees songs while it's online and Discord shows your
  Spotify status, and it never works around Discord's privacy settings.
- Wishlists are private from other members until you share them. `.ry wishlist` still replies in
  the channel where you use it.
- Everything is stored in one file on the machine running the bot, and whoever hosts it can open that
  file. The developer has no access to anyone else's copy.

## Troubleshooting

| Problem | Fix |
| --- | --- |
| "No Spotify activity" while music is playing | Check **both** settings in [step 5](#5-let-the-bot-see-your-spotify), above all the per-server one. Make sure you aren't set to Invisible. |
| "Python 3.10 or newer isn't installed" | Install it from [python.org](https://www.python.org/downloads/), then run the launcher again |
| The launcher can't create the virtual environment on Linux | Run `sudo apt install python3-venv`, then try again |
| The bot is online but silent | Check its permissions in that channel, and that **Message Content** is on |
| `The bot's intents are switched off` | Turn on all three intents in [step 1](#1-create-the-bot-in-discord) |
| `Discord rejected the bot token` | Reset the token and put the new one in `.env` |
| `The package ... isn't installed` | Run the launcher, which installs anything missing |
| `The bot is already running in another window` | Stop the other copy first |
| `CONTACT is empty` or `Wikidata refused the request (403)` | Set `CONTACT` to a real email or full web address, then restart |
| `/ry` doesn't appear | Restart Discord. If it's still missing, invite the bot again with the `applications.commands` scope |
| History replies don't arrive | Allow direct messages from the server, or use the slash command |
| The first reply about an album is slow | MusicBrainz allows about one request a second. Answers are then saved |

<details>
<summary><strong>Project structure</strong></summary>

```
ry-bot/
├── Start Bot.bat         Starts the bot on Windows
├── Start Bot.command     Starts the bot on a Mac, using start.sh
├── start.sh              Starts the bot on Linux
├── main.py               Starts the bot and explains setup mistakes
├── config.py             Limits, timings and defaults
├── assets/               Logo, banner and screenshots
├── data/
│   ├── albums.json       The album list
│   └── rym_links.json    RYM pages checked by hand
├── scripts/backup.py     Copies the database safely
└── bot/
    ├── client.py         Startup, shutdown and intents
    ├── cogs/             The commands, one file per category
    ├── services/         MusicBrainz, RYM links, history, collages and more
    ├── database/         Tables, upgrades and queries
    ├── ui/               Embeds, buttons and pages
    └── utils/            Names and filters
```

A new command added to a file in `bot/cogs/` joins `.ry` and the help menu by itself. Older
databases are upgraded at startup, after a copy is saved to `data/backups/`.

</details>

## Data sources

| Source | Used for |
| --- | --- |
| Spotify, through Discord | The current song, artist, album and cover |
| [MusicBrainz](https://musicbrainz.org) | Dates, genres, labels, tracklists, credits and discographies |
| [ListenBrainz](https://listenbrainz.org) | Similar artists |
| [Cover Art Archive](https://coverartarchive.org) | Larger artwork |
| [Wikidata](https://www.wikidata.org) | RYM page addresses |
| This project's own list | Curated suggestions, including `.ry obscure`, and their genre tags |

Most of these are kept by volunteers, so some albums have gaps. The bot says when something is
missing instead of guessing. Similar artists use an experimental ListenBrainz service that may change.

## Licence

The code is released under the [MIT licence](LICENSE).

That covers this project's own work only. Third-party names, logos, trademarks and album artwork belong
to their owners. The Python packages it installs and the data it fetches keep their own licences and terms.

## Disclaimer

ry is an independent project. It isn't affiliated with, endorsed by or sponsored by Discord,
Spotify, Rate Your Music or any of the data sources above.

<p align="center">
  <br>
  <img src="assets/logo.jpeg" alt="ry logo" width="72">
</p>
