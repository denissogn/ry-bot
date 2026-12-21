# Command reference

Typed commands start with `.ry`. Each has a slash command that does the same thing.

`[ ]` can be left out. `< >` is needed. Don't type the brackets.

## Spotify

What people are playing.

| Typed | Slash | What it does | Short names |
| --- | --- | --- | --- |
| `.ry [@user]` | `/ry music now` | See what you, or someone else, is playing |  |
| `.ry artist [artist or @user]` | `/ry music artist` | Link to your current artist, someone else's, or any artist by name |  |
| `.ry who` | `/ry music who` | See who's listening in this server | `listening` |
| `.ry lyrics` | `/ry music lyrics` | Find lyrics for the current song | `ly` |

## Album

About the current album.

| Typed | Slash | What it does | Short names |
| --- | --- | --- | --- |
| `.ry cover` | `/ry album cover` | Show the album cover as large as possible | `album` `art` |
| `.ry tracklist` | `/ry album tracklist` | List the songs on the current album | `tracks` `tl` |
| `.ry label` | `/ry album label` | Show the current album's record label |  |
| `.ry credits` | `/ry album credits` | Show who made the current album |  |
| `.ry discography [artist]` | `/ry album discography` | Browse an artist's releases | `disco` |
| `.ry links` | `/ry album links` | Find the current album on other music sites | `platforms` |
| `.ry setlink <RYM address or remove>` | `/ry album setlink` | Save the correct RYM page for the current album |  |

- **.ry setlink**: Only the bot's owner and people listed in LINK_EDITORS can use this, because it changes the link for everyone. An artist page works too, and is saved for the current artist.

## Discovery

Find something new.

| Typed | Slash | What it does | Short names |
| --- | --- | --- | --- |
| `.ry rec [genre] [year or decade]` | `/ry discover rec` | Get a recommendation | `r` |
| `.ry roulette [genre] [year or decade]` | `/ry discover roulette` | Spin for a random album | `random` |
| `.ry obscure [genre] [year or decade]` | `/ry discover obscure` | Get a lesser-known album |  |
| `.ry anniversary` | `/ry discover anniversary` | Find albums released on today's date | `onthisday` |
| `.ry similar` | `/ry discover similar` | Find artists like the one you're playing | `sim` |
| `.ry aotd` | `/ry discover aotd` | See the album of the day |  |
| `.ry search <query>` | `/ry discover search` | Search RYM for an album or artist | `s` |
| `.ry chart [genre] [year or decade]` | `/ry discover chart` | Open a RYM album chart | `charts` |
| `.ry genre <genre>` | `/ry discover genre` | Open a genre on RYM | `g` |

- **.ry rec**: On its own, it's based on the artist you're playing. With a genre, year or decade it doesn't need Spotify.
- **.ry obscure**: These are hand-picked. No free service shares dependable popularity numbers, so none are used.
- **.ry chart**: On its own, it opens this year's chart. Without a year, a genre's chart covers all time.

## History

Your own listening, if you turn it on.

| Typed | Slash | What it does | Short names |
| --- | --- | --- | --- |
| `.ry tracking <on or off>` | `/ry history tracking` | Turn your listening history on or off |  |
| `.ry privacy [history or wishlist] [public or private]` | `/ry bot privacy` | Choose who can see your history and wishlist |  |
| `.ry deletehistory` | `/ry history delete` | Erase your listening history | `clearhistory` |
| `.ry recent [7d, 30d, 90d or all] [@user]` | `/ry history recent` | See recently played songs | `rc` |
| `.ry history [7d, 30d, 90d or all] [@user]` | `/ry history albums` | See recently played albums | `recentalbums` |
| `.ry topalbums [7d, 30d, 90d or all] [@user]` | `/ry history topalbums` | See your most played albums | `tb` |
| `.ry topartists [7d, 30d, 90d or all] [@user]` | `/ry history topartists` | See your most played artists | `ta` |
| `.ry collage [3x3, 5x5 or 7x7] [7d, 30d, 90d or all] [captions]` | `/ry history collage` | Make a picture of your most played albums |  |

- **.ry tracking**: Off unless you turn it on. A song counts after 30 seconds of listening, or half its length if that's shorter. Only counts songs played while the bot was online and could see your Spotify status.
- **.ry recent** and the other history commands: Your history is private, so typed commands reply in your direct messages and slash commands reply invisibly. Change that with `.ry privacy history public`. You can only see other people's if they've made it public.

## Wishlist

Albums to come back to.

| Typed | Slash | What it does | Short names |
| --- | --- | --- | --- |
| `.ry save [artist - album]` | `/ry wishlist save` | Save an album to your wishlist | `add` |
| `.ry wishlist [@user]` | `/ry wishlist view` | See your saved albums, or someone else's | `wl` |
| `.ry shuffle` | `/ry wishlist shuffle` | Pick something from your wishlist | `pick` |
| `.ry unsave <album or #number>` | `/ry wishlist remove` | Remove an album from your wishlist | `remove` |

- **.ry save**: On its own, it saves what you're playing.
- **.ry wishlist**: You can see someone else's if they've run `.ry privacy wishlist public`.

## Social

With other people.

| Typed | Slash | What it does | Short names |
| --- | --- | --- | --- |
| `.ry recommend @user` | `/ry social recommend` | Share your current album with someone | `share` |
| `.ry quiz [genre] [year or decade]` | `/ry social quiz` | Guess the album from its cover |  |
| `.ry battle <album 1> \| <album 2>` | `/ry social battle` | Start a vote between two albums | `vs` |

- **.ry quiz**: Everyone in the channel gets one guess. Only the person who started it can skip or play again.
- **.ry battle**: Runs for 24 hours. Including the artist finds the right covers. Only the person who started it, or a moderator, can end it early.

## Server

For administrators.

| Typed | Slash | What it does | Short names |
| --- | --- | --- | --- |
| `.ry dailychannel [#channel or off]` | `/ry bot dailychannel` | Post the album of the day in a channel |  |

- **.ry dailychannel**: For server administrators. On its own, it shows the current setting.

## Utility

About the bot.

| Typed | Slash | What it does | Short names |
| --- | --- | --- | --- |
| `.ry help [command]` | `/ry bot help` | Show every command, or explain one | `h` `commands` |
| `.ry ping` | `/ry bot ping` | Check the bot's response time |  |
| `.ry info` | `/ry bot info` | About this bot | `about` |

## Filters

Commands that take a genre, year or decade accept them in any order.

| You type | It means |
| --- | --- |
| `shoegaze` | That genre |
| `1997` | That year |
| `1990s` or `90s` | That decade |
| `trip hop 90s` | Both |

History commands accept `7d`, `30d`, `90d` or `all`.
