"""MusicBrainz: a free, open music encyclopedia. No key needed."""

import re
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Iterable, Optional

from bot.services.http import DAY, HttpClient, RateLimiter
from bot.utils.text import normalise, same_name, same_title, similarity, strip_edition

API = "https://musicbrainz.org/ws/2"
NAME = "MusicBrainz"
SITE = "https://musicbrainz.org"


# ---- What the rest of the bot receives -------------------------------------
@dataclass(frozen=True)
class ArtistMatch:
    id: str
    name: str
    certain: bool  # False when several artists share this name
    comment: str = ""  # e.g. "UK rock band"
    exact: bool = True  # False when this is only the closest spelling


@dataclass(frozen=True)
class AlbumMatch:
    id: str
    title: str
    artist: ArtistMatch
    artists: str  # everyone credited, as printed on the album
    year: Optional[int]
    kind: str  # Album, EP, Single, Live, Compilation...
    has_single: bool = False  # a single with the same name exists too


@dataclass(frozen=True)
class AlbumSearch:
    match: Optional[AlbumMatch]
    shared: bool = False  # the artist has several releases with this title
    artist: Optional[ArtistMatch] = None  # known even when the release isn't


@dataclass(frozen=True)
class AlbumFacts:
    id: str
    title: str
    year: Optional[int]
    released: str  # as much of the date as is known: 1993-05-17, 1993 or ""
    kind: str
    genres: tuple[str, ...]
    urls: tuple[str, ...]

    @property
    def page(self) -> str:
        return f"{SITE}/release-group/{self.id}"


@dataclass(frozen=True)
class Edition:
    id: str
    title: str
    comment: str
    released: str
    country: str
    formats: str
    labels: tuple[tuple[str, str], ...]  # (label, catalogue number)

    @property
    def description(self) -> str:
        parts = (self.released[:4], self.country, self.formats, self.comment)
        text = " ".join(part for part in parts if part)
        return text if text.endswith("edition") else f"{text} edition".strip()


@dataclass(frozen=True)
class Track:
    disc: int
    number: str
    title: str
    seconds: Optional[int]
    artists: str


@dataclass(frozen=True)
class EditionDetails:
    tracks: tuple[Track, ...]
    discs: int
    credits: dict[str, list[str]] = field(default_factory=dict)
    urls: tuple[str, ...] = ()


@dataclass(frozen=True)
class DiscographyItem:
    id: str
    title: str
    year: Optional[int]
    kind: str


# ---- Reading MusicBrainz's replies -----------------------------------------
def _date(item: dict[str, Any]) -> str:
    return item.get("first-release-date") or item.get("date") or ""


def _year(item: dict[str, Any]) -> Optional[int]:
    text = _date(item)[:4]
    return int(text) if text.isdigit() else None


def _kind(item: dict[str, Any]) -> str:
    """A release group's type. "Live" says more than "Album", so it wins."""
    secondary = item.get("secondary-types") or []
    return secondary[0] if secondary else item.get("primary-type") or "Release"


def _credit(item: dict[str, Any]) -> str:
    return "".join(
        (credit.get("name") or "") + (credit.get("joinphrase") or "") for credit in item.get("artist-credit") or []
    )


def _urls(item: dict[str, Any]) -> tuple[str, ...]:
    return tuple(
        relation["url"]["resource"]
        for relation in item.get("relations") or []
        if (relation.get("url") or {}).get("resource") and not relation.get("ended")
    )


def _quoted(text: str) -> str:
    """Quote text for MusicBrainz's search language."""
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _loosely(text: str) -> Optional[str]:
    """Words that may be misspelled: 'slowdve' also finds 'Slowdive'."""
    words = [word for word in re.findall(r"\w+", normalise(text)) if word not in ("and", "or", "not")]
    if not words:
        return None
    return "(" + " AND ".join(word + "~" if len(word) > 3 else word for word in words) + ")"


# Which relationship types belong under which heading in .ry credits.
_ROLES = {
    "producer": "Producer",
    "vocal": "Vocals",
    "performer": "Performer",
    "performing orchestra": "Performer",
    "composer": "Writers",
    "lyricist": "Writers",
    "writer": "Writers",
    "engineer": "Engineering",
    "recording": "Engineering",
    "sound": "Engineering",
    "programming": "Programming",
    "mix": "Mixing",
    "mastering": "Mastering",
    "arranger": "Arrangement",
    "instrument arranger": "Arrangement",
    "orchestrator": "Arrangement",
    "conductor": "Conductor",
    "remixer": "Remixing",
    "photography": "Artwork",
    "design/illustration": "Artwork",
    "graphic design": "Artwork",
    "art direction": "Artwork",
    "artwork": "Artwork",
    "illustration": "Artwork",
}
_ROLE_ORDER = (
    "Producer", "Writers", "Vocals", "Instruments", "Performer", "Programming", "Arrangement", "Conductor",
    "Engineering", "Mixing", "Mastering", "Remixing", "Artwork",
)


def _collect_credits(release: dict[str, Any]) -> dict[str, list[str]]:
    people: dict[str, dict[str, set[str]]] = {}

    def read(relations: Iterable[dict[str, Any]]) -> None:
        for relation in relations or ():
            work = relation.get("work")
            if work:
                read(work.get("relations"))
            artist = relation.get("artist")
            if not artist:
                continue
            kind = relation.get("type", "")
            details = set(relation.get("attributes") or []) - {"additional", "guest", "solo", "co", "minor"}
            if kind == "instrument":
                role = "Instruments"
            elif kind in _ROLES:
                role = _ROLES[kind]
                details = set()
            else:
                continue
            name = relation.get("target-credit") or artist.get("name")
            if name:
                people.setdefault(role, {}).setdefault(name, set()).update(details)

    read(release.get("relations"))
    for medium in release.get("media") or []:
        for track in medium.get("tracks") or []:
            read((track.get("recording") or {}).get("relations"))

    return {
        role: [f"{name} ({', '.join(sorted(details))})" if details else name for name, details in people[role].items()]
        for role in _ROLE_ORDER
        if role in people
    }


class MusicBrainz:
    def __init__(self, http: HttpClient) -> None:
        self._http = http
        self._limiter = RateLimiter(1.1)  # their rule: about one request a second

    async def _get(self, path: str, *, keep_days: int = 14, **params: Any) -> dict[str, Any]:
        return await self._http.get_json(
            NAME, f"{API}/{path}", {**params, "fmt": "json"}, keep_for=keep_days * DAY, limiter=self._limiter
        )

    # ---- Finding albums ----------------------------------------------------
    @staticmethod
    def _album(item: dict[str, Any], person: dict[str, Any], has_single: bool = False) -> AlbumMatch:
        return AlbumMatch(
            id=item["id"],
            title=item["title"],
            artist=ArtistMatch(person["id"], person["name"], True, person.get("disambiguation") or ""),
            artists=_credit(item) or person["name"],
            year=_year(item),
            kind=_kind(item),
            has_single=has_single,
        )

    async def search_album(
        self, artist: str, album: str, *, year: Optional[int] = None, song: Optional[str] = None
    ) -> AlbumSearch:
        """Find an album. There is only a match if exactly one entry clearly fits."""
        title = _quoted(strip_edition(album))
        data = await self._get(
            "release-group", limit=25,
            query=f"(releasegroup:{title} OR release:{title}) AND artist:{_quoted(artist)}",
        )

        named: list[tuple[dict[str, Any], dict[str, Any]]] = []
        editions: list[tuple[dict[str, Any], dict[str, Any]]] = []
        for item in data.get("release-groups", []):
            person = self._credited(item, artist)
            if person is None:
                continue
            if same_title(item.get("title", ""), album):
                named.append((item, person))
            elif any(same_title(release.get("title", ""), album) for release in item.get("releases") or []):
                editions.append((item, person))  # known under this name in one edition
        matches = named or editions

        has_single = any(item.get("primary-type") == "Single" for item, _ in matches)
        # Prefer a studio album, then an EP, then a single, then anything else.
        # Live albums and compilations count as "anything else".
        for wanted in ("Album", "EP", "Single", None):
            group = [
                match for match in matches
                if wanted is None
                or (match[0].get("primary-type") == wanted and not match[0].get("secondary-types"))
            ]
            shared = len(group) > 1  # e.g. Weezer has several albums called "Weezer"
            if shared and year is not None:
                group = [match for match in group if _year(match[0]) == year]
            if len(group) > 1 and song:
                group = await self._containing(song, artist, album, group)
            if shared and len(group) != 1:
                people = {person["id"]: person for _, person in matches}
                known = next(iter(people.values())) if len(people) == 1 else None
                return AlbumSearch(
                    None, shared=True,
                    artist=ArtistMatch(known["id"], known["name"], True, known.get("disambiguation") or "") if known else None,
                )
            if group:
                item, person = group[0]
                match = self._album(item, person, has_single and wanted != "Single")
                return AlbumSearch(match, shared, match.artist)
        return AlbumSearch(None)

    async def find_album(self, artist: str, album: str, year: Optional[int] = None) -> Optional[AlbumMatch]:
        return (await self.search_album(artist, album, year=year)).match

    @staticmethod
    def _credited(item: dict[str, Any], artist: str) -> Optional[dict[str, Any]]:
        """The credited artist with this name, if there is one."""
        credits = item.get("artist-credit") or []
        for credit in credits:
            person = credit.get("artist") or {}
            if person.get("id") and (
                same_name(person.get("name", ""), artist) or same_name(credit.get("name", ""), artist)
            ):
                return person
        # A collaboration can be written as one name, like "Nick Cave & Warren Ellis".
        if credits and same_name(_credit(item), artist):
            return credits[0].get("artist")
        return None

    async def _containing(
        self, song: str, artist: str, album: str, group: list[tuple[dict[str, Any], dict[str, Any]]]
    ) -> list[tuple[dict[str, Any], dict[str, Any]]]:
        """Of several albums with the same title, those that have this song."""
        data = await self._get(
            "recording", limit=50,
            query=f"recording:{_quoted(strip_edition(song))} AND artist:{_quoted(artist)} "
            f"AND release:{_quoted(strip_edition(album))}",
        )
        found = {
            (release.get("release-group") or {}).get("id")
            for recording in data.get("recordings", [])
            if same_title(recording.get("title", ""), song)
            for release in recording.get("releases") or []
        }
        return [match for match in group if match[0]["id"] in found]

    async def suggest_albums(self, artist: str, album: str, limit: int = 5) -> list[tuple[AlbumMatch, float]]:
        """Closest albums to something typed by hand, best first, with a 0-1 score."""
        title, name = _loosely(strip_edition(album)), _loosely(artist)
        if not title or not name:
            return []
        data = await self._get("release-group", query=f"releasegroup:{title} AND artist:{name}", limit=25)
        found: list[tuple[AlbumMatch, float]] = []
        for item in data.get("release-groups", []):
            people = [credit.get("artist") or {} for credit in item.get("artist-credit") or []]
            people = [person for person in people if person.get("id") and person.get("name")]
            if not people:
                continue
            person = max(people, key=lambda p: similarity(p["name"], artist))
            alike = (
                max(similarity(person["name"], artist), similarity(_credit(item), artist))
                + similarity(strip_edition(item.get("title", "")), strip_edition(album))
            ) / 2
            if alike >= 0.6:
                found.append((self._album(item, person), alike))
        order = {"Album": 0, "EP": 1}
        found.sort(key=lambda pair: (-round(pair[1], 2), order.get(pair[0].kind, 2)))
        return found[:limit]

    # ---- Finding artists ---------------------------------------------------
    async def find_artist(self, name: str, album: Optional[str] = None) -> Optional[ArtistMatch]:
        """Find an artist. Knowing an album tells apart artists who share a name."""
        if album:
            known = (await self.search_album(name, album)).artist
            if known is not None and same_name(known.name, name):
                return known

        data = await self._get("artist", query=f"artist:{_quoted(name)} OR alias:{_quoted(name)}", limit=10)
        artists = data.get("artists", [])
        found = [a for a in artists if same_name(a.get("name", ""), name)] or [
            a for a in artists
            if any(same_name(alias.get("name", ""), name) for alias in a.get("aliases") or [])
        ]
        if found:
            best = found[0]
            return ArtistMatch(best["id"], best["name"], len(found) == 1, best.get("disambiguation") or "")

        loose = _loosely(name)
        if loose is None:
            return None
        data = await self._get("artist", query=f"artist:{loose} OR alias:{loose}", limit=10)
        scored = [(similarity(a.get("name", ""), name), a) for a in data.get("artists", [])]
        if not scored:
            return None
        alike, best = max(scored, key=lambda pair: pair[0])
        if alike < 0.8:
            return None
        return ArtistMatch(best["id"], best["name"], False, best.get("disambiguation") or "", exact=False)

    # ---- Details -----------------------------------------------------------
    async def album_facts(self, album_id: str) -> AlbumFacts:
        data = await self._get(f"release-group/{album_id}", inc="artist-credits+genres+url-rels")
        genres = sorted(data.get("genres") or [], key=lambda genre: -(genre.get("count") or 0))
        return AlbumFacts(
            id=album_id,
            title=data.get("title", ""),
            year=_year(data),
            released=_date(data),
            kind=_kind(data),
            genres=tuple(genre["name"] for genre in genres[:4]),
            urls=_urls(data),
        )

    async def artist_urls(self, artist_id: str) -> tuple[str, ...]:
        return _urls(await self._get(f"artist/{artist_id}", inc="url-rels"))

    async def editions(self, album_id: str) -> list[Edition]:
        """Official pressings and digital releases of an album, oldest first."""
        data = await self._get("release", **{"release-group": album_id}, status="official", inc="labels+media", limit=100)
        result = []
        for item in data.get("releases", []):
            formats = [medium.get("format") for medium in item.get("media") or [] if medium.get("format")]
            labels = {
                (info["label"]["name"], info.get("catalog-number") or ""): None
                for info in item.get("label-info") or []
                if (info.get("label") or {}).get("name")
            }
            result.append(
                Edition(
                    id=item["id"],
                    title=item.get("title", ""),
                    comment=item.get("disambiguation") or "",
                    released=item.get("date") or "",
                    country=item.get("country") or "",
                    formats=" + ".join(dict.fromkeys(formats)),
                    labels=tuple(labels),
                )
            )
        result.sort(key=lambda edition: edition.released or "9999")
        return result

    @staticmethod
    def choose_edition(editions: list[Edition], album: str) -> Optional[Edition]:
        """The edition closest to the title Spotify shows, else the original."""
        extra = set(normalise(album).split()) - set(normalise(strip_edition(album)).split())
        if extra:
            def shared_words(edition: Edition) -> int:
                return len(extra & set(normalise(f"{edition.title} {edition.comment}").split()))
            best = max(editions, key=shared_words, default=None)
            if best is not None and shared_words(best):
                return best
        return editions[0] if editions else None

    async def edition_details(self, edition_id: str) -> EditionDetails:
        data = await self._get(
            f"release/{edition_id}",
            inc="recordings+artist-credits+artist-rels+url-rels+recording-level-rels+work-rels+work-level-rels",
        )
        media = data.get("media") or []
        album_artist = _credit(data)
        tracks = []
        for medium in media:
            for track in medium.get("tracks") or []:
                recording = track.get("recording") or {}
                length = track.get("length") or recording.get("length")
                artists = _credit(track) or _credit(recording)
                tracks.append(
                    Track(
                        disc=medium.get("position") or 1,
                        number=track.get("number") or str(track.get("position") or ""),
                        title=track.get("title") or recording.get("title") or "Untitled",
                        seconds=round(length / 1000) if length else None,
                        artists="" if same_name(artists, album_artist) else artists,
                    )
                )
        return EditionDetails(tuple(tracks), len(media), _collect_credits(data), _urls(data))

    async def discography(self, artist_id: str) -> list[DiscographyItem]:
        """Everything official by an artist, newest first."""
        items: list[DiscographyItem] = []
        for offset in range(0, 300, 100):
            data = await self._get(
                "release-group", artist=artist_id, limit=100, offset=offset, keep_days=7,
                **{"release-group-status": "website-default"},
            )
            items += [
                DiscographyItem(item["id"], item["title"], _year(item), _kind(item))
                for item in data.get("release-groups", [])
            ]
            if offset + 100 >= (data.get("release-group-count") or 0):
                break
        items.sort(key=lambda item: (item.year is None, -(item.year or 0), item.title.casefold()))
        return items

    async def well_known_albums(self, artist_id: str, limit: int = 6) -> list[AlbumMatch]:
        """An artist's studio albums, most voted-on first.

        MusicBrainz vote counts only decide the order. They are never shown.
        """
        data = await self._get(
            "release-group", artist=artist_id, type="album", inc="ratings+artist-credits", limit=100
        )
        albums = [
            item for item in data.get("release-groups", [])
            if item.get("primary-type") == "Album" and not item.get("secondary-types") and _year(item)
            and (item.get("artist-credit") or [{}])[0].get("artist")
        ]
        albums.sort(key=lambda item: -((item.get("rating") or {}).get("votes-count") or 0))
        return [self._album(item, item["artist-credit"][0]["artist"]) for item in albums[:limit]]

    # ---- Browsing ----------------------------------------------------------
    async def _browse(self, query: str, keep_days: int) -> list[tuple[AlbumMatch, int]]:
        """Studio albums matching a search, with how many editions each has.

        More editions usually means better known, so callers use it to skip
        entries that are too obscure to be useful.
        """
        data = await self._get(
            "release-group", query=f"{query} AND primarytype:album AND status:official", limit=100, keep_days=keep_days
        )
        result = []
        for item in data.get("release-groups", []):
            people = [credit.get("artist") or {} for credit in item.get("artist-credit") or []]
            if item.get("secondary-types") or not people or not people[0].get("id"):
                continue
            if normalise(people[0]["name"]) in ("various artists", "unknown"):
                continue
            result.append((self._album(item, people[0]), item.get("count") or len(item.get("releases") or [])))
        return result

    async def albums_tagged(
        self, genre: Optional[str], start: Optional[int], end: Optional[int]
    ) -> list[tuple[AlbumMatch, int]]:
        parts = ["releases:[3 TO 500]"]
        if genre:
            parts.append(f"tag:{_quoted(genre.lower())}")
        if start is not None:
            parts.append(f"firstreleasedate:[{start} TO {end}-12-31]")
        return await self._browse(" AND ".join(parts), keep_days=14)

    async def released_on(self, day: date) -> list[tuple[AlbumMatch, int]]:
        """Albums first released on this day of the year, most editions first."""
        suffix = f"-{day:%m-%d}"
        dates = " OR ".join(f'"{year}{suffix}"' for year in range(1950, day.year))
        found = [
            pair for pair in await self._browse(f"firstreleasedate:({dates}) AND releases:[4 TO 500]", keep_days=30)
        ]
        found.sort(key=lambda pair: -pair[1])
        return found
