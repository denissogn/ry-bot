"""All reading and writing of saved data. Only this folder contains SQL."""

import json
import logging
import time
from pathlib import Path
from typing import Any, Iterable, Optional

import aiosqlite

from bot.database import migrations

log = logging.getLogger("ry.database")
SCHEMA_FILE = Path(__file__).with_name("schema.sql")


def _now() -> int:
    return int(time.time())


class Database:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._db: Optional[aiosqlite.Connection] = None

    async def connect(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._db = await aiosqlite.connect(self.path)
        self._db.row_factory = aiosqlite.Row
        await self._db.execute("PRAGMA journal_mode = WAL")
        await self._db.execute("PRAGMA foreign_keys = ON")

        existing = await self._one("SELECT COUNT(*) FROM sqlite_master WHERE type = 'table' AND name = 'wishlist'")
        old = await migrations.version(self._db)
        if old > migrations.LATEST:
            raise RuntimeError(f"{self.path.name} was made by a newer version of this bot. Update the bot to use it.")
        if existing and existing[0] and old < migrations.LATEST:
            copy = await migrations.backup(self._db, self.path)
            log.info("Updating your saved data. A copy is in %s", copy)
        await self._db.executescript(SCHEMA_FILE.read_text(encoding="utf-8"))
        await migrations.migrate(self._db)

        await self._db.execute("DELETE FROM api_cache WHERE expires_at < ?", (_now(),))
        await self._db.execute("DELETE FROM rym_links WHERE expires_at < ?", (_now(),))
        await self._db.execute("DELETE FROM suggestions WHERE shown_at < ?", (_now() - 120 * 86400,))
        await self._db.commit()

    async def close(self) -> None:
        if self._db is not None:
            await self._db.close()
            self._db = None

    # ---- Helpers -----------------------------------------------------------
    @property
    def db(self) -> aiosqlite.Connection:
        if self._db is None:
            raise RuntimeError("The database isn't connected")
        return self._db

    async def _one(self, sql: str, *values: Any) -> Optional[aiosqlite.Row]:
        async with self.db.execute(sql, values) as cursor:
            return await cursor.fetchone()

    async def _all(self, sql: str, *values: Any) -> list[aiosqlite.Row]:
        async with self.db.execute(sql, values) as cursor:
            return list(await cursor.fetchall())

    async def _write(self, sql: str, *values: Any) -> aiosqlite.Cursor:
        cursor = await self.db.execute(sql, values)
        await self.db.commit()
        return cursor

    # ---- Small facts the bot remembers about itself ------------------------
    async def meta(self, key: str) -> Optional[str]:
        row = await self._one("SELECT value FROM meta WHERE key = ?", key)
        return row["value"] if row else None

    async def set_meta(self, key: str, value: str) -> None:
        await self._write("INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)", key, value)

    # ---- Personal settings -------------------------------------------------
    async def user_settings(self, user_id: int) -> dict[str, bool]:
        row = await self._one("SELECT * FROM user_settings WHERE user_id = ?", user_id)
        names = ("tracking", "public_history", "public_wishlist")
        return {name: bool(row[name]) if row else False for name in names}

    async def set_user_setting(self, user_id: int, name: str, value: bool) -> None:
        if name not in ("tracking", "public_history", "public_wishlist"):
            raise ValueError(name)
        await self._write(
            f"INSERT INTO user_settings (user_id, {name}) VALUES (?, ?) "
            f"ON CONFLICT (user_id) DO UPDATE SET {name} = excluded.{name}",
            user_id, int(value),
        )

    async def tracked_users(self) -> set[int]:
        return {row["user_id"] for row in await self._all("SELECT user_id FROM user_settings WHERE tracking = 1")}

    # ---- Wishlist ----------------------------------------------------------
    async def save_album(
        self, user_id: int, key: str, album: str, artist: str,
        cover_url: Optional[str], spotify_url: Optional[str],
    ) -> bool:
        """Returns False if the album was already saved."""
        cursor = await self._write(
            "INSERT OR IGNORE INTO wishlist "
            "(user_id, album_key, album, artist, cover_url, spotify_url, saved_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            user_id, key, album, artist, cover_url, spotify_url, _now(),
        )
        return cursor.rowcount > 0

    async def wishlist(self, user_id: int) -> list[aiosqlite.Row]:
        return await self._all("SELECT * FROM wishlist WHERE user_id = ? ORDER BY id DESC", user_id)

    async def wishlist_size(self, user_id: int) -> int:
        row = await self._one("SELECT COUNT(*) FROM wishlist WHERE user_id = ?", user_id)
        return row[0] if row else 0

    async def remove_album(self, user_id: int, row_id: int) -> None:
        await self._write("DELETE FROM wishlist WHERE user_id = ? AND id = ?", user_id, row_id)

    # ---- Listening history -------------------------------------------------
    async def add_play(self, user_id: int, play: dict[str, Any], window: int) -> bool:
        """Record a play, unless the same track is already recorded within
        `window` seconds before it. Returns False if it was."""
        same = await self._one(
            "SELECT 1 FROM plays WHERE user_id = ? AND track_key = ? AND played_at BETWEEN ? AND ?",
            user_id, play["track_key"], play["played_at"] - window, play["played_at"] + 5,
        )
        if same:
            return False
        names = (
            "track_key", "song", "artist", "artists", "artist_key", "album", "album_key",
            "cover_url", "spotify_url", "duration", "played_at",
        )
        await self._write(
            f"INSERT INTO plays (user_id, {', '.join(names)}) VALUES (?{', ?' * len(names)})",
            user_id, *(play[name] for name in names),
        )
        return True

    async def recent_plays(self, user_id: int, since: int, limit: int) -> list[aiosqlite.Row]:
        return await self._all(
            "SELECT * FROM plays WHERE user_id = ? AND played_at >= ? ORDER BY played_at DESC, id DESC LIMIT ?",
            user_id, since, limit,
        )

    async def recent_albums(self, user_id: int, since: int, limit: int) -> list[aiosqlite.Row]:
        """Albums by when they were last played. SQLite takes the other columns
        from the row that holds the MAX."""
        return await self._all(
            "SELECT album, artist, album_key, cover_url, spotify_url, COUNT(*) AS plays, MAX(played_at) AS last "
            "FROM plays WHERE user_id = ? AND played_at >= ? AND album_key IS NOT NULL "
            "GROUP BY album_key ORDER BY last DESC LIMIT ?",
            user_id, since, limit,
        )

    async def top_albums(self, user_id: int, since: int, limit: int) -> list[aiosqlite.Row]:
        return await self._all(
            "SELECT album, artist, album_key, cover_url, spotify_url, COUNT(*) AS plays, MAX(played_at) AS last "
            "FROM plays WHERE user_id = ? AND played_at >= ? AND album_key IS NOT NULL "
            "GROUP BY album_key ORDER BY plays DESC, last DESC LIMIT ?",
            user_id, since, limit,
        )

    async def top_artists(self, user_id: int, since: int, limit: int) -> list[aiosqlite.Row]:
        return await self._all(
            "SELECT artist, artist_key, cover_url, COUNT(*) AS plays, COUNT(DISTINCT album_key) AS albums, "
            "MAX(played_at) AS last FROM plays WHERE user_id = ? AND played_at >= ? "
            "GROUP BY artist_key ORDER BY plays DESC, last DESC LIMIT ?",
            user_id, since, limit,
        )

    async def play_count(self, user_id: int, since: int = 0) -> int:
        row = await self._one("SELECT COUNT(*) FROM plays WHERE user_id = ? AND played_at >= ?", user_id, since)
        return row[0] if row else 0

    async def delete_plays(self, user_id: int) -> int:
        return (await self._write("DELETE FROM plays WHERE user_id = ?", user_id)).rowcount

    # ---- Suggestions -------------------------------------------------------
    async def suggested(self, user_id: int, days: int) -> set[str]:
        rows = await self._all(
            "SELECT album_key FROM suggestions WHERE user_id = ? AND shown_at >= ?", user_id, _now() - days * 86400
        )
        return {row["album_key"] for row in rows}

    async def add_suggestion(self, user_id: int, key: str) -> None:
        await self._write(
            "INSERT OR REPLACE INTO suggestions (user_id, album_key, shown_at) VALUES (?, ?, ?)",
            user_id, key, _now(),
        )

    # ---- Battles -----------------------------------------------------------
    async def create_battle(
        self, channel_id: int, author: str, author_id: int, albums: tuple[str, str], urls: tuple[str, str],
        covers: tuple[Optional[str], Optional[str]], ends_at: int,
    ) -> int:
        cursor = await self._write(
            "INSERT INTO battles (channel_id, author, author_id, album_1, album_2, url_1, url_2, "
            "cover_1, cover_2, ends_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            channel_id, author, author_id, *albums, *urls, *covers, ends_at,
        )
        assert cursor.lastrowid is not None
        return cursor.lastrowid

    async def set_battle_message(self, battle_id: int, message_id: int) -> None:
        await self._write("UPDATE battles SET message_id = ? WHERE id = ?", message_id, battle_id)

    async def battle(self, battle_id: int) -> Optional[aiosqlite.Row]:
        return await self._one("SELECT * FROM battles WHERE id = ?", battle_id)

    async def finished_battles(self) -> list[aiosqlite.Row]:
        return await self._all("SELECT * FROM battles WHERE closed = 0 AND ends_at <= ?", _now())

    async def close_battle(self, battle_id: int) -> None:
        await self._write("UPDATE battles SET closed = 1 WHERE id = ?", battle_id)

    async def delete_battle(self, battle_id: int) -> None:
        await self._write("DELETE FROM battles WHERE id = ?", battle_id)

    async def vote(self, battle_id: int, user_id: int, choice: int) -> None:
        """Record a vote. Voting again replaces the earlier vote."""
        await self._write(
            "INSERT INTO battle_votes (battle_id, user_id, choice) VALUES (?, ?, ?) "
            "ON CONFLICT (battle_id, user_id) DO UPDATE SET choice = excluded.choice",
            battle_id, user_id, choice,
        )

    async def battle_score(self, battle_id: int) -> tuple[int, int]:
        row = await self._one(
            "SELECT COALESCE(SUM(choice = 1), 0), COALESCE(SUM(choice = 2), 0) "
            "FROM battle_votes WHERE battle_id = ?", battle_id,
        )
        assert row is not None
        return row[0], row[1]

    # ---- Album of the day --------------------------------------------------
    async def daily_album(self, day: str) -> Optional[str]:
        row = await self._one("SELECT album_key FROM daily_albums WHERE day = ?", day)
        return row["album_key"] if row else None

    async def recent_daily_albums(self, limit: int) -> list[str]:
        rows = await self._all("SELECT album_key FROM daily_albums ORDER BY day DESC LIMIT ?", limit)
        return [row["album_key"] for row in rows]

    async def set_daily_album(self, day: str, key: str) -> None:
        await self._write("INSERT OR REPLACE INTO daily_albums (day, album_key) VALUES (?, ?)", day, key)

    async def daily_channel(self, guild_id: int) -> Optional[int]:
        row = await self._one("SELECT daily_channel FROM guild_settings WHERE guild_id = ?", guild_id)
        return row["daily_channel"] if row else None

    async def set_daily_channel(self, guild_id: int, channel_id: Optional[int], last: Optional[str]) -> None:
        await self._write(
            "INSERT INTO guild_settings (guild_id, daily_channel, daily_last) VALUES (?, ?, ?) "
            "ON CONFLICT (guild_id) DO UPDATE SET daily_channel = excluded.daily_channel, "
            "daily_last = excluded.daily_last",
            guild_id, channel_id, last,
        )

    async def daily_due(self, day: str) -> list[aiosqlite.Row]:
        return await self._all(
            "SELECT * FROM guild_settings WHERE daily_channel IS NOT NULL AND (daily_last IS NULL OR daily_last < ?)",
            day,
        )

    async def daily_posted(self, guild_id: int, day: str) -> None:
        await self._write("UPDATE guild_settings SET daily_last = ? WHERE guild_id = ?", day, guild_id)

    # ---- RYM links ---------------------------------------------------------
    async def verified_link(self, kind: str, keys: Iterable[str]) -> Optional[str]:
        """The first of these keys that a person has checked."""
        for key in keys:
            row = await self._one("SELECT url FROM verified_links WHERE kind = ? AND key = ?", kind, key)
            if row:
                return row["url"]
        return None

    async def set_verified_link(self, kind: str, key: str, url: str, user_id: int) -> None:
        await self._write(
            "INSERT OR REPLACE INTO verified_links (kind, key, url, added_by, added_at) VALUES (?, ?, ?, ?, ?)",
            kind, key, url, user_id, _now(),
        )

    async def remove_verified_link(self, kind: str, keys: Iterable[str]) -> bool:
        removed = 0
        for key in keys:
            removed += (await self._write("DELETE FROM verified_links WHERE kind = ? AND key = ?", kind, key)).rowcount
        return removed > 0

    async def rym_link(self, kind: str, keys: Iterable[str]) -> Optional[aiosqlite.Row]:
        for key in keys:
            row = await self._one(
                "SELECT * FROM rym_links WHERE kind = ? AND key = ? AND expires_at > ?", kind, key, _now()
            )
            if row:
                return row
        return None

    async def set_rym_link(
        self, kind: str, key: str, url: Optional[str], *, source: Optional[str], section: Optional[str],
        has_single: bool, keep_for: int,
    ) -> None:
        await self._write(
            "INSERT OR REPLACE INTO rym_links (kind, key, url, has_single, expires_at, source, section) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            kind, key, url, int(has_single), _now() + keep_for, source, section,
        )

    # ---- API cache ---------------------------------------------------------
    async def cache_get(self, key: str) -> Any:
        row = await self._one(
            "SELECT value FROM api_cache WHERE key = ? AND expires_at > ?", key, _now()
        )
        return json.loads(row["value"]) if row else None

    async def cache_set(self, key: str, value: Any, keep_for: int) -> None:
        await self._write(
            "INSERT OR REPLACE INTO api_cache (key, value, expires_at) VALUES (?, ?, ?)",
            key, json.dumps(value), _now() + keep_for,
        )
