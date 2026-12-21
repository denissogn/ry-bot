"""Wikidata: the open database behind Wikipedia. It records RYM page addresses.

Since September 2026 Wikimedia refuses (error 403) any app whose requests don't
say who runs it. So this service is only used when CONTACT is set in .env, and
it stays quiet otherwise. That is their published rule, and the fix is to follow
it: https://foundation.wikimedia.org/wiki/Policy:Wikimedia_Foundation_User-Agent_Policy
"""

import re
from typing import Iterable, Optional

from bot.services.http import DAY, HttpClient, RateLimiter

NAME = "Wikidata"
QUERY_URL = "https://query.wikidata.org/sparql"
API_URL = "https://www.wikidata.org/w/api.php"

ARTIST_ID = "P5404"  # Rate Your Music artist ID
RELEASE_ID = "P8392"  # Rate Your Music release ID
# P9173 is "Rate Your Music genre ID".
GENRE_QUERY = """
SELECT ?slug ?label (GROUP_CONCAT(DISTINCT ?alt; separator="|") AS ?alts) WHERE {
  ?item wdt:P9173 ?slug ; rdfs:label ?label .
  FILTER(LANG(?label) = "en")
  OPTIONAL { ?item skos:altLabel ?alt . FILTER(LANG(?alt) = "en") }
} GROUP BY ?slug ?label
"""


class Wikidata:
    def __init__(self, http: HttpClient, contact: str) -> None:
        self._http = http
        self._limiter = RateLimiter(0.5)
        self.enabled = bool(contact)

    async def identifier(self, urls: Iterable[str], prop: str) -> Optional[str]:
        """One RYM identifier, read from the Wikidata page among these links."""
        if not self.enabled:
            return None
        for url in urls:
            match = re.fullmatch(r"https?://www\.wikidata\.org/(?:wiki|entity)/(Q\d+)", url)
            if not match:
                continue
            data = await self._http.get_json(
                NAME, API_URL,
                {"action": "wbgetclaims", "entity": match[1], "property": prop, "format": "json"},
                keep_for=14 * DAY, limiter=self._limiter,
            )
            values = [
                claim["mainsnak"]["datavalue"]["value"]
                for claim in (data.get("claims") or {}).get(prop, [])
                if claim.get("rank") != "deprecated" and "datavalue" in claim.get("mainsnak", {})
            ]
            if values:
                return values[0]
        return None

    async def genres(self) -> list[tuple[str, str, list[str]]]:
        """Every RYM genre on record, as (address name, label, other names)."""
        if not self.enabled:
            return []
        data = await self._http.get_json(
            NAME, QUERY_URL, {"query": GENRE_QUERY, "format": "json"},
            keep_for=30 * DAY, limiter=self._limiter, timeout=45,
        )
        return [
            (
                row["slug"]["value"],
                row["label"]["value"],
                [name for name in row.get("alts", {}).get("value", "").split("|") if name],
            )
            for row in data["results"]["bindings"]
        ]
