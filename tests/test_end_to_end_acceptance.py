from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.database.base import Base
from app.database import models  # noqa: F401
from app.services.accounts import accept_invitation, create_invitation, create_organization, get_or_create_user
from app.services.analytics import get_conversion_trend, get_team_sales_report
from app.services.audit import list_audit_events
from app.services.clients import add_client, list_clients
from app.services.deals import create_deal, list_deals, update_deal_stage
from app.services.import_export import list_exportable_clients
from app.services.sales_targets import get_sales_target_progress, set_sales_target
from app.services.tasks import complete_task, create_task, list_tasks


@pytest.mark.asyncio
async def test_team_acceptance_workflow_from_invitation_to_reports_and_audit():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)

    owner = SimpleNamespace(id=994001, username="acceptance_owner", first_name="Owner")
    manager = SimpleNamespace(id=994002, username="acceptance_manager", first_name="Manager")
    outsider = SimpleNamespace(id=994003, username="acceptance_outsider", first_name="Outsider")

    async with factory() as session:
        await get_or_create_user(session, owner)
        await create_organization(session, owner.id, "SalesPilot Acceptance")
        invite = await create_invitation(session, owner.id, "manager")
        await accept_invitation(session, manager, invite.token)

        person = await add_client(session, manager.id, "Тестовый клиент", client_type="person")
        company = await add_client(
            session, manager.id, "ООО Тест", client_type="company",
            company_name="ООО Тест", contact_name="Контактное лицо",
            industry="Производство", city="Екатеринбург",
        )
        manager_clients = await list_clients(session, manager.id)
        assert {item.id for item in manager_clients} == {person.id, company.id}
        assert company.client_type == "company"
        assert company.company_name == "ООО Тест"

        deal = await create_deal(
            session, manager.id, company.id, "Поставка оборудования", 500000
        )
        assert await update_deal_stage(session, manager.id, deal.id, "proposal") is True
        assert await update_deal_stage(session, manager.id, deal.id, "won") is True
        assert deal.closed_at is not None
        assert [item.id for item in await list_deals(session, manager.id)] == [deal.id]

        task = await create_task(
            session,
            manager.id,
            "Подготовить документы для клиента",
            datetime.now(timezone.utc) + timedelta(days=1),
        )
        assert [item.id for item in await list_tasks(session, manager.id)] == [task.id]
        assert [item.id for item in await list_tasks(session, owner.id)] == [task.id]

        await set_sales_target(
            session, owner.id, amount_minor=1_000_000, target_telegram_id=manager.id
        )
        progress = await get_sales_target_progress(session, owner.id, target_telegram_id=manager.id)
        assert progress is not None
        assert progress["target_minor"] == 1_000_000
        assert progress["sold_minor"] == 500000
        assert progress["progress"] == 50

        assert await complete_task(session, manager.id, task.id) is True
        assert await list_tasks(session, manager.id) == []

        exported = await list_exportable_clients(session, owner.id)
        assert {item.id for item in exported} >= {person.id, company.id}

        trend = await get_conversion_trend(session, owner.id, months=6)
        assert trend is not None
        assert trend[-1]["won"] == 1
        team_report = await get_team_sales_report(session, owner.id, months=6)
        assert team_report is not None
        assert len(team_report) == 1
        assert team_report[0]["name"] == "Manager"
        assert team_report[0]["won"] == 1

        audit = await list_audit_events(session, owner.id)
        actions = {event.action for event, _actor in audit}
        assert {
            "client.created",
            "deal.created",
            "deal.stage_changed",
            "task.created",
            "task.completed",
            "sales_target.set",
        } <= actions

        await get_or_create_user(session, outsider)
        assert await list_clients(session, outsider.id) == []
        assert await list_deals(session, outsider.id) == []

    await engine.dispose()
