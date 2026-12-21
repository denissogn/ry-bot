# Changelog

Notable changes to ry. The layout is based on [Keep a Changelog](https://keepachangelog.com),
and version numbers follow [Semantic Versioning](https://semver.org).

## [2.0.0] - 2026-12-21

The first version published on GitHub.

### Added

**Albums and artists**
- `.ry tracklist`, `.ry label`, `.ry credits` and `.ry discography`, using MusicBrainz
- `.ry links`, for finding an album on other music sites
- `.ry setlink`, so the bot's owner and chosen editors can save the correct RYM page

**Discovery**
- `.ry obscure`, for hand-picked lesser-known albums
- `.ry anniversary`, for albums released on today's date
- `.ry roulette`, which takes a genre, year or decade
- `.ry dailychannel`, so administrators can have the album of the day posted automatically

**Listening history**
- Opt-in history with `.ry tracking`, off for everyone by default
- `.ry recent`, `.ry history`, `.ry topartists` and `.ry topalbums`, with 7, 30 and 90-day filters
- `.ry collage`, in 3x3, 5x5 and 7x7 sizes with optional captions
- `.ry privacy`, to choose who can see your history and wishlist
- `.ry deletehistory`, which asks for confirmation first

**Wishlist**
- `.ry shuffle`, to pick something you've saved
- Saving an album by typing its name, with suggestions for misspellings
- Viewing someone else's wishlist, if they've made it public

**Using the bot**
- Slash commands under `/ry` for every command
- Short names for many commands, and help for a single command such as `.ry help collage`
- Buttons for saving, showing the tracklist, and getting another suggestion

**Running the bot**
- Launchers for macOS, Windows and Linux
- `scripts/backup.py`, for copying the database safely while the bot is running
- Settings for the embed colour, daily post time, link editors, slash commands and database location
- Guides for hosting, commands and privacy
- The MIT licence

### Improved

- RYM links are also looked up on Wikidata. When no page is confirmed, the bot offers a search and a
  suggested page that is clearly marked as unconfirmed.
- Embeds were redesigned, and take their colour from the album cover.
- `.ry rec`, `.ry chart` and `.ry quiz` accept genres, years and decades.
- `.ry cover` replaces `.ry album`, and shows larger artwork when it's available. The old name still works.
- `.ry random` is now part of `.ry roulette`. The old name still works.
- Suggestions avoid albums you've been shown recently, and the album list is larger.
- Quizzes can be skipped or replayed by whoever started them, and battles can be ended early.
- Menus and page buttons only respond to the person who ran the command.
- Artist names can be found despite small spelling mistakes.
- Requests to music services are shared, retried and paused when a service is struggling.
- Starting a second copy by accident is blocked on macOS and Linux.

### Fixed

- Wikidata refusing requests with error 403. The bot now sends the contact address its rules
  require, and leaves Wikidata switched off when no contact is set.

### Upgrading from version 1

The database is upgraded the first time version 2 starts, after a copy is saved in
`data/backups/`. Wishlists, battles and past albums of the day are kept. Version 2 also needs
Pillow, which the launchers install.

## [1.0.0]

The original version. It was built before the project was on GitHub, so it has no release or
commit history here.

### Added

- `.ry` and `.ry @user`, showing what someone is playing with its cover and a RYM link
- `.ry artist`, `.ry who`, `.ry album` and `.ry lyrics`
- `.ry search`, `.ry chart` and `.ry genre`, linking to RYM
- `.ry random`, `.ry rec`, `.ry similar` and `.ry aotd`
- `.ry recommend`, `.ry quiz` and `.ry battle`
- `.ry save`, `.ry wishlist` and `.ry unsave`
- `.ry help`, `.ry ping` and `.ry info`
- Exact RYM links from MusicBrainz where recorded, with a RYM search as the fallback
- SQLite storage for wishlists, battles and saved lookups
- Cooldowns, request limits and plain-language error messages

### Improved

- `.ry artist` later gained support for an artist's name or an @mention.

[2.0.0]: https://github.com/denissogn/ry-bot/releases/tag/v2.0.0
