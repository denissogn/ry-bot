"""The hand-picked albums in data/albums.json."""

import difflib
import json
import random
from dataclasses import dataclass
from pathlib import Path
from typing import Collection, Optional

from bot.utils.filters import Filters
from bot.utils.text import album_key, normalise, same_name


@dataclass(frozen=True)
class Album:
    artist: str
    title: str
    year: Optional[int] = None
    genres: tuple[str, ...] = ()
    obscure: bool = False
    mbid: Optional[str] = None  # MusicBrainz's number for it, when it came from there

    @property
    def key(self) -> str:
        return album_key(self.artist, self.title)


class AlbumCatalog:
    def __init__(self, path: Path) -> None:
        rows = json.loads(path.read_text(encoding="utf-8"))
        self.albums = [
            Album(
                row["artist"], row["album"], row.get("year"), tuple(row.get("genres", ())), bool(row.get("obscure"))
            )
            for row in rows
        ]
        if len(self.albums) < 4:
            raise ValueError("data/albums.json needs at least 4 albums")
        self._by_key = {album.key: album for album in self.albums}
        self.genres = sorted({genre for album in self.albums for genre in album.genres})

    def __len__(self) -> int:
        return len(self.albums)

    def get(self, key: str) -> Optional[Album]:
        return self._by_key.get(key)

    def by_artist(self, artist: str) -> list[Album]:
        return [album for album in self.albums if same_name(album.artist, artist)]

    def by_title(self, title: str) -> list[Album]:
        return [album for album in self.albums if normalise(album.title) == normalise(title)]

    def pick(self, avoid: Collection[str] = (), rng: Optional[random.Random] = None) -> Album:
        """A random album, skipping the keys in `avoid` while others remain."""
        fresh = [album for album in self.albums if album.key not in avoid]
        return (rng or random).choice(fresh or self.albums)

    def matching(self, filters: Filters, *, obscure: Optional[bool] = None) -> list[Album]:
        """"rock" also matches "Indie Rock", but not the other way round."""
        wanted = f" {normalise(filters.genre)} " if filters.genre else None
        return [
            album for album in self.albums
            if filters.includes(album.year)
            and (obscure is None or album.obscure == obscure)
            and (wanted is None or any(wanted in f" {normalise(genre)} " for genre in album.genres))
        ]

    def closest_genre(self, name: str) -> Optional[str]:
        """Fixes small slips: 'hiphop' and 'shoegase' both find their genre."""
        by_name = {normalise(genre): genre for genre in self.genres}
        close = difflib.get_close_matches(normalise(name), by_name, n=1, cutoff=0.8)
        return by_name[close[0]] if close else None

    def sharing_genre(self, artist: str) -> list[Album]:
        """Albums by other artists that share a genre with this one."""
        genres = {genre for album in self.by_artist(artist) for genre in album.genres}
        return [
            album for album in self.albums
            if genres & set(album.genres) and not same_name(album.artist, artist)
        ]

    def decoys(self, answer: Album, count: int = 3) -> list[Album]:
        """Believable wrong answers: other artists, with similar genres and years first."""
        others = [album for album in self.albums if not same_name(album.artist, answer.artist)]
        random.shuffle(others)

        def distance(album: Album) -> int:
            different_genre = not set(album.genres) & set(answer.genres)
            return 20 * different_genre + min(abs((album.year or 0) - (answer.year or 0)), 40) // 5

        others.sort(key=distance)
        chosen: list[Album] = []
        for album in others:
            if all(not same_name(album.artist, other.artist) for other in chosen):
                chosen.append(album)
            if len(chosen) == count:
                break
        return chosen
