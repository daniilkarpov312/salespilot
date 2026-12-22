import os
import sqlite3
import subprocess
import sys


def test_sqlite_backup_script_creates_integrity_checked_copy(tmp_path):
    database = tmp_path / "source.sqlite3"
    with sqlite3.connect(database) as connection:
        connection.execute("CREATE TABLE sample (value TEXT)")
        connection.execute("INSERT INTO sample (value) VALUES ('salespilot')")
    backup_dir = tmp_path / "backups"
    env = os.environ.copy()
    env["DATABASE_URL"] = f"sqlite+aiosqlite:///{database}"
    env["BACKUP_DIR"] = str(backup_dir)
    result = subprocess.run(
        [sys.executable, "scripts/backup_sqlite.py"],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )
    assert result.returncode == 0, result.stderr + result.stdout
    backups = list(backup_dir.glob("salespilot_*.sqlite3"))
    assert len(backups) == 1
    with sqlite3.connect(backups[0]) as connection:
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert connection.execute("SELECT value FROM sample").fetchone()[0] == "salespilot"
