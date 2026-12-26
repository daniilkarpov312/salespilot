#!/usr/bin/env python3
"""Check database connectivity, Alembic revision and SQLite backup freshness."""

from __future__ import annotations

import asyncio
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine


ROOT = Path(__file__).resolve().parents[1]


def _expected_revision() -> str:
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "migrations"))
    return ScriptDirectory.from_config(config).get_current_head()


def _backup_status(
    database_backend: str,
    backup_dir: Path,
    max_age_hours: float,
    required: bool,
) -> tuple[str, float | None, bool]:
    if database_backend != "sqlite":
        return "external_provider_backup_not_checked", None, True
    backups = sorted(
        backup_dir.glob("salespilot_*.sqlite3"),
        key=lambda item: item.stat().st_mtime,
        reverse=True,
    ) if backup_dir.exists() else []
    if not backups:
        return "missing", None, not required
    age_hours = max(
        0.0,
        (datetime.now(timezone.utc).timestamp() - backups[0].stat().st_mtime) / 3600,
    )
    if age_hours > max_age_hours:
        return "stale", round(age_hours, 2), not required
    return "ok", round(age_hours, 2), True


async def check_health(
    database_url: str | None = None,
    backup_dir: str | Path | None = None,
    backup_max_age_hours: float | None = None,
    backup_required: bool | None = None,
) -> dict[str, object]:
    url = database_url or os.getenv("DATABASE_URL", "sqlite+aiosqlite:///./salespilot.db")
    parsed_url = make_url(url)
    expected = _expected_revision()
    configured_backup_dir = backup_dir or os.getenv("BACKUP_DIR")
    if configured_backup_dir:
        backup_path = Path(configured_backup_dir)
    elif parsed_url.get_backend_name() == "sqlite" and parsed_url.database not in (None, ":memory:"):
        backup_path = Path(parsed_url.database).expanduser().parent / "backups"
    else:
        backup_path = Path("backups")
    max_age = backup_max_age_hours
    if max_age is None:
        try:
            max_age = float(os.getenv("BACKUP_MAX_AGE_HOURS", "48"))
        except ValueError:
            max_age = 48.0
    required = backup_required
    if required is None:
        required = os.getenv("BACKUP_REQUIRED", "false").strip().lower() in {"1", "true", "yes", "on"}

    report: dict[str, object] = {
        "ok": False,
        "database_backend": parsed_url.get_backend_name(),
        "database": "unknown",
        "migration_expected": expected,
        "migration_actual": None,
        "backup": "not_checked",
        "backup_age_hours": None,
    }
    engine = create_async_engine(url, pool_pre_ping=True)
    try:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
            report["database"] = "ok"
            actual = (await connection.execute(
                text("SELECT version_num FROM alembic_version")
            )).scalar_one_or_none()
            report["migration_actual"] = actual
            if actual != expected:
                report["migration"] = "out_of_date"
            else:
                report["migration"] = "ok"
    except Exception as exc:
        report["database"] = "error"
        report["migration"] = "unavailable"
        report["error_type"] = type(exc).__name__
    finally:
        await engine.dispose()

    backup, age, backup_ok = _backup_status(
        parsed_url.get_backend_name(), backup_path, max(1.0, max_age), required
    )
    report["backup"] = backup
    report["backup_age_hours"] = age
    database_ok = report["database"] == "ok" and report["migration"] == "ok"
    report["ok"] = database_ok and backup_ok
    if report["ok"] and backup != "ok":
        report["status"] = "warning"
    else:
        report["status"] = "ok" if report["ok"] else "error"
    return report


def main() -> int:
    report = asyncio.run(check_health())
    print(json.dumps(report, ensure_ascii=False))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
