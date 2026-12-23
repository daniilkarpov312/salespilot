# SalesPilot deployment

SalesPilot is a long-running Telegram polling worker. The hosting platform must support persistent worker processes; a short-lived serverless function is not suitable.

## Required secrets and settings

- `BOT_TOKEN`: token created with Telegram BotFather. Store it only in the hosting platform's secret/environment settings.
- `DATABASE_URL`: recommended PostgreSQL connection string using the async SQLAlchemy driver, for example `postgresql+asyncpg://USER:PASSWORD@HOST:5432/DBNAME`.
- `APP_ENV=production`
- `LOG_LEVEL=INFO`

Do not commit a real `.env` file or Telegram token.

## Free FadeHost deployment (Telegram polling)

The bot can run on FadeHost's free Telegram worker plan. Use a persistent worker, not a sleeping web app.

1. Open the FadeHost panel and create a Telegram bot project from GitHub.
2. Connect `daniilkarpov312/salespilot` and deploy the `main` branch.
3. Set the start command to `python main.py` (or use the repository's `Procfile` if the panel detects it).
4. Add these environment variables in the panel:
   - `BOT_TOKEN`: the token from BotFather.
   - `DATABASE_URL=sqlite+aiosqlite:////data/salespilot.db`
   - `APP_ENV=production`
   - `LOG_LEVEL=INFO`
5. Ensure the provider's persistent data directory is mounted at `/data`. FadeHost documents that files under `/data` survive redeploys.
6. Deploy once, then inspect logs. The startup should complete Alembic migrations and show `SalesPilot is starting`.
7. Send `/start` to the bot and verify that the personal workspace is created.
8. Keep exactly one worker running for this Telegram token.

The free tier currently provides one app per verified account, 256 MB RAM, 0.25 vCPU, 3 GB under `/data` and 1 GB of daily traffic. A polling Telegram bot without a web address stays online; a web app with an address can sleep. The free tier does not include provider-managed backups, so the persistent SQLite file is used for this initial single-worker launch and must be backed up separately. If another bot already occupies the account's free app slot, a second free deployment is not available on that account. See the [official free-plan details](https://www.fadehost.com/docs/app-free-plan/).

For daily backups, use FadeHost Scheduled Commands to run `BACKUP_DIR=/data/backups BACKUP_KEEP=7 python scripts/backup_sqlite.py`. The script uses SQLite's online backup API, checks integrity and retains the seven newest backup files. Periodically download a copy from the Files tab to another location and test restoring it before storing important customer data.

Never put the Telegram token in GitHub files, commit messages, screenshots, or chat messages.

## Docker deployment

1. Build the repository using the included Dockerfile.
2. Configure the environment variables above in the hosting dashboard.
3. Attach a persistent PostgreSQL database.
4. Start the container. The application applies Alembic migrations automatically before polling starts.
5. Check the worker logs for the startup message and verify the bot responds to `/start`.

## Worker deployment without Docker

Use the repository root as the working directory.

- Install dependencies: `pip install -r requirements.txt`.
- Start command: `python main.py` (migrations run automatically on startup).
- Process type: persistent worker / background process.

## Backups

- For PostgreSQL, enable automatic provider backups and periodically test a restore. A manual dump can be created with `pg_dump` using the provider's recommended connection settings.
- For SQLite, run `BACKUP_DIR=/data/backups BACKUP_KEEP=7 python scripts/backup_sqlite.py`. The script uses SQLite's online backup API, verifies integrity and rotates old files.
- For a first single-worker launch on a host with a durable `/data` volume, SQLite is supported if daily backups are configured and restore-tested. For a larger production workload, multiple app instances, or stronger recovery guarantees, use PostgreSQL with provider-managed backups. In every case run exactly one polling worker per bot token and use a persistent worker service; do not use an ephemeral/serverless runtime.
- Keep backups outside the application container or on a durable storage volume.
- Restore procedure for SQLite: stop the worker first; copy the verified backup to the configured database path; while the worker is stopped, remove stale `-wal` and `-shm` sidecar files next to that database if they exist; run `python -c "import sqlite3; c=sqlite3.connect('/data/salespilot.db'); print(c.execute('PRAGMA integrity_check').fetchone()[0]); c.close()"` and require `ok`; then restart and inspect migration/startup logs. Keep a separate copy of the pre-restore database.

## Operational notes

- Keep exactly one polling worker active per bot token. Multiple pollers using the same token can conflict.
- Use PostgreSQL for a multi-instance production deployment. SQLite is suitable for local development or the initial single-worker FadeHost deployment only when the database file is on durable persistent storage.
- Keep secrets out of GitHub files and build logs.
- The current release uses in-memory FSM storage; an app restart clears an unfinished multi-step client/import conversation. Persistent Redis FSM storage is a later hardening task.
- Before a public launch, test invitation, access control, import, pipeline and reminder flows with a dedicated test organization.
