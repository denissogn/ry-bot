"""Turns Spotify status updates into a listening history.

Only people who ran ".ry tracking on" are followed. Everyone else's updates are
dropped before they get here.

When does something count as a play?
  - After 30 seconds of listening, or half the song if that is shorter.
  - Only time while the song is really playing counts. Paused time doesn't.
  - Playing a song again from the start is a new play.
  - Discord often repeats the same update. Repeats never count twice.
"""

import asyncio
import logging
from dataclasses import dataclass, field
from typing import Optional

import config
from bot.database.db import Database
from bot.services.spotify import NowPlaying
from bot.utils.text import album_key, normalise

log = logging.getLogger("ry.history")

START_ZONE = 10  # this close to the beginning means "from the start"
LONG_BREAK = 60 * 60  # coming back to a paused song after this is a new play


def _track_key(music: NowPlaying) -> str:
    return music.track_id or f"{normalise(music.artist)}|{normalise(music.song)}"


@dataclass
class Session:
    """One play of one song, while it is happening."""

    music: NowPlaying
    key: str
    began: float
    ends: Optional[float]
    seen: float  # when listening time was last added up
    from_start: bool
    listened: float = 0
    playing: bool = True
    recorded: bool = False
    paused_at: float = 0

    @property
    def needed(self) -> float:
        duration = self.music.duration
        return min(config.MIN_LISTEN_SECONDS, duration / 2) if duration else config.MIN_LISTEN_SECONDS

    def add_time(self, now: float) -> None:
        if self.playing:
            # If Discord never says that the song stopped, don't count past its end.
            until = min(now, self.ends) if self.ends else now
            self.listened += max(0, until - self.seen)
        self.seen = max(self.seen, now)


@dataclass
class HistoryTracker:
    db: Database
    enabled: set[int] = field(default_factory=set)
    _sessions: dict[int, Session] = field(default_factory=dict)
    _lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    async def load(self) -> None:
        self.enabled = await self.db.tracked_users()

    async def turn_on(self, user_id: int) -> None:
        await self.db.set_user_setting(user_id, "tracking", True)
        self.enabled.add(user_id)

    async def turn_off(self, user_id: int) -> None:
        """Stops at once. A song still playing is not recorded."""
        async with self._lock:
            self.enabled.discard(user_id)
            self._sessions.pop(user_id, None)
            await self.db.set_user_setting(user_id, "tracking", False)

    async def forget(self, user_id: int) -> int:
        """Delete everything recorded, including the song in progress."""
        async with self._lock:
            session = self._sessions.get(user_id)
            if session is not None:
                session.recorded = True  # this play has been dealt with
            return await self.db.delete_plays(user_id)

    async def observe(self, user_id: int, music: Optional[NowPlaying], now: float) -> None:
        """Take in what someone is playing at this moment."""
        async with self._lock:
            if user_id not in self.enabled:
                return
            session = self._sessions.get(user_id)
            if session is not None:
                idle = 0 if session.playing else now - session.paused_at
                session.add_time(now)
                await self._record_if_due(user_id, session)
                if music is None:
                    if session.playing:
                        session.playing, session.paused_at = False, now
                    return
                if not self._is_new_play(session, music, now, idle):
                    # The same play: resumed, skipped forward, or just a repeat update.
                    session.playing = True
                    session.music = music
                    if music.started is not None and music.duration is not None:
                        session.ends = music.started + music.duration
                    return
            if music is None:
                return
            began = music.started if music.started is not None else now
            self._sessions[user_id] = Session(
                music=music, key=_track_key(music), began=began,
                ends=began + music.duration if music.duration else None,
                seen=now, from_start=now - began < START_ZONE,
            )

    @staticmethod
    def _is_new_play(session: Session, music: NowPlaying, now: float, idle: float) -> bool:
        if _track_key(music) != session.key or idle > LONG_BREAK:
            return True
        # Same song. It is a new play only if it has gone back to the beginning,
        # which Discord shows as a new start time close to now.
        if music.started is None or abs(music.started - session.began) < 5:
            return False
        return now - music.started < START_ZONE

    async def tick(self, now: float) -> None:
        """Called every few seconds, so plays are saved while they happen."""
        async with self._lock:
            for user_id, session in list(self._sessions.items()):
                session.add_time(now)
                await self._record_if_due(user_id, session)

    async def _record_if_due(self, user_id: int, session: Session) -> None:
        if session.recorded or session.listened < session.needed:
            return
        session.recorded = True
        music = session.music
        # If the bot joined halfway through, it may have been restarted during a
        # play it already saved, so look further back for the same song.
        window = 5 if session.from_start else int(music.duration or 0) + 900
        await self.db.add_play(
            user_id,
            {
                "track_key": session.key,
                "song": music.song,
                "artist": music.artist,
                "artists": music.artist_names,
                "artist_key": normalise(music.artist),
                "album": music.album,
                "album_key": album_key(music.artist, music.album) if music.album else None,
                "cover_url": music.cover_url,
                "spotify_url": music.track_url,
                "duration": int(music.duration) if music.duration else None,
                "played_at": int(session.began),
            },
            window,
        )
