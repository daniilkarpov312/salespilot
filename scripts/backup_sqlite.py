#!/usr/bin/env python3
"""Create a consistent SQLite backup using SQLite's online backup API."""

import os
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path


def main() -> int:
    database_url = os.getenv("DATABASE_URL", "sqlite+aiosqlite:///./salespilot.db")
    prefix = "sqlite+aiosqlite:///"
    if not database_url.startswith(prefix):
        print("DATABASE_URL is not SQLite. Use provider backups or pg_dump for PostgreSQL.")
        return 2

    raw_path = database_url[len(prefix):]
    source = Path(raw_path)
    if not source.is_absolute():
        source = Path.cwd() / source
    if not source.exists():
        print(f"Database file not found: {source}")
        return 1

    configured_backup_dir = os.getenv("BACKUP_DIR")
    backup_dir = Path(configured_backup_dir) if configured_backup_dir else source.parent / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    destination = backup_dir / f"salespilot_{stamp}.sqlite3"

    with sqlite3.connect(source) as source_connection:
        with sqlite3.connect(destination) as backup_connection:
            source_connection.backup(backup_connection)
            result = backup_connection.execute("PRAGMA integrity_check").fetchone()
            if not result or result[0] != "ok":
                destination.unlink(missing_ok=True)
                print(f"Backup integrity check failed: {result}")
                return 1

    try:
        keep_count = int(os.getenv("BACKUP_KEEP", "7"))
    except ValueError:
        keep_count = 7
    keep_count = max(1, min(keep_count, 1000))
    backups = sorted(backup_dir.glob("salespilot_*.sqlite3"), reverse=True)
    for stale_backup in backups[keep_count:]:
        stale_backup.unlink(missing_ok=True)

    print(f"Backup created: {destination}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
