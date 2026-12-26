from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.bot.handlers.help import help_handler
from app.bot.handlers.playbook import objection_handler, objection_text_handler, playbook_handler


@pytest.mark.asyncio
async def test_help_handler_uses_button_navigation_without_slash_commands():
    message = SimpleNamespace(answer=AsyncMock())
    await help_handler(message)
    message.answer.assert_awaited_once()
    help_text = message.answer.await_args.args[0]
    assert "Клиенты" in help_text and "Сделки" in help_text
    assert "/clients" not in help_text and "/addclient" not in help_text


@pytest.mark.asyncio
async def test_playbook_handler_shows_topics_without_command_instructions():
    menu_message = SimpleNamespace(answer=AsyncMock())
    state = SimpleNamespace(set_state=AsyncMock())
    await playbook_handler(menu_message, state)
    menu_message.answer.assert_awaited_once()
    assert "дорого" not in menu_message.answer.await_args.args[0].lower() or "опиши возражение" in menu_message.answer.await_args.args[0].lower()
    assert "/objection" not in menu_message.answer.await_args.args[0]
    state.set_state.assert_awaited_once()


@pytest.mark.asyncio
async def test_objection_text_handler_returns_practical_guidance():
    message = SimpleNamespace(text="дорого", answer=AsyncMock())
    state = SimpleNamespace(clear=AsyncMock())
    await objection_text_handler(message, state)
    message.answer.assert_awaited_once()
    answer = message.answer.await_args.args[0]
    assert "Уточняющий вопрос" in answer
    assert "Следующий шаг" in answer
    assert "Как понять причину" in answer
    assert "Пример фразы" in answer
    assert "Что зафиксировать в CRM" in answer
    state.clear.assert_awaited_once()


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


@pytest.mark.asyncio
async def test_client_search_menu_button_prompts_for_a_query():
    from app.bot.handlers.crm import search_clients_handler

    message = SimpleNamespace(
        text="🔎 Поиск клиента",
        from_user=SimpleNamespace(id=123),
        answer=AsyncMock(),
    )
    state = SimpleNamespace(set_state=AsyncMock())
    await search_clients_handler(message, state)
    state.set_state.assert_awaited_once()
    message.answer.assert_awaited_once()
    assert "Введи имя" in message.answer.await_args.args[0]


def test_client_card_keyboard_exposes_compact_actions():
    from app.bot.handlers.crm import _client_card_keyboard

    keyboard = _client_card_keyboard(42)
    labels = [button.text for row in keyboard.inline_keyboard for button in row]
    callbacks = [button.callback_data for row in keyboard.inline_keyboard for button in row]
    assert labels == ["✏️ Редактировать", "📝 Добавить заметку", "📚 История", "📒 Заметки", "🗂 В архив", "📅 Запланировать контакт", "⬅️ К списку клиентов"]
    assert callbacks == [
        "client:edit:42", "client:note:42", "client:history:42",
        "client:notes:42", "client:archive:42", "client:followup:42", "client:back:0",
    ]

    archived = _client_card_keyboard(42, archived=True)
    archived_buttons = [button for row in archived.inline_keyboard for button in row]
    assert archived_buttons[-2].text == "↩️ Восстановить из архива"
    assert archived_buttons[-2].callback_data == "client:restore:42"
    assert archived_buttons[-1].text == "⬅️ К списку клиентов"
    assert archived_buttons[-1].callback_data == "client:back:0"
    assert all(button.callback_data != "client:followup:42" for button in archived_buttons)


def test_client_card_keyboard_hides_actions_without_permissions():
    from app.bot.handlers.crm import _client_card_keyboard

    keyboard = _client_card_keyboard(
        42, can_edit=False, can_note=False, can_archive=False, can_followup=False
    )
    callbacks = [button.callback_data for row in keyboard.inline_keyboard for button in row]
    assert callbacks == ["client:history:42", "client:notes:42", "client:back:0"]


def test_client_edit_value_allows_clearing_optional_fields_only():
    from app.bot.handlers.crm import _normalize_client_edit_value

    assert _normalize_client_edit_value("phone", "—") == ""
    assert _normalize_client_edit_value("comment", "  —  ") == ""
    assert _normalize_client_edit_value("name", " Иван ") == "Иван"
    with pytest.raises(ValueError, match="нельзя очистить"):
        _normalize_client_edit_value("name", "—")
    with pytest.raises(ValueError, match="нельзя очистить"):
        _normalize_client_edit_value("status", " ")


def test_client_card_callback_parser_accepts_field_callbacks_and_rejects_bad_data():
    from app.bot.handlers.crm import _parse_client_callback

    assert _parse_client_callback("client:edit:42") == ("edit", 42, None)
    assert _parse_client_callback("client:field:42:email") == ("field", 42, "email")
    assert _parse_client_callback("client:archive:42") == ("archive", 42, None)
    assert _parse_client_callback("client:restore:42") == ("restore", 42, None)
    assert _parse_client_callback("client:back:0") == ("back", 0, None)
    assert _parse_client_callback("client:home:0") == ("home", 0, None)
    assert _parse_client_callback("client:field:42:unknown") is None
    assert _parse_client_callback("client:field:not-a-number:email") is None
    assert _parse_client_callback("client:archive:42:1") is None
    assert _parse_client_callback("other:edit:42") is None


def test_client_list_keyboard_opens_individual_cards():
    from app.bot.handlers.crm import _client_list_keyboard

    keyboard = _client_list_keyboard([
        SimpleNamespace(id=7, name="Иван Петров"),
        SimpleNamespace(id=8, name="ООО Ромашка"),
    ])
    buttons = [button for row in keyboard.inline_keyboard for button in row]
    assert [button.callback_data for button in buttons] == [
        "client:open:7", "client:open:8", "client:add:0", "client:home:0",
    ]
    assert buttons[-2].text == "➕ Добавить клиента"
    assert buttons[-1].text == "⬅️ Главное меню"


def test_all_reply_keyboard_labels_are_defined_in_section_menus():
    from app.bot.keyboards.main import (
        clients_menu_keyboard, deals_menu_keyboard, dentistry_menu_keyboard, main_menu_keyboard,
        more_menu_keyboard, sales_menu_keyboard, sales_techniques_keyboard,
        tasks_menu_keyboard,
    )

    keyboards = [
        main_menu_keyboard(), clients_menu_keyboard(), deals_menu_keyboard(),
        tasks_menu_keyboard(), sales_menu_keyboard(), sales_techniques_keyboard(),
        more_menu_keyboard(), dentistry_menu_keyboard(),
    ]
    labels = {
        button.text
        for keyboard in keyboards
        for row in keyboard.keyboard
        for button in row
    }
    assert {
        "👥 Клиенты", "💼 Сделки", "📅 Задачи",
        "🎯 Продажи", "🦷 Стоматология", "📊 Аналитика", "👥 Команда", "⚙️ Ещё",
        "📋 Список клиентов", "➕ Добавить клиента", "🔎 Поиск клиента",
        "🏢 Добавить компанию", "🗂 Архив клиентов", "📝 Заметки",
        "📋 Список сделок", "➕ Новая сделка", "🧭 Воронка продаж",
        "📋 Мои задачи", "➕ Новая задача", "⏰ Напоминания",
        "🧠 Техники продаж", "🛡 Возражения", "💬 Шаблоны сообщений",
        "🔎 Поиск по стоматологии", "🦷 Виды лечения", "🔍 Симптомы и жалобы",
        "📖 Термины", "💬 Объяснить пациенту", "⚖️ Сравнение методов",
        "🛡 Возражения пациентов", "🧭 Этапы общения", "🎓 Обучение менеджера",
        "✉️ Шаблоны сообщений", "❓ Вопросы пациенту",
        "👤 Профиль", "🏢 Организация", "📥 Импорт", "📤 Экспорт",
        "❓ Помощь", "⬅️ Главное меню", "⬅️ К продажам",
    } <= labels


def test_section_menus_have_back_buttons_to_their_parent():
    from app.bot.keyboards.main import (
        clients_menu_keyboard, deals_menu_keyboard, dentistry_menu_keyboard, main_menu_keyboard,
        more_menu_keyboard, sales_menu_keyboard, sales_techniques_keyboard,
        tasks_menu_keyboard,
    )

    def rows(keyboard):
        return [[button.text for button in row] for row in keyboard.keyboard]

    assert rows(clients_menu_keyboard())[-1] == ["⬅️ Главное меню"]
    assert rows(dentistry_menu_keyboard())[-1] == ["⬅️ Главное меню"]
    assert rows(deals_menu_keyboard())[-1] == ["🧭 Воронка продаж", "⬅️ Главное меню"]
    assert rows(tasks_menu_keyboard())[-1] == ["⏰ Напоминания", "⬅️ Главное меню"]
    assert rows(sales_menu_keyboard())[-1] == ["💬 Шаблоны сообщений", "⬅️ Главное меню"]
    assert rows(more_menu_keyboard())[-1] == ["❓ Помощь", "⬅️ Главное меню"]
    assert rows(sales_techniques_keyboard())[-1] == ["⬅️ К продажам"]
    assert all("⬅️" not in label for row in rows(main_menu_keyboard()) for label in row)



@pytest.mark.asyncio
async def test_playbook_menu_has_clickable_objection_entries():
    menu_message = SimpleNamespace(answer=AsyncMock())
    state = SimpleNamespace(set_state=AsyncMock())
    await playbook_handler(menu_message, state)

    markup = menu_message.answer.await_args.kwargs["reply_markup"]
    callbacks = [
        button.callback_data
        for row in markup.inline_keyboard
        for button in row
    ]
    assert "objection:item:дорого" in callbacks
    assert "objection:item:подумаю" in callbacks
    assert len(callbacks) >= 10
    assert callbacks[-1] == "objection:sales"


@pytest.mark.asyncio
async def test_clicking_objection_opens_full_detail_and_back_button():
    from app.bot.handlers.playbook import objection_detail_callback

    message = SimpleNamespace(answer=AsyncMock())
    callback = SimpleNamespace(
        data="objection:item:дорого",
        message=message,
        answer=AsyncMock(),
    )
    state = SimpleNamespace(clear=AsyncMock())

    await objection_detail_callback(callback, state)

    body = message.answer.await_args.args[0]
    assert "Как понять причину" in body
    assert "Базовый ответ" in body
    assert "Пример фразы" in body
    assert "Уточняющий вопрос" in body
    assert "Следующий шаг" in body
    assert "Что зафиксировать в CRM" in body
    markup = message.answer.await_args.kwargs["reply_markup"]
    assert markup.inline_keyboard[0][0].callback_data == "objection:list"
    state.clear.assert_awaited_once()
    callback.answer.assert_awaited_once()


@pytest.mark.asyncio
async def test_objection_back_button_returns_to_clickable_library():
    from app.bot.handlers.playbook import objection_list_callback

    message = SimpleNamespace(answer=AsyncMock())
    callback = SimpleNamespace(message=message, answer=AsyncMock())
    state = SimpleNamespace(set_state=AsyncMock())

    await objection_list_callback(callback, state)

    markup = message.answer.await_args.kwargs["reply_markup"]
    assert any(
        button.callback_data == "objection:item:дорого"
        for row in markup.inline_keyboard
        for button in row
    )
    state.set_state.assert_awaited_once()
    callback.answer.assert_awaited_once()


@pytest.mark.asyncio
async def test_objection_library_back_button_returns_to_sales_menu():
    from app.bot.handlers.playbook import objection_sales_callback

    message = SimpleNamespace(answer=AsyncMock())
    callback = SimpleNamespace(message=message, answer=AsyncMock())
    state = SimpleNamespace(clear=AsyncMock())

    await objection_sales_callback(callback, state)

    assert "Инструменты продаж" in message.answer.await_args.args[0]
    markup = message.answer.await_args.kwargs["reply_markup"]
    labels = [button.text for row in markup.keyboard for button in row]
    assert "🛡 Возражения" in labels
    state.clear.assert_awaited_once()
    callback.answer.assert_awaited_once()
