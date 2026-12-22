from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.bot.handlers.help import help_handler
from app.bot.handlers.playbook import objection_handler, playbook_handler


@pytest.mark.asyncio
async def test_help_handler_sends_one_complete_message():
    message = SimpleNamespace(answer=AsyncMock())
    await help_handler(message)
    message.answer.assert_awaited_once()
    help_text = message.answer.await_args.args[0]
    assert "/playbook" in help_text
    assert "/objection" in help_text


@pytest.mark.asyncio
async def test_playbook_handlers_show_topics_and_objection_guidance():
    menu_message = SimpleNamespace(answer=AsyncMock())
    await playbook_handler(menu_message)
    menu_message.answer.assert_awaited_once()
    assert "/objection дорого" in menu_message.answer.await_args.args[0]

    objection_message = SimpleNamespace(text="/objection дорого", answer=AsyncMock())
    await objection_handler(objection_message)
    objection_message.answer.assert_awaited_once()
    answer = objection_message.answer.await_args.args[0]
    assert "Уточняющий вопрос" in answer
    assert "Следующий шаг" in answer


@pytest.mark.asyncio
async def test_objection_handler_handles_unknown_topic():
    message = SimpleNamespace(text="/objection совсем другое", answer=AsyncMock())
    await objection_handler(message)
    assert "Не нашёл" in message.answer.await_args.args[0]


@pytest.mark.asyncio
async def test_sales_techniques_include_steps_and_real_dialogue_practice():
    from app.bot.handlers.menus import TECHNIQUES, technique_detail

    assert {"🧩 SPIN", "✨ FAB", "📣 AIDA", "🤝 Выявление потребности",
            "🔒 Закрытие сделки", "🎭 Тренировка диалога"} <= set(TECHNIQUES)

    for label in TECHNIQUES:
        message = SimpleNamespace(text=label, answer=AsyncMock())
        await technique_detail(message)
        message.answer.assert_awaited_once()
        body = message.answer.await_args.args[0]
        assert "🗣 Пример отработки:" in body
        assert "⚠️ Важно:" in body


def test_client_card_keyboard_exposes_compact_actions():
    from app.bot.handlers.crm import _client_card_keyboard

    keyboard = _client_card_keyboard(42)
    labels = [button.text for row in keyboard.inline_keyboard for button in row]
    callbacks = [button.callback_data for row in keyboard.inline_keyboard for button in row]
    assert labels == ["✏️ Редактировать", "📝 Добавить заметку", "📚 История", "🗂 В архив"]
    assert callbacks == ["client:edit:42", "client:note:42", "client:history:42", "client:archive:42:1"]
