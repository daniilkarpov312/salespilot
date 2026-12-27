from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from aiogram.types import ReplyKeyboardMarkup

from app.bot.keyboards.main import clients_menu_keyboard, dentistry_menu_keyboard, import_confirm_keyboard, import_mapping_keyboard, main_menu_keyboard
from app.bot.ui import NAVIGATION_BUTTONS, DeleteIncomingMessageMiddleware, PrivateCallbackMiddleware, _screen_messages, _screen_reply_markups, send_screen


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
async def test_group_messages_are_not_processed_for_privacy():
    event = SimpleNamespace(
        chat=SimpleNamespace(type="group"),
        text="/start",
        delete=AsyncMock(),
    )
    handler = AsyncMock(return_value="must not run")
    middleware = DeleteIncomingMessageMiddleware()

    result = await middleware(handler, event, {})

    assert result is None
    handler.assert_not_awaited()
    event.delete.assert_not_awaited()


@pytest.mark.asyncio
async def test_group_inline_callbacks_are_rejected_for_privacy():
    event = SimpleNamespace(
        message=SimpleNamespace(chat=SimpleNamespace(type="group")),
        answer=AsyncMock(),
    )
    handler = AsyncMock(return_value="must not run")
    middleware = PrivateCallbackMiddleware()

    result = await middleware(handler, event, {})

    assert result is None
    handler.assert_not_awaited()
    event.answer.assert_awaited_once_with()


@pytest.mark.asyncio
async def test_private_inline_callbacks_are_processed():
    event = SimpleNamespace(
        message=SimpleNamespace(chat=SimpleNamespace(type="private")),
        answer=AsyncMock(),
    )
    handler = AsyncMock(return_value="handled")
    middleware = PrivateCallbackMiddleware()

    result = await middleware(handler, event, {})

    assert result == "handled"
    handler.assert_awaited_once_with(event, {})
    event.answer.assert_not_awaited()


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
async def test_stateful_back_handler_owns_fsm_transition():
    event = SimpleNamespace(chat=SimpleNamespace(type="private"), text="⬅️ К выбору сделки", delete=AsyncMock())
    state = SimpleNamespace(clear=AsyncMock(), set_state=AsyncMock(), get_state=AsyncMock(side_effect=["current_step", "previous_step"]))

    async def handler(_event, _data):
        await state.set_state("previous_step")
        return "back"

    middleware = DeleteIncomingMessageMiddleware()
    result = await middleware(handler, event, {"state": state})

    assert result == "back"
    state.set_state.assert_awaited_once_with("previous_step")
    state.clear.assert_not_awaited()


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


@pytest.mark.asyncio
async def test_unmatched_stateful_navigation_clears_form():
    event = SimpleNamespace(chat=SimpleNamespace(type="private"), text="⬅️ К выбору сделки", delete=AsyncMock())
    state = SimpleNamespace(
        clear=AsyncMock(),
        get_state=AsyncMock(side_effect=["new_client_form", "new_client_form"]),
    )
    handler = AsyncMock(return_value="unmatched")
    middleware = DeleteIncomingMessageMiddleware()

    result = await middleware(handler, event, {"state": state})

    assert result == "unmatched"
    state.clear.assert_awaited_once()


def test_import_confirmation_uses_buttons_not_typed_yes_no():
    labels = [button.text for row in import_confirm_keyboard().keyboard for button in row]

    assert "✅ Подтвердить импорт" in labels
    assert "❌ Отмена" in labels
    assert "Да" not in labels
    assert "Нет" not in labels



@pytest.mark.asyncio
async def test_deal_stage_back_returns_to_deal_selection(monkeypatch):
    from app.bot.handlers import deals
    from app.bot.handlers.deals import DealStageForm

    class FakeSession:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

    deal = SimpleNamespace(id=17, title="Продление договора")
    monkeypatch.setattr(deals, "SessionFactory", lambda: FakeSession())
    monkeypatch.setattr(deals, "list_deals", AsyncMock(return_value=[deal]))
    send = AsyncMock()
    monkeypatch.setattr(deals, "send_screen", send)

    message = SimpleNamespace(from_user=SimpleNamespace(id=12345))
    state = SimpleNamespace(
        update_data=AsyncMock(),
        set_state=AsyncMock(),
        clear=AsyncMock(),
    )

    await deals.back_to_deal_selection(message, state)

    state.update_data.assert_awaited_once_with(stage_key=None)
    state.set_state.assert_awaited_once_with(DealStageForm.deal)
    state.clear.assert_not_awaited()
    send.assert_awaited_once()
    assert send.await_args.args[1] == "Выбери сделку:"


def test_import_mapping_keyboard_has_cancel_but_no_confirm_action():
    labels = [button.text for row in import_mapping_keyboard().keyboard for button in row]
    assert labels == ["❌ Отмена"]


@pytest.mark.asyncio
async def test_back_to_deals_works_after_pipeline_selection(monkeypatch):
    from app.bot.handlers import pipelines

    state = SimpleNamespace(set_state=AsyncMock())
    message = SimpleNamespace()
    send = AsyncMock()
    monkeypatch.setattr(pipelines, "send_screen", send)

    await pipelines.cancel_pipeline_selection(message, state)

    state.set_state.assert_awaited_once_with(None)
    send.assert_awaited_once_with(message, "💼 Сделки", reply_markup=pipelines.deals_menu_keyboard())


def test_client_list_keyboard_exposes_add_client_action():
    from app.bot.handlers.crm import _client_list_keyboard, _parse_client_callback

    markup = _client_list_keyboard([])
    buttons = [button for row in markup.inline_keyboard for button in row]

    add_button = next(button for button in buttons if button.text == "➕ Добавить клиента")
    assert add_button.callback_data == "client:add:0"
    assert _parse_client_callback(add_button.callback_data) == ("add", 0, None)


@pytest.mark.asyncio
async def test_clicking_add_client_button_starts_client_name_form(monkeypatch):
    from app.bot.handlers import crm
    from app.bot.handlers.crm import ClientForm

    callback_message = SimpleNamespace()
    callback = SimpleNamespace(
        from_user=SimpleNamespace(id=12345),
        data="client:add:0",
        message=callback_message,
        answer=AsyncMock(),
    )
    state = SimpleNamespace(clear=AsyncMock(), set_state=AsyncMock())
    send = AsyncMock()
    monkeypatch.setattr(crm, "send_screen", send)

    await crm.client_card_actions(callback, state)

    state.clear.assert_awaited_once()
    state.set_state.assert_awaited_once_with(ClientForm.name)
    callback.answer.assert_awaited_once()
    send.assert_awaited_once()
    assert send.await_args.args[0] is callback_message
    assert "Как зовут клиента?" in send.await_args.args[1]
    markup = send.await_args.kwargs["reply_markup"]
    labels = [button.text for row in markup.keyboard for button in row]
    assert "🏢 Добавить компанию" in labels


def test_dentistry_menu_has_back_button():
    rows = [[button.text for button in row] for row in dentistry_menu_keyboard().keyboard]
    assert rows[-1] == ["⬅️ Главное меню"]


def test_main_menu_exposes_dentistry_and_universal_search():
    labels = [button.text for row in main_menu_keyboard().keyboard for button in row]
    assert "🦷 Стоматология" in labels
    assert "🔎 Умный поиск" in labels
    assert "🔎 Умный поиск" in NAVIGATION_BUTTONS


@pytest.mark.asyncio
async def test_send_photo_screen_sends_and_tracks_all_stage_images(monkeypatch):
    from app.bot.ui import _screen_images, send_photo_screen

    _screen_messages.clear()
    _screen_images.clear()
    bot = SimpleNamespace(delete_message=AsyncMock())
    message = SimpleNamespace(
        chat=SimpleNamespace(id=2001, type="private"),
        bot=bot,
        answer_photo=AsyncMock(side_effect=[
            SimpleNamespace(message_id=501),
            SimpleNamespace(message_id=502),
        ]),
        answer=AsyncMock(return_value=SimpleNamespace(message_id=503)),
    )
    await send_photo_screen(
        message,
        "Описание этапов",
        photo="https://example.com/first.jpg",
        caption="Этап 1",
        extra_photos=[("https://example.com/second.jpg", "Этап 2")],
    )
    assert [call.kwargs["photo"] for call in message.answer_photo.await_args_list] == [
        "https://example.com/first.jpg",
        "https://example.com/second.jpg",
    ]
    assert _screen_images[2001] == [501, 502]
    assert _screen_messages[2001] == 503


@pytest.mark.asyncio
async def test_send_screen_removes_every_image_from_previous_gallery():
    from app.bot.ui import _screen_images

    _screen_messages.clear()
    _screen_images.clear()
    sent = SimpleNamespace(message_id=604)
    bot = SimpleNamespace(delete_message=AsyncMock())
    message = SimpleNamespace(
        chat=SimpleNamespace(id=2002, type="private"),
        bot=bot,
        answer=AsyncMock(return_value=sent),
    )
    _screen_messages[2002] = 603
    _screen_images[2002] = [601, 602]
    await send_screen(message, "Новый экран")
    assert [call.kwargs["message_id"] for call in bot.delete_message.await_args_list] == [603, 601, 602]


@pytest.mark.asyncio
async def test_client_card_task_shortcut_starts_linked_task_form(monkeypatch):
    from app.bot.handlers import crm
    from app.bot.handlers.crm import ClientTaskForm

    client = SimpleNamespace(id=12, name="ООО Вектор", owner_user_id=7001, is_archived=False)
    user = SimpleNamespace(id=7001)
    membership = SimpleNamespace(role="owner", permissions={})
    callback_message = SimpleNamespace()
    callback = SimpleNamespace(
        from_user=SimpleNamespace(id=7001),
        data="client:task:12",
        message=callback_message,
        answer=AsyncMock(),
    )
    state = SimpleNamespace(
        clear=AsyncMock(),
        update_data=AsyncMock(),
        set_state=AsyncMock(),
    )

    class SessionContext:
        async def __aenter__(self):
            return object()

        async def __aexit__(self, *_args):
            return False

    monkeypatch.setattr(crm, "SessionFactory", SessionContext)
    monkeypatch.setattr(crm, "get_client", AsyncMock(return_value=client))
    monkeypatch.setattr(
        crm, "get_active_membership",
        AsyncMock(return_value=(user, membership, SimpleNamespace(id=1))),
    )
    send = AsyncMock()
    monkeypatch.setattr(crm, "send_screen", send)

    await crm.client_card_actions(callback, state)

    state.clear.assert_awaited_once()
    state.update_data.assert_awaited_once_with(client_id=12)
    state.set_state.assert_awaited_once_with(ClientTaskForm.title)
    callback.answer.assert_awaited_once()
    send.assert_awaited_once()
    assert "ООО Вектор" in send.await_args.args[1]
    assert "задачу" in send.await_args.args[1].lower()


@pytest.mark.asyncio
async def test_deal_card_renders_context_and_quick_actions(monkeypatch):
    from datetime import date, datetime, timezone
    from app.bot.handlers import deals

    deal = SimpleNamespace(
        id=17,
        title="Поставка оборудования",
        amount_minor=12500000,
        currency="RUB",
        stage="proposal",
        pipeline_id=3,
        client_id=42,
        owner_user_id=7001,
        contact_person="Анна",
        next_step="Согласовать сроки",
        next_contact_at=datetime(2026, 12, 28, 11, 30, tzinfo=timezone.utc),
        proposal_sent_at=date(2026, 12, 26),
        lost_reason=None,
        closed_at=None,
    )
    pipeline = SimpleNamespace(
        id=3,
        name="B2B",
        stages=[{"key": "proposal", "label": "Предложение"}],
    )
    client = SimpleNamespace(id=42, name="ООО Вектор", owner_user_id=7001)
    user = SimpleNamespace(id=7001, timezone="UTC")
    membership = SimpleNamespace(role="owner", permissions={})

    class SessionContext:
        async def __aenter__(self):
            return object()

        async def __aexit__(self, *_args):
            return False

    monkeypatch.setattr(deals, "SessionFactory", SessionContext)
    monkeypatch.setattr(deals, "get_deal", AsyncMock(return_value=deal))
    monkeypatch.setattr(deals, "list_pipelines", AsyncMock(return_value=[pipeline]))
    monkeypatch.setattr(deals, "get_client", AsyncMock(return_value=client))
    monkeypatch.setattr(
        deals, "get_active_membership",
        AsyncMock(return_value=(user, membership, SimpleNamespace(id=1))),
    )
    monkeypatch.setattr(deals, "has_permission", lambda *_args: True)
    send = AsyncMock()
    monkeypatch.setattr(deals, "send_screen", send)
    target = SimpleNamespace()

    assert await deals._send_deal_card(target, 7001, 17) is True

    body = send.await_args.args[1]
    assert "Поставка оборудования" in body
    assert "125 000.00 RUB" in body
    assert "Предложение" in body
    assert "ООО Вектор" in body
    assert "Согласовать сроки" in body
    assert "Следующий контакт: 28.12.2026 11:30" in body
    callbacks = [
        button.callback_data
        for row in send.await_args.kwargs["reply_markup"].inline_keyboard
        for button in row
    ]
    assert callbacks == [
        "deal:won:17", "deal:lost:17", "deal:stage:17", "deal:history:17",
        "deal:edit:17", "deal:client:17", "deal:task:17", "deal:list",
    ]


@pytest.mark.asyncio
async def test_deal_card_stage_shortcut_checks_permission_and_opens_stage_picker(monkeypatch):
    from app.bot.handlers import deals
    from app.bot.handlers.deals import DealStageForm

    deal = SimpleNamespace(id=17, title="Поставка", pipeline_id=3, owner_user_id=7001)
    user = SimpleNamespace(id=7001)
    membership = SimpleNamespace(role="owner", permissions={})
    stages = [{"key": "proposal", "label": "Предложение"}]

    class SessionContext:
        async def __aenter__(self):
            return object()

        async def __aexit__(self, *_args):
            return False

    monkeypatch.setattr(deals, "SessionFactory", SessionContext)
    monkeypatch.setattr(deals, "get_deal", AsyncMock(return_value=deal))
    monkeypatch.setattr(
        deals, "get_active_membership",
        AsyncMock(return_value=(user, membership, SimpleNamespace(id=1))),
    )
    monkeypatch.setattr(deals, "has_permission", lambda *_args: True)
    monkeypatch.setattr(deals, "list_pipeline_stages", AsyncMock(return_value=stages))
    send = AsyncMock()
    monkeypatch.setattr(deals, "send_screen", send)
    state = SimpleNamespace(
        clear=AsyncMock(),
        update_data=AsyncMock(),
        set_state=AsyncMock(),
    )
    callback = SimpleNamespace(
        from_user=SimpleNamespace(id=7001),
        message=SimpleNamespace(),
        data="deal:stage:17",
        answer=AsyncMock(),
    )

    await deals.deal_card_actions(callback, state)

    state.clear.assert_awaited_once()
    state.update_data.assert_awaited_once_with(deal_id=17)
    state.set_state.assert_awaited_once_with(DealStageForm.stage)
    assert "Поставка" in send.await_args.args[1]
    callback.answer.assert_awaited_once()


@pytest.mark.asyncio
async def test_deal_card_edit_action_is_denied_without_deal_edit_permission(monkeypatch):
    from app.bot.handlers import deals

    deal = SimpleNamespace(id=17, title="Поставка", owner_user_id=7001)
    user = SimpleNamespace(id=7001)
    membership = SimpleNamespace(role="observer", permissions={})

    class SessionContext:
        async def __aenter__(self):
            return object()

        async def __aexit__(self, *_args):
            return False

    monkeypatch.setattr(deals, "SessionFactory", SessionContext)
    monkeypatch.setattr(deals, "get_deal", AsyncMock(return_value=deal))
    monkeypatch.setattr(
        deals, "get_active_membership",
        AsyncMock(return_value=(user, membership, SimpleNamespace(id=1))),
    )
    monkeypatch.setattr(deals, "has_permission", lambda *_args: False)
    state = SimpleNamespace(clear=AsyncMock(), update_data=AsyncMock(), set_state=AsyncMock())
    callback = SimpleNamespace(
        from_user=SimpleNamespace(id=7001),
        message=SimpleNamespace(),
        data="deal:edit:17",
        answer=AsyncMock(),
    )

    await deals.deal_card_actions(callback, state)

    callback.answer.assert_awaited_once_with(
        "Нет права изменять эту сделку.", show_alert=True
    )
    state.clear.assert_not_awaited()
    state.update_data.assert_not_awaited()
    state.set_state.assert_not_awaited()


@pytest.mark.asyncio
async def test_deal_card_task_shortcut_starts_client_linked_task_form(monkeypatch):
    from app.bot.handlers import deals
    from app.bot.handlers.deals import DealTaskForm

    deal = SimpleNamespace(id=17, title="Поставка", client_id=42)
    client = SimpleNamespace(id=42, name="ООО Вектор", owner_user_id=7001)
    user = SimpleNamespace(id=7001)
    membership = SimpleNamespace(role="manager", permissions={})

    class SessionContext:
        async def __aenter__(self):
            return object()

        async def __aexit__(self, *_args):
            return False

    monkeypatch.setattr(deals, "SessionFactory", SessionContext)
    monkeypatch.setattr(deals, "get_deal", AsyncMock(return_value=deal))
    monkeypatch.setattr(deals, "get_client", AsyncMock(return_value=client))
    monkeypatch.setattr(
        deals, "get_active_membership",
        AsyncMock(return_value=(user, membership, SimpleNamespace(id=1))),
    )
    monkeypatch.setattr(deals, "has_permission", lambda *_args: True)
    send = AsyncMock()
    monkeypatch.setattr(deals, "send_screen", send)
    state = SimpleNamespace(
        clear=AsyncMock(),
        update_data=AsyncMock(),
        set_state=AsyncMock(),
    )
    callback = SimpleNamespace(
        from_user=SimpleNamespace(id=7001),
        message=SimpleNamespace(),
        data="deal:task:17",
        answer=AsyncMock(),
    )

    await deals.deal_card_actions(callback, state)

    state.update_data.assert_awaited_once_with(client_id=42, deal_id=17)
    state.set_state.assert_awaited_once_with(DealTaskForm.title)
    assert "Поставка" in send.await_args.args[1]
    assert "ООО Вектор" in send.await_args.args[1]
    callback.answer.assert_awaited_once()


@pytest.mark.asyncio
async def test_deal_task_form_creates_task_linked_to_client(monkeypatch):
    from app.bot.handlers import deals

    task = SimpleNamespace(id=91, title="Согласовать поставку")

    class SessionContext:
        async def __aenter__(self):
            return object()

        async def __aexit__(self, *_args):
            return False

    monkeypatch.setattr(deals, "SessionFactory", SessionContext)
    create = AsyncMock(return_value=task)
    monkeypatch.setattr(deals, "create_task", create)
    render_card = AsyncMock(return_value=True)
    monkeypatch.setattr(deals, "_send_deal_card", render_card)
    state = SimpleNamespace(
        get_data=AsyncMock(return_value={
            "client_id": 42, "deal_id": 17, "task_title": "Согласовать поставку",
        }),
        clear=AsyncMock(),
    )
    message = SimpleNamespace(
        from_user=SimpleNamespace(id=7001),
        text="🚫 Без срока",
    )

    await deals.deal_task_due_handler(message, state)

    create.assert_awaited_once()
    assert create.await_args.args[1:] == (7001, "Согласовать поставку")
    assert create.await_args.kwargs == {"due_at": None, "client_id": 42}
    render_card.assert_awaited_once()
    assert render_card.await_args.args[1:3] == (7001, 17)
    assert "Задача #91 создана" in render_card.await_args.kwargs["notice"]
    state.clear.assert_awaited_once()


@pytest.mark.asyncio
async def test_deal_task_form_back_returns_to_the_same_deal_card(monkeypatch):
    from app.bot.handlers import deals

    render_card = AsyncMock(return_value=True)
    monkeypatch.setattr(deals, "_send_deal_card", render_card)
    state = SimpleNamespace(
        get_data=AsyncMock(return_value={"deal_id": 17, "client_id": 42}),
        clear=AsyncMock(),
    )
    message = SimpleNamespace(from_user=SimpleNamespace(id=7001))

    await deals.back_from_deal_task_form(message, state)

    state.clear.assert_awaited_once()
    render_card.assert_awaited_once_with(message, 7001, 17)


def test_deal_task_back_button_preserves_form_for_its_handler():
    from app.bot.ui import STATEFUL_NAVIGATION_BUTTONS

    label = "⬅️ К карточке сделки"
    assert label in NAVIGATION_BUTTONS
    assert label in STATEFUL_NAVIGATION_BUTTONS


def test_deal_details_menu_exposes_next_contact_and_clear_action():
    from app.bot.keyboards.main import deal_details_fields_keyboard, deal_next_contact_keyboard

    detail_labels = [
        button.text
        for row in deal_details_fields_keyboard().keyboard
        for button in row
    ]
    clear_labels = [
        button.text
        for row in deal_next_contact_keyboard().keyboard
        for button in row
    ]
    assert "📞 Следующий контакт" in detail_labels
    assert "🚫 Убрать дату" in clear_labels
    assert "⬅️ К сделкам" in clear_labels


@pytest.mark.asyncio
async def test_deal_next_contact_field_prompts_for_local_date_and_time(monkeypatch):
    from app.bot.handlers import deals
    from app.bot.handlers.deals import DealDetailsForm

    send = AsyncMock()
    monkeypatch.setattr(deals, "send_screen", send)
    state = SimpleNamespace(update_data=AsyncMock(), set_state=AsyncMock())
    message = SimpleNamespace(text="📞 Следующий контакт")

    await deals.choose_deal_detail_field(message, state)

    state.update_data.assert_awaited_once_with(details_field="next_contact_at")
    state.set_state.assert_awaited_once_with(DealDetailsForm.value)
    assert "ДД.ММ.ГГГГ ЧЧ:ММ" in send.await_args.args[1]
    markup = send.await_args.kwargs["reply_markup"]
    labels = [button.text for row in markup.keyboard for button in row]
    assert "🚫 Убрать дату" in labels


@pytest.mark.parametrize(
    "button",
    [
        "✏️ Данные сделки", "🔁 Повторяющаяся задача", "🏭 Отраслевые сценарии",
        "📊 По воронкам", "📈 Конверсия по месяцам", "👥 Отчёт по команде",
        "👤 Список сотрудников", "➕ Пригласить сотрудника", "➖ Удалить сотрудника",
        "🔐 Безопасность", "📋 Список шаблонов", "🗂 Мои воронки",
        "📋 Этапы воронки", "📌 Обязательные поля",
    ],
)
def test_section_navigation_buttons_clear_unfinished_forms(button):
    assert button in NAVIGATION_BUTTONS


@pytest.mark.asyncio
async def test_opening_deal_history_clears_unfinished_form(monkeypatch):
    from app.bot.handlers import deals

    class FakeSession:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

    monkeypatch.setattr(deals, "SessionFactory", lambda: FakeSession())
    monkeypatch.setattr(deals, "get_deal", AsyncMock(return_value=SimpleNamespace(id=17, title="Проверка")))
    monkeypatch.setattr(deals, "list_deal_history", AsyncMock(return_value=[]))
    send = AsyncMock()
    monkeypatch.setattr(deals, "send_screen", send)
    callback = SimpleNamespace(
        from_user=SimpleNamespace(id=12345),
        message=SimpleNamespace(),
        data="deal:history:17",
        answer=AsyncMock(),
    )
    state = SimpleNamespace(clear=AsyncMock())

    await deals.deal_card_actions(callback, state)

    state.clear.assert_awaited_once()
    send.assert_awaited_once()
    callback.answer.assert_awaited_once()
