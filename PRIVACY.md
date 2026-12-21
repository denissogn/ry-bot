# Privacy

What ry does with people's information, based on the code in this repository as of version 2.0.0.

- [Who is responsible](#who-is-responsible)
- [For people using the bot](#for-people-using-the-bot)
- [What is stored](#what-is-stored)
- [What is sent to other services](#what-is-sent-to-other-services)
- [For people running the bot](#for-people-running-the-bot)

## Who is responsible

ry is software that people download and run themselves. There is no central service.

| | Who | What they can see |
| --- | --- | --- |
| **The developer** | csxrr, who publishes this code | Nothing from other people's copies. The code doesn't report to the developer, and has no analytics or telemetry. |
| **The operator** | Whoever runs the copy in your server | Everything that copy stores, including private listening history |

**Questions and requests about your data go to the operator of the bot in your server.** The
developer has no access to it and can't look it up or delete it. This page describes the original
code. An operator can change their copy, or keep data in ways this page doesn't cover.

## For people using the bot

### What the bot can see

- **Messages:** Discord sends the bot messages from every channel it can read, because typed
  commands need that. It acts only on messages starting with `.ry`. The Discord library keeps
  recent messages in memory while the bot runs, and the bot doesn't save them.
- **Activity:** Discord sends the bot the status and activity of server members, including
  Spotify. Unless you turn on listening history, what you play isn't saved to your account.
- **You don't have to opt in to appear in `.ry who` or `.ry @user`.** They show what Discord
  already shows that server. To be left out, turn off **Activity Status** in the server's **Privacy
  Settings** in Discord.

### Listening history

Off until you run `.ry tracking on` yourself. While it's on, the bot saves each song you play for
30 seconds, or half its length if that's shorter.

| To do this | Use |
| --- | --- |
| Start or stop | `.ry tracking on` or `.ry tracking off` |
| Check who can see it | `.ry privacy` |
| Share it, or make it private again | `.ry privacy history public` or `private` |
| Erase it | `.ry deletehistory` |

- **Private by default.** Typed history commands answer in your direct messages, and slash commands
  answer only to you.
- **Public means everyone** who shares a server with you and the bot, not only the server where you
  chose it.
- **Turning tracking off keeps what's already saved.** Use `.ry deletehistory` to erase it.
- It applies across every server you share with that copy of the bot.

### Wishlists

Albums are saved only when you use `.ry save` or a **Save album** button. Other members can't look up
your wishlist unless you run `.ry privacy wishlist public`. When you type `.ry wishlist`, the answer
appears in that channel, where others can read it. `.ry unsave` removes one album at a time.

### What deleting covers

`.ry deletehistory` removes your saved plays from the live database. It doesn't remove your wishlist,
settings, votes or suggestion list, and it can't reach backups. Ask the operator to remove those.
Leaving a server doesn't delete anything.

## What is stored

Everything is in one SQLite file, `data/ry.db` unless the operator moves it. It isn't encrypted by
the bot.

| Data | What it contains | Kept until |
| --- | --- | --- |
| Listening history, if turned on | Your Discord user ID, song, artists, album, cover and Spotify links, song length, and when you played it | You or the operator delete it |
| Wishlist | Your user ID, album, artist, cover and Spotify links, and when you saved it | You remove it |
| Settings | Your user ID, whether tracking is on, and whether your history and wishlist are public | The operator deletes them |
| Suggestions | Your user ID, albums suggested to you, and when | The first restart after 120 days |
| Album battles | The starter's user ID and display name, the channel and message IDs, and the albums | The operator deletes them |
| Battle votes | Your user ID and choice. Only totals are shown. | The operator deletes them |
| Saved RYM pages | The user ID of whoever saved the page, and when | Someone removes the page |
| Daily posts | Server and channel IDs | The operator deletes them. Turning daily posts off clears the channel. |
| Saved lookups | Answers from music services, including names people searched for. Not linked to a user. | They expire, then go at the next restart. Most last 7 to 90 days, and cover colours 180. |

**Backups** are full copies of that file. `scripts/backup.py` keeps the newest 14 in the folder it
saves to. Copies made before a version upgrade are kept until someone deletes them. Anything deleted
from the live database stays in older backups.

**Terminal messages** can include the bot's name, server and channel IDs, album titles, and technical
details of errors. The bot prints these and doesn't save them to a file, but a hosting service might.

## What is sent to other services

The bot doesn't send Discord user IDs, usernames or messages to any music service. It sends what it
needs to look something up:

| Service | What it receives |
| --- | --- |
| [Discord](https://discord.com/privacy) | Everything the bot posts, including collages and history replies |
| [MusicBrainz](https://musicbrainz.org) | Artist, album and sometimes song names, including ones people type, plus genres and dates |
| [ListenBrainz](https://listenbrainz.org) | A MusicBrainz artist number. The bot never submits what anyone listens to. |
| [Wikidata](https://www.wikidata.org) | Item numbers, and a request for its list of genres. Only used when `CONTACT` is set. |
| [Cover Art Archive](https://coverartarchive.org) | A MusicBrainz album number. Its images are hosted by the Internet Archive. |
| Spotify's image server | Requests for album covers |

These services see the IP address of the machine running the bot, not yours. Apart from Discord, they
also receive the operator's `CONTACT` setting if there is one.

**Links and buttons** go to other sites, such as Rate Your Music, Spotify, Genius, DuckDuckGo and
song.link. The bot doesn't open them. If you click one, that site gets the artist, album or song in the
address and handles your visit under its own privacy policy.

## For people running the bot

If you run a copy for anyone besides yourself, you decide how their data is handled, and privacy law
may apply to you. Using this code doesn't make you compliant with the GDPR or any other law, and this
page isn't legal advice.

### Tell people about your copy

Share something like this with your server, such as in a pinned message. Replace everything in
square brackets.

```
This server uses ry, a self-hosted music bot.

Run by:            [your name or username]
Contact:           [how to reach you about your data]
Hosted:            [for example, my own computer in the UK]
Who has access:    [everyone who can open the database or its backups]
History is kept:   [how long, and how it gets deleted]
Backups are kept:  [how many, where, and for how long]
Changes I've made: [anything different from the original code, or none]

Listening history is off unless you turn it on with .ry tracking on.
To have all your data deleted, contact me at the address above.
What the bot stores: https://github.com/denissogn/ry-bot/blob/main/PRIVACY.md
```

### Look after the data

- Keep the database, its backups and `.env` where only people who need them can open them.
- Decide how long to keep history. The bot never deletes it by age.
- Delete old backups on a schedule you can keep to, including copies in other places.
- Never publish the database or attach it to a bug report. The `.gitignore` keeps it out of Git.

### Remove one person's data

1. Stop the bot, and make a backup in case of a mistake.
2. Get their user ID. With **Developer Mode** on in Discord's settings, right-click their name and
   choose **Copy User ID**.
3. Open `data/ry.db` in a SQLite tool, such as [DB Browser for SQLite](https://sqlitebrowser.org), and run
   this with their ID in place of `123` each time:

   ```sql
   DELETE FROM plays          WHERE user_id = 123;
   DELETE FROM wishlist       WHERE user_id = 123;
   DELETE FROM suggestions    WHERE user_id = 123;
   DELETE FROM user_settings  WHERE user_id = 123;
   DELETE FROM battle_votes   WHERE user_id = 123;
   UPDATE battles        SET author = 'Someone', author_id = 0 WHERE author_id = 123;
   UPDATE verified_links SET added_by = 0 WHERE added_by = 123;
   ```

4. Save the changes, then run `VACUUM;` so the deleted rows don't linger in the file.
5. Delete the backup from step 1, and any older ones that hold their data.

Battles started in version 1 didn't record a user ID, so check the `author` column for their name too.
