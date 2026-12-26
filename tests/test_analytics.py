from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.database.base import Base
from app.database import models  # noqa: F401
from app.services.accounts import accept_invitation, create_invitation, create_organization, get_or_create_user
from app.services.analytics import get_conversion_trend, get_team_sales_report
from app.services.clients import add_client
from app.services.deals import create_deal, update_deal_stage


@pytest.mark.asyncio
async def test_monthly_conversion_and_team_report_respect_deal_visibility():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)

    owner_tg = SimpleNamespace(id=993001, username="analytics_owner", first_name="Owner")
    manager_tg = SimpleNamespace(id=993002, username="analytics_manager", first_name="Manager")
    current_month = datetime.now(timezone.utc).replace(day=5, hour=12, minute=0, second=0, microsecond=0)

    async with factory() as session:
        await get_or_create_user(session, owner_tg)
        await create_organization(session, owner_tg.id, "Команда аналитики")
        invitation = await create_invitation(session, owner_tg.id, "manager")
        await accept_invitation(session, manager_tg, invitation.token)

        owner_client = await add_client(session, owner_tg.id, "Клиент владельца")
        manager_client = await add_client(session, manager_tg.id, "Клиент менеджера")

        owner_won = await create_deal(session, owner_tg.id, owner_client.id, "Успешная сделка", 150000)
        owner_lost = await create_deal(session, owner_tg.id, owner_client.id, "Проигранная сделка", 50000)
        manager_won = await create_deal(session, manager_tg.id, manager_client.id, "Сделка менеджера", 250000)

        assert await update_deal_stage(session, owner_tg.id, owner_won.id, "won") is True
        assert await update_deal_stage(session, owner_tg.id, owner_lost.id, "lost", "Не согласовали бюджет") is True
        assert owner_lost.closed_at is not None
        assert await update_deal_stage(session, manager_tg.id, manager_won.id, "won") is True

        reopened = await create_deal(session, owner_tg.id, owner_client.id, "Возвращённая сделка", 30000)
        assert await update_deal_stage(session, owner_tg.id, reopened.id, "lost", "Клиент отказался") is True
        assert reopened.closed_at is not None
        assert await update_deal_stage(session, owner_tg.id, reopened.id, "negotiation") is True
        assert reopened.closed_at is None

        owner_won.closed_at = current_month
        owner_lost.closed_at = current_month
        manager_won.closed_at = current_month
        await session.commit()

        trend = await get_conversion_trend(session, owner_tg.id, months=6)
        assert trend is not None
        current = trend[-1]
        assert current["won"] == 2
        assert current["lost"] == 1
        assert current["closed"] == 3
        assert current["conversion"] == 67
        assert current["won_amount"] == 4000

        team_report = await get_team_sales_report(session, owner_tg.id, months=6)
        assert team_report is not None
        assert {item["name"] for item in team_report} == {"Owner", "Manager"}
        manager_row = next(item for item in team_report if item["name"] == "Manager")
        owner_row = next(item for item in team_report if item["name"] == "Owner")
        assert (manager_row["won"], manager_row["lost"], manager_row["conversion"]) == (1, 0, 100)
        assert manager_row["won_amount"] == 2500
        assert (owner_row["won"], owner_row["lost"], owner_row["conversion"]) == (1, 1, 50)
        assert owner_row["won_amount"] == 1500

        personal_report = await get_team_sales_report(session, manager_tg.id, months=6)
        assert personal_report is not None
        assert len(personal_report) == 1
        assert personal_report[0]["name"] == "Manager"

    await engine.dispose()


def test_analytics_menu_exposes_monthly_conversion_and_team_report():
    from app.bot.keyboards.main import analytics_menu_keyboard

    labels = [button.text for row in analytics_menu_keyboard().keyboard for button in row]
    assert "📈 Конверсия по месяцам" in labels
    assert "👥 Отчёт по команде" in labels
