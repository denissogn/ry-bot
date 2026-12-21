"""ListenBrainz: free, open listening data. Used for similar artists.

These results come from an experimental "labs" address. If it ever moves,
only this file needs to change.
"""

from dataclasses import dataclass

from bot.errors import ServiceError
from bot.services.http import DAY, HttpClient, RateLimiter

NAME = "ListenBrainz"
URL = "https://labs.api.listenbrainz.org/similar-artists/json"
# The name of the dataset to use, as published by ListenBrainz.
ALGORITHM = (
    "session_based_days_7500_session_300_contribution_5_"
    "threshold_10_limit_100_filter_True_skip_30"
)


@dataclass(frozen=True)
class SimilarArtist:
    id: str
    name: str
    comment: str  # e.g. "UK rock band", to tell apart artists sharing a name


class ListenBrainz:
    def __init__(self, http: HttpClient) -> None:
        self._http = http
        self._limiter = RateLimiter(0.5)

    async def similar_artists(self, artist_id: str) -> list[SimilarArtist]:
        """Artists often played in the same sitting, closest first."""
        data = await self._http.get_json(
            NAME, URL, {"artist_mbids": artist_id, "algorithm": ALGORITHM},
            keep_for=14 * DAY, limiter=self._limiter,
        )
        if not isinstance(data, list):
            raise ServiceError(NAME)
        rows = [r for r in data if r.get("artist_mbid") and r.get("name") and r["artist_mbid"] != artist_id]
        rows.sort(key=lambda row: -(row.get("score") or 0))
        return [SimilarArtist(r["artist_mbid"], r["name"], r.get("comment") or "") for r in rows]
