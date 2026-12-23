from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from aiogram.types import ReplyKeyboardMarkup

from app.bot.keyboards.main import clients_menu_keyboard, import_confirm_keyboard, main_menu_keyboard
from app.bot.ui import NAVIGATION_BUTTONS, DeleteIncomingMessageMiddleware, _screen_messages, _screen_reply_markups, send_screen


@pytest.mark.asyncio
async def test_send_screen_deletes_previous_screen_before_sending_next():
    _screen_messages.clear()
    sent = SimpleNamespace(message_id=202)
    bot = SimpleNamespace(delete_message=AsyncMock())
    message = SimpleNamespace(
        chat=SimpleNamespace(id=1001, type="private"),
        bot=bot,
        answer=AsyncMock(return_value=sent),
    )
    _screen_messages[1001] = 201

    result = await send_screen(message, "Новый экран", reply_markup="keyboard")

    bot.delete_message.assert_awaited_once_with(chat_id=1001, message_id=201)
    message.answer.assert_awaited_once_with("Новый экран", reply_markup="keyboard")
    assert result is sent
    assert _screen_messages[1001] == 202


@pytest.mark.asyncio
async def test_incoming_message_is_deleted_after_handler_finishes():
    event = SimpleNamespace(chat=SimpleNamespace(type="private"), delete=AsyncMock())
    handler = AsyncMock(return_value="handled")
    middleware = DeleteIncomingMessageMiddleware()

    result = await middleware(handler, event, {})

    assert result == "handled"
    handler.assert_awaited_once_with(event, {})
    event.delete.assert_awaited_once()


@pytest.mark.asyncio
async def test_incoming_message_is_deleted_even_if_handler_fails():
    event = SimpleNamespace(chat=SimpleNamespace(type="private"), delete=AsyncMock())

    async def failing_handler(_event, _data):
        raise RuntimeError("handler failure")

    middleware = DeleteIncomingMessageMiddleware()
    with pytest.raises(RuntimeError, match="handler failure"):
        await middleware(failing_handler, event, {})
    event.delete.assert_awaited_once()


@pytest.mark.asyncio
async def test_general_navigation_clears_form_before_opening_another_section():
    event = SimpleNamespace(chat=SimpleNamespace(type="private"), text="👥 Клиенты", delete=AsyncMock())
    calls = []
    state = SimpleNamespace(clear=AsyncMock(side_effect=lambda: calls.append("clear")))

    async def handler(_event, _data):
        calls.append("handler")
        return "opened"

    middleware = DeleteIncomingMessageMiddleware()
    result = await middleware(handler, event, {"state": state})

    assert result == "opened"
    assert calls == ["clear", "handler"]
    state.clear.assert_awaited_once()


@pytest.mark.asyncio
async def test_stateful_back_button_runs_handler_before_form_cleanup():
    event = SimpleNamespace(chat=SimpleNamespace(type="private"), text="⬅️ К выбору сделки", delete=AsyncMock())
    calls = []
    state = SimpleNamespace(clear=AsyncMock(side_effect=lambda: calls.append("clear")))

    async def handler(_event, _data):
        calls.append("handler")
        return "back"

    middleware = DeleteIncomingMessageMiddleware()
    result = await middleware(handler, event, {"state": state})

    assert result == "back"
    assert calls == ["handler", "clear"]
    state.clear.assert_awaited_once()


@pytest.mark.asyncio
async def test_any_command_clears_an_unfinished_form_before_handling_command():
    event = SimpleNamespace(chat=SimpleNamespace(type="private"), text="/deals", delete=AsyncMock())
    state = SimpleNamespace(clear=AsyncMock())
    handler = AsyncMock(return_value="opened")
    middleware = DeleteIncomingMessageMiddleware()

    result = await middleware(handler, event, {"state": state})

    assert result == "opened"
    state.clear.assert_awaited_once()
    handler.assert_awaited_once_with(event, {"state": state})


@pytest.mark.asyncio
async def test_send_screen_keeps_last_section_keyboard_on_followup_screens():
    _screen_messages.clear()
    _screen_reply_markups.clear()
    sent = SimpleNamespace(message_id=303)
    bot = SimpleNamespace(delete_message=AsyncMock())
    message = SimpleNamespace(
        chat=SimpleNamespace(id=1002, type="private"),
        bot=bot,
        answer=AsyncMock(return_value=sent),
    )

    section_keyboard = clients_menu_keyboard()
    await send_screen(message, "Раздел клиентов", reply_markup=section_keyboard)
    await send_screen(message, "Введите имя клиента")

    assert message.answer.await_args.kwargs["reply_markup"] is section_keyboard
    assert _screen_reply_markups[1002] is section_keyboard


@pytest.mark.asyncio
async def test_send_screen_adds_main_menu_keyboard_when_no_section_was_opened():
    _screen_messages.clear()
    _screen_reply_markups.clear()
    sent = SimpleNamespace(message_id=404)
    bot = SimpleNamespace(delete_message=AsyncMock())
    message = SimpleNamespace(
        chat=SimpleNamespace(id=1003, type="private"),
        bot=bot,
        answer=AsyncMock(return_value=sent),
    )

    await send_screen(message, "Системное сообщение")

    markup = message.answer.await_args.kwargs["reply_markup"]
    assert isinstance(markup, ReplyKeyboardMarkup)
    assert [button.text for row in markup.keyboard for button in row] == [
        button.text for row in main_menu_keyboard().keyboard for button in row
    ]


def test_main_menu_does_not_repeat_home_navigation_button():
    labels = [button.text for row in main_menu_keyboard().keyboard for button in row]

    assert "🏠 Главная" not in labels
    assert "👥 Клиенты" in labels
    assert "💼 Сделки" in labels
    assert "⚙️ Ещё" in labels


@pytest.mark.asyncio
async def test_cancel_command_clears_unfinished_form(monkeypatch):
    from app.bot.handlers import start

    message = SimpleNamespace()
    state = SimpleNamespace(clear=AsyncMock())
    send = AsyncMock()
    monkeypatch.setattr(start, "send_screen", send)

    await start.cancel_handler(message, state)

    state.clear.assert_awaited_once()
    send.assert_awaited_once_with(
        message,
        "Текущее действие отменено. Главное меню SalesPilot.",
        reply_markup=main_menu_keyboard(),
    )



@pytest.mark.parametrize(
    "button",
    [
        "⬅️ В команду",
        "⬅️ В организацию",
        "⬅️ К выбору сделки",
        "❌ Отмена",
    ],
)
def test_back_and_cancel_buttons_clear_unfinished_forms(button):
    assert button in NAVIGATION_BUTTONS



def test_import_confirmation_uses_buttons_not_typed_yes_no():
    labels = [button.text for row in import_confirm_keyboard().keyboard for button in row]

    assert "✅ Подтвердить импорт" in labels
    assert "❌ Отмена" in labels
    assert "Да" not in labels
    assert "Нет" not in labels
