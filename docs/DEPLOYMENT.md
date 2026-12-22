# SalesPilot deployment

SalesPilot is a long-running Telegram polling worker. The hosting platform must support persistent worker processes; a short-lived serverless function is not suitable.

## Required secrets and settings

- `BOT_TOKEN`: token created with Telegram BotFather. Store it only in the hosting platform's secret/environment settings.
- `DATABASE_URL`: recommended PostgreSQL connection string using the async SQLAlchemy driver, for example `postgresql+asyncpg://USER:PASSWORD@HOST:5432/DBNAME`.
- `APP_ENV=production`
- `LOG_LEVEL=INFO`

Do not commit a real `.env` file or Telegram token.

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
- For local SQLite development, run `python scripts/backup_sqlite.py`. The script uses SQLite's online backup API and runs an integrity check.
- Production launch must use one worker per bot token, PostgreSQL with provider-managed backups, and a persistent worker service. Do not use an ephemeral/serverless runtime.
- Keep backups outside the application container or on a durable storage volume.
- Stop the bot before restoring a database file. Keep a copy of the pre-restore database.

## Operational notes

- Keep exactly one polling worker active per bot token. Multiple pollers using the same token can conflict.
- Use PostgreSQL for production. SQLite is intended for local development or a single persistent instance with a durable disk.
- Keep secrets out of GitHub files and build logs.
- The current release uses in-memory FSM storage; an app restart clears an unfinished multi-step client/import conversation. Persistent Redis FSM storage is a later hardening task.
- Before a public launch, test invitation, access control, import, pipeline and reminder flows with a dedicated test organization.
