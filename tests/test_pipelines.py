from datetime import date
from types import SimpleNamespace

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.database.base import Base
from app.database import models  # noqa: F401
from app.services.accounts import get_or_create_user
from app.services.clients import add_client
from app.services.deals import create_deal, get_deal, update_deal_details, update_deal_stage
from app.services.pipelines import (
    add_pipeline_stage, list_pipeline_stages, list_pipelines, move_pipeline_stage,
    remove_pipeline_stage, set_pipeline_stage_requirements,
)


@pytest.mark.asyncio
async def test_custom_pipeline_stages_and_used_stage_protection():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    telegram_user = SimpleNamespace(id=990001, username="pipeline", first_name="Pipeline")

    async with factory() as session:
        _, organization = await get_or_create_user(session, telegram_user)
        defaults = await list_pipeline_stages(session, telegram_user.id)
        assert [item["key"] for item in defaults] == [
            "new", "contacted", "negotiation", "proposal", "won", "lost"
        ]

        stages = await add_pipeline_stage(session, telegram_user.id, "qualified", "Квалификация")
        assert [item["key"] for item in stages][-2:] == ["won", "lost"]
        assert any(item["key"] == "qualified" for item in stages)

        stages = await move_pipeline_stage(session, telegram_user.id, "qualified", "up")
        keys = [item["key"] for item in stages]
        assert keys.index("qualified") == keys.index("proposal") - 1
        stages = await move_pipeline_stage(session, telegram_user.id, "qualified", "down")
        keys = [item["key"] for item in stages]
        assert keys.index("qualified") == keys.index("proposal") + 1
        with pytest.raises(ValueError, match="остаются в конце"):
            await move_pipeline_stage(session, telegram_user.id, "won", "up")
        with pytest.raises(ValueError, match="всегда остаётся первым"):
            await move_pipeline_stage(session, telegram_user.id, "new", "up")
        with pytest.raises(ValueError, match="всегда остаётся первым"):
            await move_pipeline_stage(session, telegram_user.id, "new", "down")
        with pytest.raises(ValueError, match="границе"):
            await move_pipeline_stage(session, telegram_user.id, "contacted", "up")

        client = await add_client(session, telegram_user.id, "Тестовый клиент")
        deal = await create_deal(session, telegram_user.id, client.id, "Тестовая сделка", 10000)
        assert await update_deal_stage(session, telegram_user.id, deal.id, "qualified") is True
        with pytest.raises(ValueError, match="есть сделки"):
            await remove_pipeline_stage(session, telegram_user.id, "qualified")
        with pytest.raises(ValueError, match="Неизвестный этап"):
            await update_deal_stage(session, telegram_user.id, deal.id, "not_a_stage")

        assert await remove_pipeline_stage(session, telegram_user.id, "missing") is False
        with pytest.raises(ValueError, match="(?i)удалить нельзя"):
            await remove_pipeline_stage(session, telegram_user.id, "new")
        with pytest.raises(ValueError, match="(?i)удалить нельзя"):
            await remove_pipeline_stage(session, telegram_user.id, "won")

    await engine.dispose()


def test_new_deal_client_picker_uses_clear_names_and_ids():
    from app.bot.keyboards.main import deal_client_select_keyboard

    markup = deal_client_select_keyboard([(17, "ООО Ромашка"), (18, "Иван Петров")])
    labels = [button.text for row in markup.keyboard for button in row]

    assert labels == [
        "👤 ООО Ромашка · #17",
        "👤 Иван Петров · #18",
        "⬅️ К сделкам",
    ]


@pytest.mark.asyncio
async def test_stage_requirements_block_transition_until_deal_fields_are_filled():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    telegram_user = SimpleNamespace(id=990002, username="stage_rules", first_name="Stage Rules")

    async with factory() as session:
        await get_or_create_user(session, telegram_user)
        client = await add_client(session, telegram_user.id, "Клиент для проверки")
        deal = await create_deal(session, telegram_user.id, client.id, "Коммерческое предложение", 250000)
        pipelines = await list_pipelines(session, telegram_user.id)
        pipeline = next(item for item in pipelines if item.is_default)

        await set_pipeline_stage_requirements(
            session,
            telegram_user.id,
            pipeline.id,
            "proposal",
            ["contact_person", "next_step", "proposal_sent_at"],
        )
        with pytest.raises(ValueError, match="Контактное лицо.*Следующий шаг.*Дата отправки предложения"):
            await update_deal_stage(session, telegram_user.id, deal.id, "proposal")

        updated = await update_deal_details(
            session,
            telegram_user.id,
            deal.id,
            contact_person="Анна",
            next_step="Позвонить и согласовать условия",
            proposal_sent_at=date(2026, 12, 26),
        )
        assert updated is not None
        assert updated.contact_person == "Анна"
        assert updated.next_step == "Позвонить и согласовать условия"
        assert updated.proposal_sent_at == date(2026, 12, 26)
        assert await update_deal_stage(session, telegram_user.id, deal.id, "proposal") is True

    await engine.dispose()


@pytest.mark.asyncio
async def test_get_deal_returns_only_a_deal_visible_in_the_active_workspace():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    telegram_user = SimpleNamespace(id=990003, username="deal_card", first_name="Deal Card")

    async with factory() as session:
        await get_or_create_user(session, telegram_user)
        client = await add_client(session, telegram_user.id, "Клиент карточки")
        deal = await create_deal(session, telegram_user.id, client.id, "Карточка сделки", 125000)
        assert await get_deal(session, telegram_user.id, deal.id) == deal
        assert await get_deal(session, telegram_user.id, deal.id + 100000) is None

        assert await update_deal_stage(session, telegram_user.id, deal.id, "won") is True
        assert deal.stage == "won"
        assert deal.closed_at is not None
        assert deal.lost_reason is None

        lost_deal = await create_deal(session, telegram_user.id, client.id, "Сделка с отказом", 25000)
        assert await update_deal_stage(
            session, telegram_user.id, lost_deal.id, "lost", "Выбрали конкурента"
        ) is True
        assert lost_deal.stage == "lost"
        assert lost_deal.closed_at is not None
        assert lost_deal.lost_reason == "Выбрали конкурента"

    await engine.dispose()


def test_deal_list_and_card_keyboards_offer_fast_navigation():
    from app.bot.keyboards.main import deal_card_keyboard, deal_list_keyboard

    listing = deal_list_keyboard([(17, "Поставка оборудования")])
    assert listing.inline_keyboard[0][0].callback_data == "deal:open:17"
    assert listing.inline_keyboard[-1][0].callback_data == "deal:menu"

    card = deal_card_keyboard(
        17, can_edit=True, can_change_stage=True, client_id=42, can_create_task=True
    )
    callbacks = [
        button.callback_data
        for row in card.inline_keyboard
        for button in row
    ]
    assert callbacks == [
        "deal:won:17", "deal:lost:17", "deal:stage:17", "deal:history:17",
        "deal:edit:17", "deal:client:17", "deal:task:17", "deal:list",
    ]

    read_only = deal_card_keyboard(17, can_edit=False, can_change_stage=False)
    assert [
        button.callback_data
        for row in read_only.inline_keyboard
        for button in row
    ] == ["deal:history:17", "deal:list"]

    closed = deal_card_keyboard(17, can_edit=True, can_change_stage=True, is_closed=True)
    closed_callbacks = [
        button.callback_data for row in closed.inline_keyboard for button in row
    ]
    assert "deal:won:17" not in closed_callbacks
    assert "deal:lost:17" not in closed_callbacks


def test_stage_requirement_and_deal_detail_keyboards_are_button_driven():
    from app.bot.keyboards.main import (
        deal_details_fields_keyboard,
        pipeline_requirement_fields_keyboard,
        pipeline_requirement_stage_keyboard,
    )

    stage_markup = pipeline_requirement_stage_keyboard([("proposal", "Предложение")])
    assert stage_markup.keyboard[0][0].text == "📌 Предложение · proposal"

    fields = [("amount", "Сумма сделки"), ("next_step", "Следующий шаг")]
    markup = pipeline_requirement_fields_keyboard(fields, ["amount"])
    labels = [button.text for row in markup.keyboard for button in row]
    assert labels[:2] == ["✅ Сумма сделки · amount", "▫️ Следующий шаг · next_step"]
    assert "💾 Сохранить требования" in labels

    deal_markup = deal_details_fields_keyboard()
    deal_labels = [button.text for row in deal_markup.keyboard for button in row]
    assert "💰 Сумма сделки" in deal_labels
    assert "👤 Контактное лицо" in deal_labels
    assert "🧭 Следующий шаг" in deal_labels
    assert "📅 Дата предложения" in deal_labels
    assert "✅ Готово" in deal_labels


def test_quick_lost_reason_keyboard_has_contextual_placeholder():
    from app.bot.keyboards.main import deal_lost_reason_keyboard

    markup = deal_lost_reason_keyboard()
    assert markup.keyboard[0][0].text == "⬅️ К карточке сделки"
    assert markup.input_field_placeholder == "Укажите причину отказа или вернитесь к сделке"



@pytest.mark.asyncio
async def test_stage_requirements_are_pipeline_specific_and_reject_whitespace_contacts():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    telegram_user = SimpleNamespace(id=990004, username="pipeline_requirements", first_name="Requirements")

    async with factory() as session:
        await get_or_create_user(session, telegram_user)
        client = await add_client(session, telegram_user.id, "Клиент с контактами")
        client.phone = "   "
        client.email = "  "
        await session.flush()

        pipelines = await list_pipelines(session, telegram_user.id)
        default_pipeline = next(item for item in pipelines if item.is_default)
        second_pipeline = await __import__(
            "app.services.pipelines", fromlist=["create_pipeline"]
        ).create_pipeline(session, telegram_user.id, "Отдельная воронка")

        await set_pipeline_stage_requirements(
            session, telegram_user.id, default_pipeline.id, "proposal",
            ["client_phone", "client_email"],
        )

        default_deal = await create_deal(
            session, telegram_user.id, client.id, "Сделка основной воронки", 10000,
            pipeline_id=default_pipeline.id,
        )
        with pytest.raises(ValueError, match="Телефон клиента.*Email клиента"):
            await update_deal_stage(session, telegram_user.id, default_deal.id, "proposal")

        # The second pipeline has no rules for the same stage.
        second_deal = await create_deal(
            session, telegram_user.id, client.id, "Сделка второй воронки", 10000,
            pipeline_id=second_pipeline.id,
        )
        assert await update_deal_stage(session, telegram_user.id, second_deal.id, "proposal") is True

        client.phone = "+79990001122"
        client.email = "client@example.com"
        await session.flush()
        assert await update_deal_stage(session, telegram_user.id, default_deal.id, "proposal") is True

    await engine.dispose()
