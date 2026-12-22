from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.bot.ui import DeleteIncomingMessageMiddleware, _screen_messages, send_screen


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
async def test_navigation_clears_an_unfinished_form_before_handling_button():
    event = SimpleNamespace(chat=SimpleNamespace(type="private"), text="👥 Клиенты", delete=AsyncMock())
    state = SimpleNamespace(clear=AsyncMock())
    handler = AsyncMock(return_value="opened")
    middleware = DeleteIncomingMessageMiddleware()

    result = await middleware(handler, event, {"state": state})

    assert result == "opened"
    state.clear.assert_awaited_once()
    handler.assert_awaited_once_with(event, {"state": state})
