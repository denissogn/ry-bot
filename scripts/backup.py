"""Save a copy of the database:  python scripts/backup.py

Safe to run while the bot is running. Keeps the newest 14 copies.
Add a folder to put them somewhere else:  python scripts/backup.py /path/to/folder
"""

import os
import sqlite3
import sys
from contextlib import closing
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import config  # noqa: E402
from dotenv import load_dotenv  # noqa: E402

KEEP = 14


def main() -> None:
    if config.ENV_FILE.exists():
        load_dotenv(config.ENV_FILE, encoding="utf-8-sig")
    chosen = os.getenv("DATABASE_PATH", "").strip()
    database = Path(chosen).expanduser() if chosen else config.DATABASE_FILE
    if not database.exists():
        sys.exit(f"There's no database at {database} yet. Start the bot once first.")

    folder = Path(sys.argv[1]).expanduser() if len(sys.argv) > 1 else database.parent / "backups"
    folder.mkdir(parents=True, exist_ok=True)
    copy = folder / f"{database.stem}-{datetime.now():%Y%m%d-%H%M%S}.db"

    # SQLite's own backup, because copying the file while it's in use can miss data.
    with closing(sqlite3.connect(database)) as source, closing(sqlite3.connect(copy)) as target:
        source.backup(target)
        healthy = target.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    if not healthy:
        sys.exit(f"The copy at {copy} failed its health check. Don't rely on it.")
    print(f"Saved {copy}")

    # The copies made before an upgrade have "before" in their name and are kept.
    copies = sorted(path for path in folder.glob(f"{database.stem}-*.db") if "before" not in path.name)
    for old in copies[:-KEEP]:
        old.unlink()


if __name__ == "__main__":
    main()
