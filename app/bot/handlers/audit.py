from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message

from app.database.session import SessionFactory
from app.services.audit import list_audit_events

router = Router(name="audit")


@router.message(Command("audit"))
async def audit_handler(message: Message) -> None:
    if message.from_user is None:
        return
    parts = (message.text or "").split()
    client_id = None
    if len(parts) == 2:
        if not parts[1].isdigit():
            await message.answer("Формат: /audit или /audit CLIENT_ID")
            return
        client_id = int(parts[1])
    elif len(parts) > 2:
        await message.answer("Формат: /audit или /audit CLIENT_ID")
        return
    try:
        async with SessionFactory() as session:
            events = await list_audit_events(session, message.from_user.id, client_id)
    except PermissionError as exc:
        await message.answer(str(exc))
        return
    if not events:
        await message.answer("Записей нет.")
        return
    lines = ["🧾 Журнал действий:"]
    for event, actor in events:
        stamp = event.created_at.strftime("%d.%m %H:%M") if event.created_at else "без даты"
        actor_name = actor.first_name or actor.username or str(actor.telegram_id)
        details = f" — {event.details}" if event.details else ""
        lines.append(f"{stamp} · {actor_name} · {event.action}{details}")
    await message.answer("\n".join(lines))
