"""Updates a database made by an older version, without losing anything.

SQLite remembers which version a database is at. Each step below runs once.
A copy of the database is saved in data/backups before any step runs.
"""

import logging
from datetime import datetime
from pathlib import Path

import aiosqlite

log = logging.getLogger("ry.database")

LATEST = 2


async def _columns(db: aiosqlite.Connection, table: str) -> set[str]:
    async with db.execute(f"PRAGMA table_info({table})") as cursor:
        return {row[1] for row in await cursor.fetchall()}


async def _add_column(db: aiosqlite.Connection, table: str, name: str, kind: str) -> None:
    if name not in await _columns(db, table):
        await db.execute(f"ALTER TABLE {table} ADD COLUMN {name} {kind}")


async def _to_version_2(db: aiosqlite.Connection) -> None:
    await _add_column(db, "battles", "author_id", "INTEGER NOT NULL DEFAULT 0")
    await _add_column(db, "rym_links", "source", "TEXT")
    await _add_column(db, "rym_links", "section", "TEXT")
    # Version 1 only found exact links through MusicBrainz. Forget its misses,
    # so that Wikidata gets a chance too. This is a cache, not saved data.
    await db.execute("UPDATE rym_links SET source = 'MusicBrainz' WHERE url IS NOT NULL")
    await db.execute("DELETE FROM rym_links WHERE url IS NULL")


STEPS = {2: _to_version_2}


async def version(db: aiosqlite.Connection) -> int:
    async with db.execute("PRAGMA user_version") as cursor:
        row = await cursor.fetchone()
    return row[0] if row else 0


async def backup(db: aiosqlite.Connection, path: Path) -> Path:
    folder = path.parent / "backups"
    folder.mkdir(parents=True, exist_ok=True)
    copy = folder / f"{path.stem}-before-v{LATEST}-{datetime.now():%Y%m%d-%H%M%S}.db"
    async with aiosqlite.connect(copy) as target:
        await db.backup(target)
    return copy


async def migrate(db: aiosqlite.Connection) -> None:
    """Bring the tables up to date. All of it happens, or none of it."""
    current = await version(db)
    if current == LATEST:
        return
    await db.execute("BEGIN")
    try:
        for number in range(current + 1, LATEST + 1):
            if number in STEPS:
                await STEPS[number](db)
        await db.execute(f"PRAGMA user_version = {LATEST}")
        await db.commit()
    except Exception:
        await db.rollback()
        raise
