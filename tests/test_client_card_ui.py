import importlib
import os
from types import SimpleNamespace

import pytest

from app.config import get_settings


@pytest.fixture(scope="module")
def client_ui():
    # Handler imports initialize database settings, so provide a harmless test token first.
    os.environ["BOT_TOKEN"] = "123456:TEST_TOKEN"
    get_settings.cache_clear()
    module = importlib.import_module("app.bot.handlers.crm")
    return module._client_card_keyboard, module._parse_client_callback, module._client_card_text


CLIENT_FIELDS = (
    "name",
    "phone",
    "email",
    "company_name",
    "contact_name",
    "tax_id",
    "address",
    "industry",
    "source",
    "city",
    "comment",
    "status",
)


def test_every_client_field_callback_fits_telegram_limit_and_parses(client_ui):
    _, parse_client_callback, _ = client_ui
    client_id = 9_223_372_036_854_775_807

    for field in CLIENT_FIELDS:
        callback_data = f"client:field:{client_id}:{field}"

        assert len(callback_data.encode("utf-8")) <= 64
        assert parse_client_callback(callback_data) == ("field", client_id, field)


def test_client_callback_parser_rejects_unknown_fields_and_malformed_ids(client_ui):
    _, parse_client_callback, _ = client_ui
    assert parse_client_callback("client:field:12:unknown") is None
    assert parse_client_callback("client:field:not-a-number:name") is None
    assert parse_client_callback("client:archive:12:extra") is None
    assert parse_client_callback("other:open:12") is None
    assert parse_client_callback("client:task:12") == ("task", 12, None)


def test_client_card_keyboard_hides_actions_without_permissions(client_ui):
    client_card_keyboard, _, _ = client_ui
    markup = client_card_keyboard(
        12,
        can_edit=False,
        can_note=False,
        can_archive=False,
        can_followup=False,
        can_create_task=False,
    )
    labels = [button.text for row in markup.inline_keyboard for button in row]

    assert "✏️ Редактировать" not in labels
    assert "📝 Добавить заметку" not in labels
    assert "🗂 В архив" not in labels
    assert "📅 Запланировать контакт" not in labels
    assert "📌 Создать задачу" not in labels
    assert "📚 История" in labels
    assert "📒 Заметки" in labels
    assert "⬅️ К списку клиентов" in labels


def test_archived_client_card_offers_restore_not_archive_or_edit(client_ui):
    client_card_keyboard, _, _ = client_ui
    markup = client_card_keyboard(12, archived=True)
    labels = [button.text for row in markup.inline_keyboard for button in row]

    assert "↩️ Восстановить из архива" in labels
    assert "🗂 В архив" not in labels
    assert "✏️ Редактировать" not in labels
    assert "📝 Добавить заметку" not in labels
    assert "📅 Запланировать контакт" not in labels



@pytest.mark.parametrize(
    ("client_type", "heading", "type_label", "name_label"),
    [
        ("person", "👤 Карточка клиента", "Физическое лицо (B2C)", "Имя: Иван Петров"),
        ("company", "🏢 Карточка компании", "Компания (B2B)", "Название: ООО Ромашка"),
    ],
)
def test_client_card_distinguishes_person_and_company(client_ui, client_type, heading, type_label, name_label):
    from types import SimpleNamespace

    _, _, client_card_text = client_ui
    client = SimpleNamespace(
        id=42,
        client_type=client_type,
        name="Иван Петров" if client_type == "person" else "ООО Ромашка",
        phone=None,
        email=None,
        company_name=None,
        contact_name=None,
        tax_id=None,
        address=None,
        industry=None,
        source=None,
        city=None,
        comment=None,
        status="new",
        next_contact_at=None,
    )

    text = client_card_text(client)

    assert heading in text
    assert f"Тип: {type_label}" in text
    assert name_label in text


def test_client_card_shows_quick_task_action_when_allowed(client_ui):
    client_card_keyboard, _, _ = client_ui
    markup = client_card_keyboard(12, can_create_task=True)
    labels = [button.text for row in markup.inline_keyboard for button in row]
    assert "📌 Создать задачу" in labels


def test_client_card_shows_linked_open_tasks(client_ui):
    from datetime import datetime

    _, _, client_card_text = client_ui
    client = SimpleNamespace(
        id=42,
        client_type="person",
        name="Иван Петров",
        phone=None,
        email=None,
        company_name=None,
        contact_name=None,
        tax_id=None,
        address=None,
        industry=None,
        source=None,
        city=None,
        comment=None,
        status="new",
        next_contact_at=None,
    )
    task = SimpleNamespace(
        id=71,
        title="Подготовить предложение",
        due_at=datetime(2026, 12, 28, 12, 0),
    )

    text = client_card_text(client, "Europe/Moscow", [task])

    assert "📌 Активные задачи:" in text
    assert "#71 · Подготовить предложение" in text
    assert "28.12 15:00" in text


@pytest.mark.asyncio
async def test_client_card_task_button_matches_client_visibility_permissions(monkeypatch, client_ui):
    from unittest.mock import AsyncMock
    from app.bot.handlers import crm

    class FakeSession:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

    user = SimpleNamespace(id=501)
    membership = SimpleNamespace()
    allowed = {"clients.edit_own", "clients.note", "clients.archive", "tasks.create"}
    monkeypatch.setattr(crm, "SessionFactory", lambda: FakeSession())
    monkeypatch.setattr(
        crm, "get_active_membership",
        AsyncMock(return_value=(user, membership, SimpleNamespace(id=1))),
    )
    monkeypatch.setattr(crm, "has_permission", lambda _membership, permission: permission in allowed)
    client = SimpleNamespace(id=12, owner_user_id=user.id)

    markup = await crm._client_card_keyboard_for_user(12345, client)
    labels = [button.text for row in markup.inline_keyboard for button in row]
    assert "📌 Создать задачу" not in labels

    allowed.add("clients.view_own")
    markup = await crm._client_card_keyboard_for_user(12345, client)
    labels = [button.text for row in markup.inline_keyboard for button in row]
    assert "📌 Создать задачу" in labels
