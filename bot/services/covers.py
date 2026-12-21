"""Album covers from the Cover Art Archive, which is run by MusicBrainz."""

from typing import Optional

from bot.errors import ServiceError
from bot.services.http import HttpClient
from bot.services.musicbrainz import MusicBrainz

NAME = "The Cover Art Archive"


def address(album_id: str, size: str = "-500") -> str:
    """size is "-250", "-500", "-1200", or "" for the original upload."""
    return f"https://coverartarchive.org/release-group/{album_id}/front{size}"


class Covers:
    def __init__(self, http: HttpClient, musicbrainz: MusicBrainz) -> None:
        self._http = http
        self._mb = musicbrainz

    async def find(self, artist: str, album: str, year: Optional[int] = None) -> Optional[str]:
        """A cover's address, or None. Missing art never stops a command."""
        try:
            match = await self._mb.find_album(artist, album, year)
        except ServiceError:
            return None
        return await self.of(match.id) if match else None

    async def of(self, album_id: str, size: str = "-500") -> Optional[str]:
        url = address(album_id, size)
        try:
            return url if await self._http.exists(NAME, url) else None
        except ServiceError:
            return None

    async def download(self, url: str) -> bytes:
        return await self._http.get_image(NAME if "coverartarchive" in url else "Artwork", url)
