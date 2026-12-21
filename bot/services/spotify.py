"""Reads what a member is playing from their Discord profile. No Spotify API."""

from dataclasses import dataclass
from typing import Optional
from urllib.parse import quote

import discord

from bot.errors import NotFound, NotListening


@dataclass(frozen=True)
class NowPlaying:
    song: str
    artists: tuple[str, ...]
    album: Optional[str]  # None when Spotify didn't send it
    cover_url: Optional[str]
    track_url: Optional[str]
    track_id: Optional[str] = None
    started: Optional[float] = None  # when this play began, as a Unix time
    duration: Optional[float] = None  # length of the song in seconds

    @property
    def artist(self) -> str:
        """The main artist, used for searching."""
        return self.artists[0]

    @property
    def artist_names(self) -> str:
        return ", ".join(self.artists)


def now_playing(member: discord.Member) -> Optional[NowPlaying]:
    for activity in member.activities:
        if isinstance(activity, discord.Spotify):
            artists = tuple(a.strip() for a in (activity.artist or "").split(";") if a.strip())
            if not artists:
                continue  # a podcast or audiobook, not music
            try:
                started: Optional[float] = activity.start.timestamp()
                duration: Optional[float] = activity.duration.total_seconds()
            except (KeyError, TypeError, ValueError):
                started = duration = None  # Discord didn't send the times
            return NowPlaying(
                song=activity.title or "Unknown song",
                artists=artists,
                album=activity.album or None,
                cover_url=activity.album_cover_url or None,
                track_url=activity.track_url if activity.track_id else None,
                track_id=activity.track_id or None,
                started=started,
                duration=duration,
            )
    return None


def require_now_playing(member: discord.Member, *, is_self: bool = True) -> NowPlaying:
    playing = now_playing(member)
    if playing is None:
        raise NotListening(member, is_self)
    return playing


def require_album(member: discord.Member) -> NowPlaying:
    """Like require_now_playing, for commands that can't do anything without an album."""
    playing = require_now_playing(member)
    if not playing.album:
        raise NotFound("Spotify didn't share the album for this track.")
    return playing


def search_url(artist: str, album: str) -> str:
    return "https://open.spotify.com/search/" + quote(f"{artist} {album}", safe="")
