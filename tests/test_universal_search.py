from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.services.universal_search import search_knowledge


@pytest.mark.parametrize(
    ("query", "expected_title"),
    [
        ("имплантацыя", "Имплантация"),
        ("болит зуб", "Болит зуб"),
        ("пульпит", "Пульпит"),
        ("дорого", "«Дорого»"),
        ("я подумаю", "«Я подумаю»"),
        ("клиент думает", "«Я подумаю»"),
        ("как объяснить коронку", "Коронка"),
        ("клиент не отвечает", "Клиент не отвечает"),
    ],
)
def test_universal_search_finds_reference_material_and_common_typos(query, expected_title):
    results = search_knowledge(query, limit=8)
    titles = [item["title"] for item in results]
    assert expected_title in titles


def test_universal_search_returns_useful_detail_not_only_topic_names():
    results = search_knowledge("имплантация", limit=8)
    item = next(result for result in results if result["title"] == "Имплантация")
    assert "Что это" in item["body"] or "Имплант" in item["body"]
    assert len(item["body"]) > 100


def test_universal_search_handles_empty_and_too_short_queries():
    assert search_knowledge("", limit=8) == []
    assert search_knowledge("я", limit=8) == []


@pytest.mark.asyncio
async def test_universal_search_handler_stores_results_and_shows_inline_buttons(monkeypatch):
    from app.bot.handlers import universal_search

    message = SimpleNamespace(
        text="имплантацыя",
        from_user=SimpleNamespace(id=123),
    )
    state = SimpleNamespace(
        update_data=AsyncMock(),
        set_state=AsyncMock(),
    )
    session = SimpleNamespace()
    class FakeSession:
        async def __aenter__(self):
            return session
        async def __aexit__(self, *_args):
            return None

    monkeypatch.setattr(universal_search, "SessionFactory", lambda: FakeSession())
    monkeypatch.setattr(universal_search, "list_templates", AsyncMock(return_value=[]))
    monkeypatch.setattr(universal_search, "list_clients", AsyncMock(return_value=[]))
    monkeypatch.setattr(universal_search, "list_deals", AsyncMock(return_value=[]))
    monkeypatch.setattr(universal_search, "list_tasks", AsyncMock(return_value=[]))
    send = AsyncMock()
    monkeypatch.setattr(universal_search, "send_screen", send)

    await universal_search.universal_search_query(message, state)

    state.update_data.assert_awaited_once()
    state.set_state.assert_awaited_once_with(universal_search.UniversalSearchForm.results)
    send.assert_awaited_once()
    markup = send.await_args.kwargs["reply_markup"]
    labels = [button.text for row in markup.inline_keyboard for button in row]
    assert any("Имплантация" in label for label in labels)


@pytest.mark.asyncio
async def test_universal_search_detail_callback_opens_selected_result(monkeypatch):
    from app.bot.handlers import universal_search

    body = "🦷 Имплантация\\n\\nПодробное объяснение для менеджера."
    state = SimpleNamespace(get_data=AsyncMock(return_value={
        "search_results": [{"title": "Имплантация", "body": body, "kind": "dental"}],
    }))
    callback = SimpleNamespace(
        data="universal_search:item:0",
        message=SimpleNamespace(),
        answer=AsyncMock(),
    )
    send = AsyncMock()
    monkeypatch.setattr(universal_search, "send_screen", send)

    await universal_search.universal_search_item(callback, state)

    send.assert_awaited_once()
    assert send.await_args.args[1] == body
    callback.answer.assert_awaited_once()


@pytest.mark.asyncio
async def test_universal_search_includes_only_records_returned_by_scoped_crm_services(monkeypatch):
    from app.bot.handlers import universal_search

    client = SimpleNamespace(
        id=42, name="Алексей Петров", client_type="person", status="active",
        company_name=None, contact_name=None, phone="+70000000000",
        email=None, tax_id=None, industry=None, source=None,
        city="Екатеринбург", comment="Нужна консультация",
    )
    message = SimpleNamespace(text="Алексей", from_user=SimpleNamespace(id=777))
    state = SimpleNamespace(update_data=AsyncMock(), set_state=AsyncMock())
    class FakeSession:
        async def __aenter__(self):
            return SimpleNamespace()
        async def __aexit__(self, *_args):
            return None

    monkeypatch.setattr(universal_search, "SessionFactory", lambda: FakeSession())
    monkeypatch.setattr(universal_search, "search_knowledge", lambda *_args, **_kwargs: [])
    monkeypatch.setattr(universal_search, "list_templates", AsyncMock(return_value=[]))
    monkeypatch.setattr(universal_search, "list_clients", AsyncMock(return_value=[client]))
    monkeypatch.setattr(universal_search, "list_deals", AsyncMock(return_value=[]))
    monkeypatch.setattr(universal_search, "list_tasks", AsyncMock(return_value=[]))
    send = AsyncMock()
    monkeypatch.setattr(universal_search, "send_screen", send)

    await universal_search.universal_search_query(message, state)

    markup = send.await_args.kwargs["reply_markup"]
    labels = [button.text for row in markup.inline_keyboard for button in row]
    assert any("Алексей Петров" in label for label in labels)
    stored = state.update_data.await_args.kwargs["search_results"]
    assert stored[0]["kind"] == "client"
    assert "Телефон: +70000000000" in stored[0]["body"]


def test_additional_dental_treatments_are_in_the_shared_catalog_and_search():
    from app.services.dental_knowledge import ALL_SERVICES

    assert "Мостовидный протез" in ALL_SERVICES
    results = search_knowledge("мостовидный протез", limit=8)
    assert any(item["title"] == "Мостовидный протез" for item in results)


def test_universal_search_results_are_grouped_into_clear_sections():
    from app.bot.handlers.universal_search import _results_text

    text = _results_text("поставить зуб", [
        {"kind": "dental", "category": "problem", "title": "Нет одного или нескольких зубов"},
        {"kind": "dental", "category": "service", "title": "Имплантация"},
        {"kind": "dental", "category": "glossary", "title": "Имплант"},
    ])
    assert "ОПИСАНИЯ И ЖАЛОБЫ" in text
    assert "УСЛУГИ И ЛЕЧЕНИЕ" in text
    assert "ТЕРМИНЫ" in text
    assert "Имплантация" in text


@pytest.mark.asyncio
async def test_universal_search_accepts_plain_text_without_opening_search_button(monkeypatch):
    from app.bot.handlers import universal_search

    message = SimpleNamespace(text="имплантация", from_user=SimpleNamespace(id=123))
    state = SimpleNamespace(
        update_data=AsyncMock(),
        set_state=AsyncMock(),
    )
    monkeypatch.setattr(universal_search, "universal_search_query", AsyncMock())
    await universal_search.universal_search_any_text(message, state)
    universal_search.universal_search_query.assert_awaited_once_with(message, state)


@pytest.mark.parametrize(
    ("query", "expected_title"),
    [
        ("комиссия агента", "Недвижимость: «Зачем платить комиссию?»"),
        ("отсрочка платежа", "B2B и поставки: «Нужна отсрочка платежа»"),
        ("внедрение услуги", "Услуги: «У нас нет времени на внедрение»"),
        ("срок доставки", "Розница и e-commerce: «Доставка слишком долгая»"),
    ],
)
def test_universal_search_includes_industry_specific_scenarios(query, expected_title):
    results = search_knowledge(query, limit=8)
    item = next((result for result in results if result["title"] == expected_title), None)
    assert item is not None
    assert "Следующий шаг" in item["body"]
    assert len(item["body"]) > 150
