from datetime import date, datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.bot.keyboards.main import main_menu_keyboard
from app.bot.ui import NAVIGATION_BUTTONS


class _SessionContext:
    async def __aenter__(self):
        return object()

    async def __aexit__(self, *_args):
        return False


@pytest.mark.asyncio
async def test_my_day_screen_shows_due_items_and_inline_quick_actions(monkeypatch):
    from app.bot.handlers import dashboard

    task = SimpleNamespace(
        id=71,
        title="Позвонить по предложению",
        client_id=44,
        due_at=datetime(2026, 12, 26, 20, 0),  # SQLite returns naive datetimes.
    )
    deal = SimpleNamespace(id=92, title="Сделка без следующего шага")
    due_deal = SimpleNamespace(
        id=93, title="Сделка с просроченным контактом",
        next_contact_at=datetime(2026, 12, 26, 17, 0),
    )
    client = SimpleNamespace(
        id=81,
        name="ООО Вектор",
        next_contact_at=datetime(2026, 12, 27, 18, 0),
    )
    monkeypatch.setattr(dashboard, "SessionFactory", lambda: _SessionContext())
    monkeypatch.setattr(
        dashboard,
        "get_my_day_items",
        AsyncMock(return_value={
            "timezone": "Europe/Moscow",
            "local_date": date(2026, 12, 27),
            "start_utc": datetime(2026, 12, 26, 21, 0, tzinfo=timezone.utc),
            "tasks": [task],
            "followups": [client],
            "deals_without_next_step": [deal],
            "deals_due_followup": [due_deal],
            "can_view_deals": True,
            "can_complete_tasks": True,
            "can_view_clients": False,
        }),
    )
    send = AsyncMock()
    monkeypatch.setattr(dashboard, "send_screen", send)
    message = SimpleNamespace()

    await dashboard._render_my_day(message, 12345)

    send.assert_awaited_once()
    assert "Просроченные задачи · 1" in send.await_args.args[1]
    assert "Позвонить по предложению" in send.await_args.args[1]
    assert "есть связанный клиент" in send.await_args.args[1]
    assert "клиент #44" not in send.await_args.args[1]
    assert "Контакты на сегодня · 1" in send.await_args.args[1]
    assert "ООО Вектор" in send.await_args.args[1]
    assert "Сделки без следующего шага · 1" in send.await_args.args[1]
    assert "Сделка без следующего шага" in send.await_args.args[1]
    assert "Просроченные контакты по сделкам · 1" in send.await_args.args[1]
    assert "Сделка с просроченным контактом" in send.await_args.args[1]
    markup = send.await_args.kwargs["reply_markup"]
    callbacks = [
        button.callback_data
        for row in markup.inline_keyboard
        for button in row
    ]
    assert "myday:task_done:71" in callbacks
    assert "myday:client:81" in callbacks
    assert "deal:open:92" in callbacks
    assert callbacks.count("deal:open:93") == 1
    assert "myday:refresh" in callbacks
    assert "myday:home" in callbacks


def test_main_menu_has_one_tap_my_day_navigation():
    labels = [button.text for row in main_menu_keyboard().keyboard for button in row]
    assert "☀️ Мой день" in labels
    assert "☀️ Мой день" in NAVIGATION_BUTTONS
