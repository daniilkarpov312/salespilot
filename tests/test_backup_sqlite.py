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
    backup_dir.mkdir()
    stale_backup = backup_dir / "salespilot_20000101T000000Z.sqlite3"
    stale_backup.write_text("stale", encoding="utf-8")
    env = os.environ.copy()
    env["DATABASE_URL"] = f"sqlite+aiosqlite:///{database}"
    env["BACKUP_DIR"] = str(backup_dir)
    env["BACKUP_KEEP"] = "1"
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
    assert backups[0] != stale_backup
    assert not stale_backup.exists()
    with sqlite3.connect(backups[0]) as connection:
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert connection.execute("SELECT value FROM sample").fetchone()[0] == "salespilot"


def test_sqlite_backup_can_be_restored_and_used(tmp_path):
    database = tmp_path / "source.sqlite3"
    with sqlite3.connect(database) as connection:
        connection.execute("CREATE TABLE clients (name TEXT NOT NULL)")
        connection.execute("INSERT INTO clients (name) VALUES ('ООО Ромашка')")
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
    backup = next(backup_dir.glob("salespilot_*.sqlite3"))
    restored = tmp_path / "restored.sqlite3"
    with sqlite3.connect(backup) as source, sqlite3.connect(restored) as destination:
        source.backup(destination)
    with sqlite3.connect(restored) as connection:
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert connection.execute("SELECT name FROM clients").fetchone()[0] == "ООО Ромашка"


def test_sqlite_backup_defaults_to_folder_beside_database(tmp_path):
    database_dir = tmp_path / "persistent"
    database_dir.mkdir()
    database = database_dir / "salespilot.sqlite3"
    with sqlite3.connect(database) as connection:
        connection.execute("CREATE TABLE sample (value TEXT)")
        connection.execute("INSERT INTO sample (value) VALUES ('persistent')")
    env = os.environ.copy()
    env["DATABASE_URL"] = f"sqlite+aiosqlite:///{database}"
    env.pop("BACKUP_DIR", None)
    env["BACKUP_KEEP"] = "7"
    result = subprocess.run(
        [sys.executable, "scripts/backup_sqlite.py"],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )
    assert result.returncode == 0, result.stderr + result.stdout
    backups = list((database_dir / "backups").glob("salespilot_*.sqlite3"))
    assert len(backups) == 1
    with sqlite3.connect(backups[0]) as connection:
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
