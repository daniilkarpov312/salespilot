from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message

from app.database.session import SessionFactory
from app.services.deals import create_deal, list_deals

router = Router(name="deals")


@router.message(Command("adddeal"))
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
    except ValueError as exc:
        await message.answer(str(exc))
        return
    await message.answer(f"💼 Сделка #{deal.id} создана: {deal.title} · {amount:,} ₽".replace(",", " "))


@router.message(Command("deals"))
async def deals_handler(message: Message) -> None:
    if message.from_user is None:
        return
    async with SessionFactory() as session:
        deals = await list_deals(session, message.from_user.id)
    if not deals:
        await message.answer("Сделок пока нет. Создать: /adddeal ID | Название | Сумма")
        return
    lines = ["💼 Последние сделки:"]
    lines.extend(
        f"#{deal.id} · {deal.title} · {deal.amount_minor / 100:,.2f} {deal.currency} · {deal.stage}"
        for deal in deals
    )
    await message.answer("\n".join(lines))
