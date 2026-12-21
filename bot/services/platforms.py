"""Links to an album on other music sites."""

from dataclasses import dataclass
from typing import Iterable, Optional
from urllib.parse import quote, quote_plus, urlsplit

# name, domains that count as this site, search address
_SITES: tuple[tuple[str, tuple[str, ...], str], ...] = (
    ("Spotify", ("open.spotify.com",), "https://open.spotify.com/search/{path}"),
    ("Apple Music", ("music.apple.com",), "https://music.apple.com/search?term={query}"),
    ("YouTube Music", ("music.youtube.com",), "https://music.youtube.com/search?q={query}"),
    ("TIDAL", ("tidal.com", "listen.tidal.com"), "https://tidal.com/search?q={query}"),
    ("Deezer", ("deezer.com", "www.deezer.com"), "https://www.deezer.com/search/{path}"),
    ("Bandcamp", ("bandcamp.com",), "https://bandcamp.com/search?q={query}"),
    ("Discogs", ("discogs.com", "www.discogs.com"), "https://www.discogs.com/search/?q={query}&type=release"),
    ("AllMusic", ("allmusic.com", "www.allmusic.com"), "https://www.allmusic.com/search/albums/{path}"),
)


@dataclass(frozen=True)
class SiteLink:
    name: str
    url: str
    exact: bool


def _belongs(url: str, domains: tuple[str, ...]) -> bool:
    host = urlsplit(url).hostname or ""
    # Bandcamp gives each artist an address like artist.bandcamp.com.
    return host in domains or ("bandcamp.com" in domains and host.endswith(".bandcamp.com"))


def album_links(artist: str, album: str, recorded: Iterable[str]) -> list[SiteLink]:
    """A link for every site: the album page if MusicBrainz has it, else a search."""
    recorded = list(recorded)
    text = f"{artist} {album}"
    result = []
    for name, domains, search in _SITES:
        page = next((url for url in recorded if _belongs(url, domains)), None)
        fallback = search.format(path=quote(text, safe=""), query=quote_plus(text))
        result.append(SiteLink(name, page or fallback, page is not None))
    return result


def every_platform(track_id: Optional[str]) -> Optional[str]:
    """A free Odesli page listing one song on every streaming service."""
    return f"https://song.link/s/{quote(track_id)}" if track_id else None
