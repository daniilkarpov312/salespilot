import os
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.database.base import Base
from app.database import models  # noqa: F401
from app.database.models import Client, Deal, Membership, Task, User
from app.services.accounts import get_or_create_user
from app.services.clients import add_client, set_client_followup

os.environ.setdefault("BOT_TOKEN", "123456:TEST_TOKEN_FOR_SCHEDULER_TESTS")

from app.scheduler import (
    create_scheduler, send_client_followup_reminders, send_daily_digests,
    send_due_task_reminders, send_deal_followup_reminders,
)  # noqa: E402


@pytest.mark.asyncio
async def test_task_reminders_only_go_to_active_organization_members(monkeypatch):
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    active_tg = SimpleNamespace(id=990001, username="active", first_name="Active")
    inactive_tg = SimpleNamespace(id=990002, username="inactive", first_name="Inactive")

    async with factory() as session:
        active_user, active_org = await get_or_create_user(session, active_tg)
        inactive_user, inactive_org = await get_or_create_user(session, inactive_tg)
        inactive_membership = (await session.execute(
            select(Membership).where(
                Membership.user_id == inactive_user.id,
                Membership.organization_id == inactive_org.id,
            )
        )).scalar_one()
        inactive_membership.is_active = False
        due_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        active_task = Task(
            organization_id=active_org.id,
            owner_user_id=active_user.id,
            title="Активная задача",
            due_at=due_at,
        )
        inactive_task = Task(
            organization_id=inactive_org.id,
            owner_user_id=inactive_user.id,
            title="Задача бывшего участника",
            due_at=due_at,
        )
        session.add_all([active_task, inactive_task])
        await session.commit()
        active_task_id = active_task.id
        inactive_task_id = inactive_task.id

    monkeypatch.setattr("app.scheduler.SessionFactory", factory)

    class FakeBot:
        def __init__(self):
            self.messages = []

        async def send_message(self, chat_id, text, **kwargs):
            self.messages.append((chat_id, text, kwargs.get("reply_markup")))

    bot = FakeBot()
    await send_due_task_reminders(bot)

    assert len(bot.messages) == 1
    assert bot.messages[0][0] == active_tg.id
    async with factory() as session:
        active_task = await session.get(Task, active_task_id)
        inactive_task = await session.get(Task, inactive_task_id)
        assert active_task.reminded_at is not None
        assert inactive_task.reminded_at is None

    await engine.dispose()


@pytest.mark.asyncio
async def test_scheduled_messages_do_not_recommend_unsupported_slash_commands(monkeypatch):
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    user_tg = SimpleNamespace(id=990011, username="digest", first_name="Digest")

    async with factory() as session:
        user, organization = await get_or_create_user(session, user_tg)
        user.daily_digest_enabled = True
        user.daily_digest_time = "00:00"
        user.last_digest_date = None
        client = await add_client(session, user_tg.id, "Напоминание", "+79990001122")
        await set_client_followup(
            session, user_tg.id, client.id,
            datetime.now(timezone.utc) - timedelta(minutes=1),
        )
        await session.commit()

    monkeypatch.setattr("app.scheduler.SessionFactory", factory)

    class FakeBot:
        def __init__(self):
            self.messages = []

        async def send_message(self, chat_id, text):
            self.messages.append((chat_id, text))

    bot = FakeBot()
    await send_daily_digests(bot)
    await send_client_followup_reminders(bot)

    assert len(bot.messages) == 2
    assert all("/tasks" not in text and "/client" not in text for _, text in bot.messages)
    assert any("Задач сегодня:" in text and "Контакты по сделкам:" in text for _, text in bot.messages)
    assert any("раздел «Клиенты»" in text for _, text in bot.messages)

    await engine.dispose()


def test_production_sqlite_scheduler_adds_daily_backup_job(monkeypatch):
    monkeypatch.setattr(
        "app.scheduler.get_settings",
        lambda: SimpleNamespace(
            app_env="production",
            database_url="sqlite+aiosqlite:///./salespilot.db",
        ),
    )
    scheduler = create_scheduler(object())
    job = next((item for item in scheduler.get_jobs() if item.id == "salespilot_sqlite_daily_backup"), None)

    assert job is not None
    assert job.trigger.fields[5].name == "hour"
    assert str(job.trigger.fields[5]) == "3"
    assert job.trigger.fields[6].name == "minute"
    assert str(job.trigger.fields[6]) == "15"


def test_daily_backup_job_is_not_added_for_development_or_postgresql(monkeypatch):
    monkeypatch.setattr(
        "app.scheduler.get_settings",
        lambda: SimpleNamespace(
            app_env="development",
            database_url="sqlite+aiosqlite:///./salespilot.db",
        ),
    )
    development_scheduler = create_scheduler(object())
    assert all(item.id != "salespilot_sqlite_daily_backup" for item in development_scheduler.get_jobs())

    monkeypatch.setattr(
        "app.scheduler.get_settings",
        lambda: SimpleNamespace(
            app_env="production",
            database_url="postgresql+asyncpg://user:pass@localhost/db",
        ),
    )
    postgres_scheduler = create_scheduler(object())
    assert all(item.id != "salespilot_sqlite_daily_backup" for item in postgres_scheduler.get_jobs())


@pytest.mark.asyncio
async def test_deal_followup_reminders_are_sent_once_and_rescheduled_dates_reset(monkeypatch):
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    user_tg = SimpleNamespace(id=990021, username="deal-reminder", first_name="Deal")

    async with factory() as session:
        user, organization = await get_or_create_user(session, user_tg)
        client = await add_client(session, user_tg.id, "Клиент для сделки", "+79990001123")
        deal = Deal(
            organization_id=organization.id,
            client_id=client.id,
            owner_user_id=user.id,
            title="Продажа оборудования",
            stage="negotiation",
            next_contact_at=datetime.now(timezone.utc) - timedelta(minutes=1),
        )
        session.add(deal)
        await session.commit()
        deal_id = deal.id

    monkeypatch.setattr("app.scheduler.SessionFactory", factory)

    class FakeBot:
        def __init__(self):
            self.messages = []

        async def send_message(self, chat_id, text, **kwargs):
            self.messages.append((chat_id, text, kwargs.get("reply_markup")))

    bot = FakeBot()
    await send_deal_followup_reminders(bot)
    await send_deal_followup_reminders(bot)
    assert len(bot.messages) == 1
    assert bot.messages[0][0] == user_tg.id
    assert f"#{deal_id}" in bot.messages[0][1]
    assert bot.messages[0][2].inline_keyboard[0][0].callback_data == f"deal:open:{deal_id}"

    async with factory() as session:
        deal = await session.get(Deal, deal_id)
        assert deal.next_contact_reminded_at is not None
        deal.next_contact_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        deal.next_contact_reminded_at = None
        await session.commit()

    await send_deal_followup_reminders(bot)
    assert len(bot.messages) == 2

    await engine.dispose()
