import asyncio
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.config import get_settings


settings = get_settings()
engine = create_async_engine(settings.database_url, pool_pre_ping=True)
SessionFactory = async_sessionmaker(engine, expire_on_commit=False)


async def init_database() -> None:
    database_url = make_url(settings.database_url)
    if database_url.get_backend_name() == "sqlite" and database_url.database not in (None, ":memory:"):
        Path(database_url.database).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)

    def upgrade_schema() -> None:
        project_root = Path(__file__).resolve().parents[2]
        config = Config(str(project_root / "alembic.ini"))
        config.set_main_option("sqlalchemy.url", settings.database_url.replace("%", "%%"))
        command.upgrade(config, "head")

    await asyncio.to_thread(upgrade_schema)


async def close_database() -> None:
    await engine.dispose()
