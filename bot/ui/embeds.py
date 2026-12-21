"""Everything the bot shows is built here, so it all looks the same.

The house style:
  title        the album, artist or page name. Clickable when there's a page.
  description  the artist in bold, then details
  small print  where information came from, or what couldn't be confirmed
  colour       taken from the cover, else the default colour
"""

from typing import Optional

import discord

import config
from bot.services.catalog import Album
from bot.services.musicbrainz import AlbumFacts
from bot.services.rym import RymLink
from bot.services.spotify import NowPlaying
from bot.utils.text import safe, shorten

_default_colour = config.DEFAULT_COLOUR


def set_default_colour(colour: int) -> None:
    """Called once at startup with the colour from .env."""
    global _default_colour
    _default_colour = colour


# ---- Building blocks -------------------------------------------------------
def base(
    title: Optional[str] = None, description: Optional[str] = None, *, url: Optional[str] = None,
    colour: Optional[int] = None, heading: Optional[str] = None, member: Optional[discord.abc.User] = None,
    thumbnail: Optional[str] = None, footer: Optional[str] = None,
) -> discord.Embed:
    embed = discord.Embed(
        title=shorten(title, 256) if title else None, description=description, url=url,
        colour=_default_colour if colour is None else colour,
    )
    if heading:
        embed.set_author(name=shorten(heading, 256), icon_url=member.display_avatar.url if member else None)
    if thumbnail:
        embed.set_thumbnail(url=thumbnail)
    if footer:
        embed.set_footer(text=footer)
    return embed


def small(text: str) -> str:
    """Discord's small grey text."""
    return f"-# {text}"


def lines(*parts: Optional[str]) -> str:
    """Join lines, skipping the ones that are None. Use "" for a blank line."""
    return "\n".join(part for part in parts if part is not None).strip("\n")


def facts_line(year: Optional[int], kind: Optional[str], genres: tuple[str, ...] = ()) -> Optional[str]:
    parts = [str(year) if year else None, kind, ", ".join(genres[:3]) or None]
    return " · ".join(part for part in parts if part) or None


def unconfirmed(link: RymLink) -> Optional[str]:
    """Small print for when the exact RYM page isn't known."""
    if link.exact:
        return None
    return small("RYM page not confirmed." + (" The suggested page may not exist." if link.suggested else ""))


# ---- Messages --------------------------------------------------------------
def message(title: str, text: Optional[str] = None) -> discord.Embed:
    """Errors, confirmations and empty lists all share this plain look."""
    return base(title, text)


# ---- Albums ----------------------------------------------------------------
def playing(
    member: discord.Member, music: NowPlaying, link: RymLink, colour: int, facts: Optional[AlbumFacts] = None,
    *, heading: Optional[str] = None, large: bool = True,
) -> discord.Embed:
    """The flagship card: what someone is listening to."""
    about = facts_line(facts.year, facts.kind, facts.genres) if facts else None
    embed = base(
        safe(music.album or music.song, 250),
        lines(
            f"**{safe(music.artist_names)}**",
            safe(music.song) if music.album else None,
            "" if about or not link.exact else None,
            small(f"{safe(about)} · MusicBrainz") if about else None,
            unconfirmed(link) if music.album else None,
            small("Spotify didn't share the album for this track.") if not music.album else None,
        ),
        url=link.url, colour=colour, heading=heading or f"{member.display_name} is listening to", member=member,
    )
    if music.cover_url:
        embed.set_image(url=music.cover_url) if large else embed.set_thumbnail(url=music.cover_url)
    return embed


def album(
    item: Album, link: RymLink, heading: str, cover: Optional[str], colour: int, note: Optional[str] = None,
    large: bool = True,
) -> discord.Embed:
    """A suggested album."""
    embed = base(
        safe(item.title, 250),
        lines(
            f"**{safe(item.artist)}**",
            facts_line(item.year, None, item.genres),
            "" if note or not link.exact else None,
            small(note) if note else None,
            unconfirmed(link),
        ),
        url=link.url, colour=colour, heading=heading,
    )
    if cover:
        embed.set_image(url=cover) if large else embed.set_thumbnail(url=cover)
    return embed
