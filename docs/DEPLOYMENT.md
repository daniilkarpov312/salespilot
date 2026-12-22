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
4. Start the container. Its command runs `alembic upgrade head` and then `python main.py`.
5. Check the worker logs for the startup message and verify the bot responds to `/start`.

## Worker deployment without Docker

Use the repository root as the working directory.

- Install dependencies: `pip install -r requirements.txt`.
- Start command: `alembic upgrade head && python main.py`.
- Process type: persistent worker / background process.

## Operational notes

- Keep exactly one polling worker active per bot token. Multiple pollers using the same token can conflict.
- Use PostgreSQL for production. SQLite is intended for local development or a single persistent instance with a durable disk.
- Configure automatic PostgreSQL backups at the hosting provider.
- Keep secrets out of GitHub files and build logs.
- The current release uses in-memory FSM storage; an app restart clears an unfinished multi-step client/import conversation. Persistent Redis FSM storage is a later hardening task.
- Before a public launch, test invitation, access control, import and reminder flows with a dedicated test organization.
