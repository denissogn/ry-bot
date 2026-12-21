"""Pages of album details: tracklists, labels, credits, discographies."""

from typing import TYPE_CHECKING, Optional

import discord

from bot.errors import NotFound
from bot.services import rym
from bot.services.musicbrainz import ArtistMatch, DiscographyItem
from bot.services.spotify import NowPlaying
from bot.ui import embeds
from bot.ui.views import chunks
from bot.utils.text import count, join_within, safe, same_title, shorten

if TYPE_CHECKING:
    from bot.client import RyBot

TRACKS_PER_PAGE = 20
RELEASES_PER_PAGE = 12


def linked(text: str, url: str, limit: int = 80) -> str:
    """A clickable name. Square brackets would break the link, so they are swapped."""
    return f"[{safe(text, limit).replace('[', '(').replace(']', ')')}]({url})"


def clock(seconds: int) -> str:
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}:{minutes:02}:{seconds:02}" if hours else f"{minutes}:{seconds:02}"


async def _heading(bot: "RyBot", music: NowPlaying) -> tuple[str, Optional[str], int]:
    """Title, address and colour, shared by each page about the current album."""
    link = await bot.lookup.link(music)
    return safe(music.album or music.song, 250), link.url, await bot.colours.of(music.cover_url)


async def tracklist(bot: "RyBot", music: NowPlaying) -> list[discord.Embed]:
    match = await bot.lookup.require_album(music)
    edition = bot.musicbrainz.choose_edition(await bot.musicbrainz.editions(match.id), music.album or "")
    details = await bot.musicbrainz.edition_details(edition.id) if edition else None
    if edition is None or details is None or not details.tracks:
        raise NotFound(f"MusicBrainz doesn't have a tracklist for **{safe(music.album or '')}** yet.")

    title, url, colour = await _heading(bot, music)
    lengths = [track.seconds for track in details.tracks]
    total = clock(sum(length for length in lengths if length)) if all(lengths) else None
    footer = " · ".join(
        part for part in (count(len(details.tracks), "track"), total, edition.description, "MusicBrainz") if part
    )
    pages, disc = [], 0
    for group in chunks(details.tracks, TRACKS_PER_PAGE):
        lines = []
        for track in group:
            if details.discs > 1 and track.disc != disc:
                disc = track.disc
                lines.append(f"**Disc {disc}**")
            name = safe(track.title, 90)
            if same_title(track.title, music.song):
                name = f"**{name}**"  # what's playing now
            extra = f" · {safe(track.artists, 60)}" if track.artists else ""
            lines.append(f"`{shorten(track.number, 4):>2}` {name}{extra}" + (f" `{clock(track.seconds)}`" if track.seconds else ""))
        pages.append(
            embeds.base(
                title, f"**{safe(music.artist_names)}**\n\n" + "\n".join(lines), url=url, colour=colour,
                heading="Tracklist", thumbnail=music.cover_url, footer=footer,
            )
        )
    return pages


async def label(bot: "RyBot", music: NowPlaying) -> discord.Embed:
    match = await bot.lookup.require_album(music)
    editions = [edition for edition in await bot.musicbrainz.editions(match.id) if edition.labels]
    if not editions:
        raise NotFound(f"MusicBrainz doesn't list a label for **{safe(music.album or '')}** yet.")

    first = editions[0]
    original = [f"**{safe(name)}**" + (f" · {safe(number)}" if number else "") for name, number in first.labels]
    names = dict.fromkeys(name for name, _ in first.labels)
    others = list(dict.fromkeys(name for edition in editions[1:] for name, _ in edition.labels if name not in names))

    title, url, colour = await _heading(bot, music)
    embed = embeds.base(
        title, f"**{safe(music.artist_names)}**", url=url, colour=colour, heading="Record label",
        thumbnail=music.cover_url, footer="MusicBrainz",
    )
    embed.add_field(name="First released by", value="\n".join(original)[:1024], inline=False)
    embed.add_field(name="Edition", value=safe(first.description) or "Unknown", inline=False)
    if others:
        embed.add_field(name="Later editions", value=join_within([safe(name) for name in others], 1024), inline=False)
    return embed


async def credits(bot: "RyBot", music: NowPlaying) -> discord.Embed:
    match = await bot.lookup.require_album(music)
    editions = await bot.musicbrainz.editions(match.id)
    chosen = bot.musicbrainz.choose_edition(editions, music.album or "")
    # Credits are often filled in on only one edition, so try a couple more.
    order = [chosen, *[edition for edition in editions if edition != chosen][:2]] if chosen else []
    for edition in order:
        found = (await bot.musicbrainz.edition_details(edition.id)).credits
        if found:
            break
    else:
        raise NotFound(
            f"MusicBrainz doesn't have credits for **{safe(music.album or '')}** yet. "
            f"Anyone can [add them]({(await bot.musicbrainz.album_facts(match.id)).page})."
        )

    title, url, colour = await _heading(bot, music)
    embed = embeds.base(
        title, f"**{safe(music.artist_names)}**", url=url, colour=colour, heading="Credits",
        thumbnail=music.cover_url, footer=f"{edition.description} · MusicBrainz",
    )
    for role, people in found.items():
        embed.add_field(name=role, value=join_within([safe(person, 100) for person in people], 420), inline=False)
    return embed


_SECTIONS = {"Album": "Albums", "EP": "EPs", "Single": "Singles", "Live": "Live", "Compilation": "Compilations"}


def discography(
    artist: ArtistMatch, items: list[DiscographyItem], url: str, colour: Optional[int], cover: Optional[str],
    note: Optional[str],
) -> tuple[dict[str, list[discord.Embed]], dict[str, int]]:
    grouped: dict[str, list[DiscographyItem]] = {name: [] for name in (*_SECTIONS.values(), "Other")}
    for item in items:
        grouped[_SECTIONS.get(item.kind, "Other")].append(item)

    sections: dict[str, list[discord.Embed]] = {}
    totals: dict[str, int] = {}
    for name, entries in grouped.items():
        if not entries:
            continue
        totals[name] = len(entries)
        sections[name] = [
            embeds.base(
                safe(artist.name),
                embeds.lines(
                    embeds.small(note) if note else None,
                    *(
                        f"`{item.year or '????'}` {linked(item.title, rym.album_search(artist.name, item.title).search)}"
                        for item in group
                    ),
                ),
                url=url, colour=colour, heading=f"Discography · {name}", thumbnail=cover,
                footer=f"{count(len(entries), 'release')} · MusicBrainz · Titles search RYM",
            )
            for group in chunks(entries, RELEASES_PER_PAGE)
        ]
    return sections, totals
