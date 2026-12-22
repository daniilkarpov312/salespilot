from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import Message

from app.database.session import SessionFactory
from app.services.accounts import get_active_membership
from app.services.deals import create_deal, list_deals, update_deal_stage

router = Router(name="deals")


@router.message(Command("adddeal"))
@router.message(F.text == "➕ Новая сделка")
async def add_deal_handler(message: Message) -> None:
    if message.from_user is None:
        return
    raw = (message.text or "").partition(" ")[2]
    parts = [part.strip() for part in raw.split("|")]
    if len(parts) != 3 or not parts[0].isdigit() or not parts[2].isdigit():
        await message.answer(
            "Формат: /adddeal ID_клиента | Название сделки | Сумма_в_рублях\n"
            "Пример: /adddeal 1 | Поставка оборудования | 150000"
        )
        return
    client_id, title, amount = int(parts[0]), parts[1], int(parts[2])
    if not title or amount < 0 or amount > 2_000_000_000:
        await message.answer("Проверь название и сумму сделки.")
        return
    try:
        async with SessionFactory() as session:
            deal = await create_deal(session, message.from_user.id, client_id, title, amount * 100)
    except (ValueError, PermissionError) as exc:
        await message.answer(str(exc))
        return
    await message.answer(f"💼 Сделка #{deal.id} создана: {deal.title} · {amount:,} ₽".replace(",", " "))


@router.message(Command("deals"))
@router.message(F.text == "📋 Список сделок")
async def deals_handler(message: Message) -> None:
    if message.from_user is None:
        return
    async with SessionFactory() as session:
        deals = await list_deals(session, message.from_user.id)
        context = await get_active_membership(session, message.from_user.id)
    if not deals:
        await message.answer("Сделок пока нет. Создать: /adddeal ID | Название | Сумма")
        return
    stage_labels = {item["key"]: item["label"] for item in (context[2].pipeline_stages or [])} if context else {}
    lines = ["💼 Последние сделки:"]
    lines.extend(
        f"#{deal.id} · {deal.title} · {deal.amount_minor / 100:,.2f} {deal.currency} · {stage_labels.get(deal.stage, deal.stage)}"
        for deal in deals
    )
    lines.append("\nЭтап: /stage ID | ключ этапа | причина (для lost). Список: /stages")
    await message.answer("\n".join(lines))


@router.message(Command("stage"))
async def update_stage_handler(message: Message) -> None:
    if message.from_user is None:
        return
    parts = [part.strip() for part in (message.text or "").partition(" ")[2].split("|")]
    if len(parts) < 2 or not parts[0].isdigit():
        await message.answer("Формат: /stage ID | этап | причина отказа (если lost)")
        return
    reason = parts[2] if len(parts) > 2 else None
    try:
        async with SessionFactory() as session:
            changed = await update_deal_stage(
                session, message.from_user.id, int(parts[0]), parts[1], reason
            )
    except (ValueError, PermissionError) as exc:
        await message.answer(str(exc))
        return
    await message.answer("Этап сделки обновлён." if changed else "Сделка не найдена или нет доступа.")
