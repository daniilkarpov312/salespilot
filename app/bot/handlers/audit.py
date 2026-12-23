from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import Message

from app.database.session import SessionFactory
from app.services.audit import list_audit_events

from app.bot.ui import send_screen

router = Router(name="audit")


@router.message(Command("audit"))
async def audit_handler(message: Message) -> None:
    if message.from_user is None:
        return
    parts = (message.text or "").split()
    client_id = None
    if len(parts) == 2:
        if not parts[1].isdigit():
            await send_screen(message, "Открой журнал действий через раздел аналитики или укажи корректный номер клиента.")
            return
        client_id = int(parts[1])
    elif len(parts) > 2:
        await send_screen(message, "Открой журнал действий через раздел аналитики или укажи корректный номер клиента.")
        return
    try:
        async with SessionFactory() as session:
            events = await list_audit_events(session, message.from_user.id, client_id)
    except PermissionError as exc:
        await send_screen(message, str(exc))
        return
    if not events:
        await send_screen(message, "Записей нет.")
        return
    lines = ["🧾 Журнал действий:"]
    for event, actor in events:
        stamp = event.created_at.strftime("%d.%m %H:%M") if event.created_at else "без даты"
        actor_name = actor.first_name or actor.username or str(actor.telegram_id)
        details = f" — {event.details}" if event.details else ""
        lines.append(f"{stamp} · {actor_name} · {event.action}{details}")
    await send_screen(message, "\n".join(lines))


@router.message(F.text == "🧾 Журнал действий")
async def audit_button_handler(message: Message) -> None:
    if message.from_user is None:
        return
    try:
        async with SessionFactory() as session:
            events = await list_audit_events(session, message.from_user.id)
    except PermissionError as exc:
        await send_screen(message, str(exc))
        return
    if not events:
        await send_screen(message, "Записей пока нет.")
        return
    lines = ["🧾 Журнал действий:"]
    for event, actor in events:
        stamp = event.created_at.strftime("%d.%m %H:%M") if event.created_at else "без даты"
        actor_name = actor.first_name or actor.username or str(actor.telegram_id)
        details = f" — {event.details}" if event.details else ""
        lines.append(f"{stamp} · {actor_name} · {event.action}{details}")
    await send_screen(message, "\n".join(lines))
