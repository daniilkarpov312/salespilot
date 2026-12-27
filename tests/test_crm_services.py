from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo
from types import SimpleNamespace

import pytest
from sqlalchemy import BigInteger
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.database.base import Base
from app.database import models  # noqa: F401
from app.services.accounts import get_or_create_user
from app.services.audit import list_audit_events
from app.services.import_export import import_clients
from app.services.analytics import get_dashboard_stats
from app.services.clients import (
    add_client, add_client_note, get_client, list_client_notes, list_clients,
    list_client_activity, set_client_archived, set_client_followup, update_client_field,
)
from app.services.deals import create_deal, list_deal_history, list_deals, update_deal_details, update_deal_stage
from app.services.pipelines import add_pipeline_stage, create_pipeline, list_pipelines, list_pipeline_stages, remove_pipeline_stage
from app.services.sales_targets import get_sales_target_progress, set_sales_target
from app.services.tasks import complete_task, create_task, list_tasks, update_task
from app.services.templates import create_template, delete_template, get_template, list_templates


def test_monetary_columns_support_large_values():
    assert isinstance(models.Deal.__table__.c.amount_minor.type, BigInteger)
    assert isinstance(models.SalesTarget.__table__.c.amount_target_minor.type, BigInteger)



@pytest.mark.asyncio
async def test_personal_workspace_client_deal_and_task_flow():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    telegram_user = SimpleNamespace(id=777001, username="tester", first_name="Тест")

    async with factory() as session:
        user, organization = await get_or_create_user(session, telegram_user)
        assert user.telegram_id == 777001
        assert organization.kind == "personal"

        with pytest.raises(ValueError, match="Имя или название"):
            await add_client(session, telegram_user.id, " ")
        with pytest.raises(ValueError, match="email"):
            await add_client(
                session, telegram_user.id, "Проверка длины", email="x" * 255
            )

        template = await create_template(session, telegram_user.id, "Первичный контакт", "Здравствуйте! Чем могу помочь?")
        assert (await get_template(session, telegram_user.id, template.id)).body == "Здравствуйте! Чем могу помочь?"
        assert len(await list_templates(session, telegram_user.id)) == 1

        client = await add_client(session, telegram_user.id, "Иван Петров", "+79990000000")
        with pytest.raises(ValueError, match="от 0 до 2 000 000 000"):
            await create_deal(session, telegram_user.id, client.id, "Тест", -1)
        with pytest.raises(ValueError, match="от 0 до 2 000 000 000"):
            await create_deal(session, telegram_user.id, client.id, "Тест", 200_000_000_001)
        with pytest.raises(ValueError, match="рублях"):
            await create_deal(session, telegram_user.id, client.id, "Тест", 100, "EUR")
        with pytest.raises(ValueError, match="Название задачи"):
            await create_task(session, telegram_user.id, " ")
        company = await add_client(
            session, telegram_user.id, "ООО Ромашка", "+79991110000",
            client_type="company", company_name="ООО Ромашка",
            contact_name="Иванов Иван", tax_id="7700000000", address="Москва", industry="IT",
        )
        assert (await get_client(session, telegram_user.id, company.id)).contact_name == "Иванов Иван"
        clients = await list_clients(session, telegram_user.id)
        assert len(clients) == 2
        assert clients[0].name == "ООО Ромашка"
        assert (await get_client(session, telegram_user.id, client.id)).id == client.id
        assert await update_client_field(session, telegram_user.id, client.id, "email", "ivan@example.com") is True
        assert (await get_client(session, telegram_user.id, client.id)).email == "ivan@example.com"
        assert await add_client_note(session, telegram_user.id, client.id, "Позвонил, ждёт предложение.") is True
        followup_at = datetime.now(timezone.utc) + timedelta(days=1)
        assert await set_client_followup(session, telegram_user.id, client.id, followup_at) is True
        scheduled_client = await get_client(session, telegram_user.id, client.id)
        assert scheduled_client.next_contact_at.replace(tzinfo=timezone.utc) == followup_at
        assert scheduled_client.contact_reminded_at is None
        assert await set_client_followup(session, telegram_user.id, client.id, None) is True
        cleared_client = await get_client(session, telegram_user.id, client.id)
        assert cleared_client.next_contact_at is None
        notes = await list_client_notes(session, telegram_user.id, client.id)
        assert len(notes) == 1 and notes[0].details == "Позвонил, ждёт предложение."

        with pytest.raises(ValueError, match="целым количеством копеек"):
            await create_deal(session, telegram_user.id, client.id, "Дробная сумма", 1250.5)
        deal = await create_deal(session, telegram_user.id, client.id, "Тестовая сделка", 1250000)
        deals = await list_deals(session, telegram_user.id)
        assert len(deals) == 1
        assert deals[0].id == deal.id
        assert deals[0].amount_minor == 1250000
        assert await update_deal_stage(session, telegram_user.id, deal.id, "negotiation") is True
        with pytest.raises(ValueError, match="причину"):
            await update_deal_stage(session, telegram_user.id, deal.id, "lost")
        with pytest.raises(ValueError, match="2000 символов"):
            await update_deal_stage(session, telegram_user.id, deal.id, "lost", "Причина " * 300)
        assert await update_deal_stage(session, telegram_user.id, deal.id, "lost", "Не подошла цена") is True
        assert await update_deal_stage(session, telegram_user.id, deal.id, "won") is True
        history = await list_deal_history(session, telegram_user.id, deal.id)
        assert any(event.action == "deal.stage_changed" for event in history)
        assert all(event.deal_id == deal.id for event in history)
        await session.refresh(deal)
        first_won_at = deal.closed_at
        assert first_won_at is not None
        assert await update_deal_stage(session, telegram_user.id, deal.id, "won") is True
        await session.refresh(deal)
        assert deal.closed_at == first_won_at
        stats = await get_dashboard_stats(session, telegram_user.id)
        assert stats["clients"] == 2
        assert stats["deals"] == 1
        assert stats["won"] == 1
        assert stats["won_amount"] == 12500
        with pytest.raises(ValueError, match="целым количеством копеек"):
            await set_sales_target(session, telegram_user.id, 2000.5)
        await set_sales_target(session, telegram_user.id, 2_000_000)
        with pytest.raises(ValueError, match="Telegram ID"):
            await set_sales_target(session, telegram_user.id, 1000, 0)
        with pytest.raises(ValueError, match="Telegram ID"):
            await get_sales_target_progress(session, telegram_user.id, True)
        target_progress = await get_sales_target_progress(session, telegram_user.id)
        assert target_progress["target_minor"] == 2_000_000
        assert target_progress["sold_minor"] == 1_250_000
        assert target_progress["progress"] == 62
        assert any(item["key"] == "new" for item in await list_pipeline_stages(session, telegram_user.id))
        await add_pipeline_stage(session, telegram_user.id, "demo", "Демонстрация")
        assert await update_deal_stage(session, telegram_user.id, deal.id, "demo") is True
        with pytest.raises(ValueError, match="сделки"):
            await remove_pipeline_stage(session, telegram_user.id, "demo")
        assert await update_deal_stage(session, telegram_user.id, deal.id, "won") is True
        assert await remove_pipeline_stage(session, telegram_user.id, "demo") is True

        due_at = datetime.now(timezone.utc) + timedelta(hours=1)
        task = await create_task(
            session, telegram_user.id, "Позвонить клиенту", due_at, client_id=client.id
        )
        assert task.client_id == client.id
        task.reminded_at = datetime.now(timezone.utc)
        await session.flush()
        tasks = await list_tasks(session, telegram_user.id)
        assert len(tasks) == 1
        assert tasks[0].id == task.id
        assert tasks[0].due_at is not None
        updated_due = datetime.now(timezone.utc) + timedelta(days=2)
        assert await update_task(session, telegram_user.id, task.id, title="Новый срок звонка", due_at=updated_due) is True
        updated_tasks = await list_tasks(session, telegram_user.id)
        assert updated_tasks[0].title == "Новый срок звонка"
        assert updated_tasks[0].due_at is not None
        assert updated_tasks[0].reminded_at is None
        task.reminded_at = datetime.now(timezone.utc)
        await session.flush()
        assert await update_task(session, telegram_user.id, task.id, clear_due=True) is True
        cleared_task = (await list_tasks(session, telegram_user.id))[0]
        assert cleared_task.due_at is None
        assert cleared_task.reminded_at is None
        assert await complete_task(session, telegram_user.id, task.id) is True
        assert await list_tasks(session, telegram_user.id) == []

        user.timezone = "America/Los_Angeles"
        await session.commit()
        local_zone = ZoneInfo("America/Los_Angeles")
        local_today = datetime.now(local_zone).date()
        recurring_due = datetime.combine(
            local_today + timedelta(days=1), time(12, 0), tzinfo=local_zone
        ).astimezone(timezone.utc)
        recurring_until = (local_today + timedelta(days=3))
        recurring = await create_task(
            session,
            telegram_user.id,
            "Ежедневный контроль",
            recurring_due,
            recurrence_rule="daily",
            recurrence_until=recurring_until,
        )
        assert recurring.recurrence_rule == "daily"
        with pytest.raises(ValueError, match="позже даты окончания"):
            await update_task(
                session, telegram_user.id, recurring.id,
                due_at=datetime.now(timezone.utc) + timedelta(days=5),
            )

        local_day_end = datetime.combine(local_today, time(23, 0), tzinfo=local_zone)
        local_day_end_task = await create_task(
            session,
            telegram_user.id,
            "Задача в конце местного дня",
            local_day_end.astimezone(timezone.utc),
            recurrence_rule="daily",
            recurrence_until=local_today,
        )
        rescheduled_local_day_end = datetime.combine(
            local_today, time(23, 30), tzinfo=local_zone
        ).astimezone(timezone.utc)
        assert await update_task(
            session,
            telegram_user.id,
            local_day_end_task.id,
            due_at=rescheduled_local_day_end,
        ) is True
        assert await complete_task(session, telegram_user.id, local_day_end_task.id) is True
        assert await complete_task(session, telegram_user.id, recurring.id) is True
        next_occurrence = next(
            item for item in await list_tasks(session, telegram_user.id)
            if item.title == recurring.title
        )
        assert next_occurrence.title == recurring.title
        assert next_occurrence.recurrence_rule == "daily"
        assert next_occurrence.due_at is not None
        assert await complete_task(session, telegram_user.id, next_occurrence.id) is True
        third_occurrence = next(
            item for item in await list_tasks(session, telegram_user.id)
            if item.title == recurring.title
        )
        assert await complete_task(session, telegram_user.id, third_occurrence.id) is True
        assert await list_tasks(session, telegram_user.id) == []
        with pytest.raises(ValueError, match="нужны срок"):
            await create_task(
                session,
                telegram_user.id,
                "Некорректная повторяющаяся задача",
                recurrence_rule="weekly",
                recurrence_until=date.today() + timedelta(days=7),
            )

        assert await set_client_archived(session, telegram_user.id, client.id, True) is True
        assert len(await list_clients(session, telegram_user.id)) == 1
        assert await set_client_archived(session, telegram_user.id, client.id, False) is True
        assert len(await list_clients(session, telegram_user.id)) == 2
        assert await delete_template(session, telegram_user.id, template.id) is True
        assert await list_templates(session, telegram_user.id) == []

        imported, skipped = await import_clients(session, telegram_user.id, [
            {"name": "Дубликат по телефону", "phone": "+7 (999) 000-00-00", "type": "person"},
            {"name": "Дубликат по ИНН", "phone": "", "tax_id": "77 0000 0000", "type": "company"},
            {"name": "Новый импортированный клиент", "phone": "+79998887766", "tax_id": "7800000000", "type": "company"},
        ])
        assert imported == 1
        assert skipped == 2
        assert any(item.name == "Новый импортированный клиент" for item in await list_clients(session, telegram_user.id))
        audit = await list_audit_events(session, telegram_user.id)
        assert any(event.action == "client.note" for event, _actor in audit)
        next_contact = datetime.now(timezone.utc) + timedelta(days=2)
        scheduled_deal = await update_deal_details(
            session, telegram_user.id, deal.id, next_contact_at=next_contact
        )
        assert scheduled_deal is not None
        assert scheduled_deal.next_contact_at.replace(tzinfo=timezone.utc) == next_contact
        cleared_deal = await update_deal_details(
            session, telegram_user.id, deal.id, clear_next_contact_at=True
        )
        assert cleared_deal is not None
        assert cleared_deal.next_contact_at is None
        deal_history = await list_deal_history(session, telegram_user.id, deal.id)
        assert any(event.action == "deal.followup_scheduled" for event in deal_history)
        assert any(event.action == "deal.followup_cleared" for event in deal_history)

    await engine.dispose()


@pytest.mark.asyncio
async def test_records_are_isolated_between_personal_workspaces():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    owner_a = SimpleNamespace(id=777101, username="owner_a", first_name="А")
    owner_b = SimpleNamespace(id=777102, username="owner_b", first_name="Б")

    async with factory() as session:
        await get_or_create_user(session, owner_a)
        await get_or_create_user(session, owner_b)

        client_b = await add_client(session, owner_b.id, "Чужой клиент", "+79990000102")
        deal_b = await create_deal(session, owner_b.id, client_b.id, "Чужая сделка", 50000)
        task_b = await create_task(session, owner_b.id, "Чужая задача")

        # A guessed or forwarded database ID must never cross workspace boundaries.
        assert await get_client(session, owner_a.id, client_b.id) is None
        assert await list_client_notes(session, owner_a.id, client_b.id) == []
        assert await list_client_activity(session, owner_a.id, client_b.id) == []
        assert await update_client_field(session, owner_a.id, client_b.id, "phone", "+79990000999") is False
        assert await add_client_note(session, owner_a.id, client_b.id, "Попытка доступа") is False
        assert await set_client_archived(session, owner_a.id, client_b.id, True) is False

        with pytest.raises(ValueError, match="Клиент не найден"):
            await create_deal(session, owner_a.id, client_b.id, "Поддельная сделка", 10000)
        assert await list_deals(session, owner_a.id) == []
        assert await update_deal_stage(session, owner_a.id, deal_b.id, "won") is False

        assert await list_tasks(session, owner_a.id) == []
        assert await complete_task(session, owner_a.id, task_b.id) is False
        assert await update_task(session, owner_a.id, task_b.id, title="Подмена задачи") is False

        # The original owner retains access and the attempted operations changed nothing.
        assert (await get_client(session, owner_b.id, client_b.id)).phone == "+79990000102"
        assert (await list_deals(session, owner_b.id))[0].id == deal_b.id
        assert (await list_tasks(session, owner_b.id))[0].id == task_b.id

    await engine.dispose()


@pytest.mark.asyncio
async def test_import_service_rejects_oversized_and_malformed_rows():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    telegram_user = SimpleNamespace(id=777099, username="import_guard", first_name="Import")

    async with factory() as session:
        await get_or_create_user(session, telegram_user)
        with pytest.raises(ValueError, match="не более 500"):
            await import_clients(session, telegram_user.id, [
                {"name": f"Клиент {index}"} for index in range(501)
            ])
        with pytest.raises(ValueError, match="от 2 до 200"):
            await import_clients(session, telegram_user.id, [{"name": " "}])
        with pytest.raises(ValueError, match="comment"):
            await import_clients(session, telegram_user.id, [
                {"name": "Клиент", "comment": "x" * 4001}
            ])
        with pytest.raises(ValueError, match="тип клиента"):
            await import_clients(session, telegram_user.id, [
                {"name": "Клиент", "type": "unknown"}
            ])
        with pytest.raises(ValueError, match="некорректный формат"):
            await import_clients(session, telegram_user.id, ["not a record"])
        assert await list_clients(session, telegram_user.id) == []

    await engine.dispose()



@pytest.mark.asyncio
async def test_independent_pipelines_keep_deals_and_stages_isolated():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    telegram_user = SimpleNamespace(id=778001, username="pipeline_tester", first_name="Воронки")

    async with factory() as session:
        await get_or_create_user(session, telegram_user)
        client = await add_client(session, telegram_user.id, "Клиент для воронок")
        pipelines = await list_pipelines(session, telegram_user.id)
        assert len(pipelines) == 1
        default_pipeline = pipelines[0]
        custom_pipeline = await create_pipeline(session, telegram_user.id, "Корпоративные продажи")
        assert custom_pipeline.id != default_pipeline.id

        default_deal = await create_deal(
            session, telegram_user.id, client.id, "Сделка основная", 10000,
            pipeline_id=default_pipeline.id,
        )
        custom_deal = await create_deal(
            session, telegram_user.id, client.id, "Сделка корпоративная", 20000,
            pipeline_id=custom_pipeline.id,
        )
        assert default_deal.pipeline_id == default_pipeline.id
        assert custom_deal.pipeline_id == custom_pipeline.id

        await add_pipeline_stage(
            session, telegram_user.id, "legal_review", "Юридическая проверка",
            pipeline_id=custom_pipeline.id,
        )
        assert "legal_review" in {
            item["key"] for item in await list_pipeline_stages(
                session, telegram_user.id, custom_pipeline.id
            )
        }
        assert "legal_review" not in {
            item["key"] for item in await list_pipeline_stages(
                session, telegram_user.id, default_pipeline.id
            )
        }
        assert await update_deal_stage(
            session, telegram_user.id, custom_deal.id, "legal_review"
        ) is True
        with pytest.raises(ValueError, match="этапы её воронки"):
            await update_deal_stage(
                session, telegram_user.id, default_deal.id, "legal_review"
            )

        default_stats = await get_dashboard_stats(
            session, telegram_user.id, pipeline_id=default_pipeline.id
        )
        custom_stats = await get_dashboard_stats(
            session, telegram_user.id, pipeline_id=custom_pipeline.id
        )
        assert default_stats["deals"] == 1
        assert custom_stats["deals"] == 1
        assert custom_stats["pipeline"] == "Корпоративные продажи"


    await engine.dispose()
