from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.database.base import Base
from app.database import models  # noqa: F401
from app.services.accounts import (
    accept_invitation, create_invitation, create_organization, get_active_membership,
    get_or_create_user,
)
from app.services.clients import add_client, set_client_followup
from app.services.deals import create_deal
from app.services.productivity import get_my_day_items
from app.services.tasks import list_client_tasks
from app.services.tasks import create_task


@pytest.mark.asyncio
async def test_my_day_uses_user_timezone_and_only_returns_owned_due_items():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)

    owner = SimpleNamespace(id=995001, username="day_owner", first_name="Owner")
    manager = SimpleNamespace(id=995002, username="day_manager", first_name="Manager")
    now = datetime(2026, 12, 27, 12, 0, tzinfo=timezone.utc)

    async with factory() as session:
        owner_user, _ = await get_or_create_user(session, owner)
        owner_user.timezone = "Europe/Moscow"
        await create_organization(session, owner.id, "Мой день")
        invitation = await create_invitation(session, owner.id, "manager")
        await accept_invitation(session, manager, invitation.token)
        manager_context = await get_active_membership(session, manager.id)
        manager_context[0].timezone = "Europe/Moscow"
        await session.commit()

        overdue_task = await create_task(
            session, manager.id, "Просроченный звонок",
            datetime(2026, 12, 26, 20, 0, tzinfo=timezone.utc),
        )
        today_task = await create_task(
            session, manager.id, "Звонок сегодня",
            datetime(2026, 12, 27, 20, 0, tzinfo=timezone.utc),
        )
        tomorrow_task = await create_task(
            session, manager.id, "Завтрашняя задача",
            datetime(2026, 12, 27, 21, 0, tzinfo=timezone.utc),
        )
        await create_task(
            session, owner.id, "Чужая задача",
            datetime(2026, 12, 27, 18, 0, tzinfo=timezone.utc),
        )

        overdue_client = await add_client(session, manager.id, "Просроченный контакт")
        today_client = await add_client(session, manager.id, "Контакт сегодня")
        tomorrow_client = await add_client(session, manager.id, "Контакт завтра")
        other_client = await add_client(session, owner.id, "Чужой контакт")
        await set_client_followup(
            session, manager.id, overdue_client.id,
            datetime(2026, 12, 26, 19, 0, tzinfo=timezone.utc),
        )
        await set_client_followup(
            session, manager.id, today_client.id,
            datetime(2026, 12, 27, 20, 30, tzinfo=timezone.utc),
        )
        await set_client_followup(
            session, manager.id, tomorrow_client.id,
            datetime(2026, 12, 27, 21, 0, tzinfo=timezone.utc),
        )
        await set_client_followup(
            session, owner.id, other_client.id,
            datetime(2026, 12, 27, 18, 0, tzinfo=timezone.utc),
        )
        deal_with_no_next_step = await create_deal(
            session, manager.id, today_client.id, "Сделка без следующего шага", 150000,
        )
        deal_with_next_step = await create_deal(
            session, manager.id, today_client.id, "Сделка с планом", 200000,
        )
        deal_with_next_step.next_step = "Отправить предложение"
        overdue_deal_followup = await create_deal(
            session, manager.id, today_client.id, "Просроченный контакт по сделке", 100000,
        )
        overdue_deal_followup.next_contact_at = datetime(2026, 12, 26, 18, 0, tzinfo=timezone.utc)
        today_deal_followup = await create_deal(
            session, manager.id, today_client.id, "Контакт по сделке сегодня", 100000,
        )
        today_deal_followup.next_contact_at = datetime(2026, 12, 27, 19, 0, tzinfo=timezone.utc)
        tomorrow_deal_followup = await create_deal(
            session, manager.id, today_client.id, "Контакт по сделке завтра", 100000,
        )
        tomorrow_deal_followup.next_contact_at = datetime(2026, 12, 27, 21, 0, tzinfo=timezone.utc)
        other_deal_followup = await create_deal(
            session, owner.id, other_client.id, "Чужой контакт по сделке", 100000,
        )
        other_deal_followup.next_contact_at = datetime(2026, 12, 27, 18, 0, tzinfo=timezone.utc)
        await session.commit()

        linked_task = await create_task(
            session, manager.id, "Подготовить предложение", client_id=today_client.id
        )
        assert linked_task.client_id == today_client.id
        assert [item.id for item in await list_client_tasks(
            session, manager.id, today_client.id
        )] == [linked_task.id]
        assert [item.id for item in await list_client_tasks(
            session, owner.id, today_client.id
        )] == [linked_task.id]
        with pytest.raises(ValueError, match="Клиент не найден или нет доступа"):
            await create_task(
                session, manager.id, "Чужой клиент", client_id=other_client.id
            )

        result = await get_my_day_items(session, manager.id, now=now)

        assert result is not None
        assert result["timezone"] == "Europe/Moscow"
        assert result["local_date"].isoformat() == "2026-12-27"
        assert [task.id for task in result["tasks"]] == [overdue_task.id, today_task.id]
        assert [client.id for client in result["followups"]] == [
            overdue_client.id, today_client.id,
        ]
        assert tomorrow_task.id not in {task.id for task in result["tasks"]}
        assert [deal.id for deal in result["deals_without_next_step"]] == [deal_with_no_next_step.id]
        assert deal_with_next_step.id not in {deal.id for deal in result["deals_without_next_step"]}
        assert [deal.id for deal in result["deals_due_followup"]] == [
            overdue_deal_followup.id, today_deal_followup.id,
        ]
        assert tomorrow_deal_followup.id not in {deal.id for deal in result["deals_due_followup"]}
        assert other_deal_followup.id not in {deal.id for deal in result["deals_due_followup"]}

    await engine.dispose()


@pytest.mark.asyncio
async def test_my_day_returns_none_without_active_workspace():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session:
        result = await get_my_day_items(session, 995099)
        assert result is None
    await engine.dispose()
