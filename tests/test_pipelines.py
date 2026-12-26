from types import SimpleNamespace

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.database.base import Base
from app.database import models  # noqa: F401
from app.services.accounts import get_or_create_user
from app.services.clients import add_client
from app.services.deals import create_deal, update_deal_stage
from app.services.pipelines import add_pipeline_stage, list_pipeline_stages, move_pipeline_stage, remove_pipeline_stage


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
