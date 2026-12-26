# SalesPilot deployment

SalesPilot is a long-running Telegram polling worker. The hosting platform must support persistent worker processes; a short-lived serverless function is not suitable.

## Release checklist

Before each production release:

1. Confirm the GitHub Actions `quality` workflow is successful for the exact commit being deployed.
2. Stop the currently running worker before starting the new one; keep exactly one polling process per bot token.
3. Create a database backup and verify its integrity. Download a copy outside the host before importing real customer data.
4. Confirm the persistent database path and required environment variables in the hosting panel. Never copy secrets into the repository.
5. Deploy the exact tested commit and inspect startup logs. Alembic migrations run before Telegram polling begins.
6. In a private test account, verify `/start`, personal workspace creation, client create/edit, deal stage changes, task reminders, team invitation/permissions, CSV/XLSX import/export and audit visibility.
7. Run `python scripts/healthcheck.py` and confirm database connectivity and the current Alembic revision. For SQLite, a missing or stale backup is reported as a warning unless `BACKUP_REQUIRED=true`.
8. Confirm the worker remains online after a controlled restart and that the database file and backup remain present.

If startup or migration fails, stop the worker and inspect logs before retrying. Do not run old and new workers simultaneously. For rollback, stop the worker, preserve a copy of the current database, restore the verified pre-release backup, then deploy the previous tested commit. Do not try to reverse a partially applied production migration by manually editing the database.

## Required secrets and settings

- `BOT_TOKEN`: token created with Telegram BotFather. Store it only in the hosting platform's secret/environment settings.
- `DATABASE_URL`: recommended PostgreSQL connection string using the async SQLAlchemy driver, for example `postgresql+asyncpg://USER:PASSWORD@HOST:5432/DBNAME`.
- `APP_ENV=production`
- `LOG_LEVEL=INFO`
- Optional SQLite backup settings: `BACKUP_DIR`, `BACKUP_KEEP`, `BACKUP_MAX_AGE_HOURS`, `BACKUP_REQUIRED`.

Do not commit a real `.env` file or Telegram token.

## Free FadeHost deployment (Telegram polling)

Use a persistent background worker, not a short-lived or sleeping web app. Availability, free-tier quotas, app slots, storage persistence and scheduled-command features can change, so verify the current terms and controls in the FadeHost panel before choosing a plan.

1. Open the FadeHost panel and create a Telegram bot project from GitHub.
2. Connect `daniilkarpov312/salespilot` and deploy the `main` branch.
3. Set the start command to `python main.py` (or use the repository's `Procfile` if the panel detects it).
4. Add these environment variables in the panel:
   - `BOT_TOKEN`: the token from BotFather.
   - `DATABASE_URL=sqlite+aiosqlite:////data/salespilot.db`
   - `APP_ENV=production`
   - `LOG_LEVEL=INFO`
5. Ensure a durable persistent data directory is mounted at `/data`. Verify persistence by restarting or redeploying a test app before storing real customer data.
6. Deploy once, then inspect logs. The startup should complete Alembic migrations and show `SalesPilot is starting`.
7. Send `/start` to the bot and verify that the personal workspace is created.
8. Keep exactly one worker running for this Telegram token.

For file-backed SQLite in `APP_ENV=production`, SalesPilot automatically creates a daily backup at 03:15 UTC from its scheduler; no separate host cron is required. Backups are written beside the database in a `backups` folder by default. You can set `BACKUP_DIR=/data/backups` and `BACKUP_KEEP=7` explicitly. The script uses SQLite's online backup API, checks integrity and retains the newest seven backups. After confirming the daily backup is appearing, set `BACKUP_MAX_AGE_HOURS=30 BACKUP_REQUIRED=true` so the healthcheck fails when no sufficiently recent backup exists. Periodically download a copy to another location and test restoring it before storing important customer data.

Never put the Telegram token in GitHub files, commit messages, screenshots, or chat messages.

## Docker deployment

1. Build the repository using the included Dockerfile.
2. Configure the environment variables above in the hosting dashboard.
3. Attach a persistent PostgreSQL database.
4. Start the container. The application applies Alembic migrations automatically before polling starts.
5. Check the worker logs for the startup message, verify the bot responds to `/start`, and inspect the container health status. The Dockerfile healthcheck verifies database connectivity and the current Alembic revision; it reports backup freshness as a warning unless `BACKUP_REQUIRED=true` is configured.

## Worker deployment without Docker

Use the repository root as the working directory.

- Install dependencies: `pip install -r requirements.txt`.
- Start command: `python main.py` (migrations run automatically on startup).
- Process type: persistent worker / background process.

## Backups

- For PostgreSQL, enable automatic provider backups and periodically test a restore. A manual dump can be created with `pg_dump` using the provider's recommended connection settings.
- For production file-backed SQLite, the bot scheduler runs `scripts/backup_sqlite.py` daily at 03:15 UTC. You can also run it manually with `python scripts/backup_sqlite.py`; it uses SQLite's online backup API, verifies integrity and rotates old files.
- For a first single-worker launch on a host with a durable `/data` volume, SQLite is supported if daily backups are configured and restore-tested. For a larger production workload, multiple app instances, or stronger recovery guarantees, use PostgreSQL with provider-managed backups. In every case run exactly one polling worker per bot token and use a persistent worker service; do not use an ephemeral/serverless runtime.
- Keep backups outside the application container or on a durable storage volume.
- Restore procedure for SQLite: stop the worker first; copy the verified backup to the configured database path; while the worker is stopped, remove stale `-wal` and `-shm` sidecar files next to that database if they exist; run `python -c "import sqlite3; c=sqlite3.connect('/data/salespilot.db'); print(c.execute('PRAGMA integrity_check').fetchone()[0]); c.close()"` and require `ok`; then restart and inspect migration/startup logs. Keep a separate copy of the pre-restore database.

## Operational notes

- Keep exactly one polling worker active per bot token. Multiple pollers using the same token can conflict.
- Use PostgreSQL for a multi-instance production deployment. SQLite is suitable for local development or the initial single-worker FadeHost deployment only when the database file is on durable persistent storage.
- Keep secrets out of GitHub files and build logs.
- The current release uses in-memory FSM storage; an app restart clears an unfinished multi-step client/import conversation. Persistent Redis FSM storage is a later hardening task.
- Before a public launch, test invitation, access control, import, pipeline and reminder flows with a dedicated test organization.
