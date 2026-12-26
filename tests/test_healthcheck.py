import sqlite3
from pathlib import Path

import pytest

from scripts.healthcheck import _expected_revision, check_health


def _create_health_db(path: Path, revision: str | None = None) -> None:
    with sqlite3.connect(path) as connection:
        connection.execute("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)")
        connection.execute(
            "INSERT INTO alembic_version (version_num) VALUES (?)",
            (revision or _expected_revision(),),
        )


@pytest.mark.asyncio
async def test_healthcheck_reports_database_migration_and_optional_backup_warning(tmp_path):
    database = tmp_path / "salespilot.sqlite3"
    _create_health_db(database)

    report = await check_health(
        database_url=f"sqlite+aiosqlite:///{database}",
        backup_dir=tmp_path / "backups",
        backup_required=False,
    )

    assert report["ok"] is True
    assert report["status"] == "warning"
    assert report["database"] == "ok"
    assert report["migration"] == "ok"
    assert report["backup"] == "missing"


@pytest.mark.asyncio
async def test_healthcheck_fails_when_required_backup_is_missing(tmp_path):
    database = tmp_path / "salespilot.sqlite3"
    _create_health_db(database)

    report = await check_health(
        database_url=f"sqlite+aiosqlite:///{database}",
        backup_dir=tmp_path / "backups",
        backup_required=True,
    )

    assert report["ok"] is False
    assert report["status"] == "error"
    assert report["backup"] == "missing"


@pytest.mark.asyncio
async def test_healthcheck_accepts_fresh_sqlite_backup(tmp_path):
    database = tmp_path / "salespilot.sqlite3"
    _create_health_db(database)
    backup_dir = tmp_path / "backups"
    backup_dir.mkdir()
    (backup_dir / "salespilot_test.sqlite3").write_bytes(b"backup")

    report = await check_health(
        database_url=f"sqlite+aiosqlite:///{database}",
        backup_dir=backup_dir,
        backup_required=True,
        backup_max_age_hours=24,
    )

    assert report["ok"] is True
    assert report["backup"] == "ok"
    assert report["backup_age_hours"] is not None


@pytest.mark.asyncio
async def test_healthcheck_detects_outdated_alembic_revision(tmp_path):
    database = tmp_path / "salespilot.sqlite3"
    _create_health_db(database, "0001_initial")

    report = await check_health(
        database_url=f"sqlite+aiosqlite:///{database}",
        backup_dir=tmp_path / "backups",
    )

    assert report["ok"] is False
    assert report["migration"] == "out_of_date"
