from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.filters import Command
from aiogram.types import Message

from app.bot.keyboards.main import deals_menu_keyboard
from app.database.session import SessionFactory
from app.services.accounts import get_active_membership
from app.services.deals import create_deal, list_deals, update_deal_stage

from app.bot.keyboards.main import deals_menu_keyboard
from app.bot.ui import send_screen

router = Router(name="deals")


class NewDealForm(StatesGroup):
    client_id = State()
    title = State()
    amount = State()


@router.message(Command("adddeal"))
@router.message(F.text == "➕ Новая сделка")
async def add_deal_handler(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    if (message.text or "").strip() == "➕ Новая сделка":
        await state.set_state(NewDealForm.client_id)
        await send_screen(message, "Укажи номер клиента, для которого создаём сделку.")
        return
    raw = (message.text or "").partition(" ")[2]
    parts = [part.strip() for part in raw.split("|")]
    if len(parts) != 3 or not parts[0].isdigit() or not parts[2].isdigit():
        await send_screen(message, 
            "Укажи номер клиента, название сделки и сумму через |.\n"
            "Например: 1 | Поставка оборудования | 150000"
        )
        return
    client_id, title, amount = int(parts[0]), parts[1], int(parts[2])
    if not title or amount < 0 or amount > 2_000_000_000:
        await send_screen(message, "Проверь название и сумму сделки.")
        return
    try:
        async with SessionFactory() as session:
            deal = await create_deal(session, message.from_user.id, client_id, title, amount * 100)
    except (ValueError, PermissionError) as exc:
        await send_screen(message, str(exc))
        return
    await send_screen(message, f"💼 Сделка #{deal.id} создана: {deal.title} · {amount:,} ₽".replace(",", " "))


@router.message(NewDealForm.client_id, F.text != "/cancel")
async def new_deal_client_handler(message: Message, state: FSMContext) -> None:
    raw = (message.text or "").strip()
    if not raw.isdigit():
        await send_screen(message, "Нужен числовой номер клиента. Попробуй ещё раз.")
        return
    await state.update_data(client_id=int(raw))
    await state.set_state(NewDealForm.title)
    await send_screen(message, "Введи название сделки.")


@router.message(NewDealForm.title, F.text != "/cancel")
async def new_deal_title_handler(message: Message, state: FSMContext) -> None:
    title = (message.text or "").strip()
    if not 2 <= len(title) <= 200:
        await send_screen(message, "Название должно содержать от 2 до 200 символов.")
        return
    await state.update_data(title=title)
    await state.set_state(NewDealForm.amount)
    await send_screen(message, "Укажи сумму сделки в рублях целым числом.")


@router.message(NewDealForm.amount, F.text != "/cancel")
async def new_deal_amount_handler(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    raw = (message.text or "").strip().replace(" ", "")
    if not raw.isdigit() or int(raw) > 2_000_000_000:
        await send_screen(message, "Укажи сумму целым числом от 0 до 2 000 000 000 рублей.")
        return
    data = await state.get_data()
    try:
        async with SessionFactory() as session:
            deal = await create_deal(
                session, message.from_user.id, int(data["client_id"]),
                data["title"], int(raw) * 100,
            )
    except (ValueError, PermissionError) as exc:
        await state.clear()
        await send_screen(message, str(exc))
        return
    await state.clear()
    await send_screen(message, f"✅ Сделка #{deal.id} создана: {deal.title} · {int(raw):,} ₽".replace(",", " "))


@router.message(Command("deals"))
@router.message(F.text == "📋 Список сделок")
async def deals_handler(message: Message) -> None:
    if message.from_user is None:
        return
    async with SessionFactory() as session:
        deals = await list_deals(session, message.from_user.id)
        context = await get_active_membership(session, message.from_user.id)
    if not deals:
        await send_screen(message, "Сделок пока нет. Нажми «Новая сделка», чтобы создать первую.", reply_markup=deals_menu_keyboard())
        return
    stage_labels = {item["key"]: item["label"] for item in (context[2].pipeline_stages or [])} if context else {}
    lines = ["💼 Последние сделки:"]
    lines.extend(
        f"#{deal.id} · {deal.title} · {deal.amount_minor / 100:,.2f} {deal.currency} · {stage_labels.get(deal.stage, deal.stage)}"
        for deal in deals
    )
    lines.append("")
    await send_screen(message, "\n".join(lines), reply_markup=deals_menu_keyboard())


@router.message(Command("stage"))
async def update_stage_handler(message: Message) -> None:
    if message.from_user is None:
        return
    parts = [part.strip() for part in (message.text or "").partition(" ")[2].split("|")]
    if len(parts) < 2 or not parts[0].isdigit():
        await send_screen(message, "Укажи номер сделки, этап и причину отказа, если сделка проиграна.")
        return
    reason = parts[2] if len(parts) > 2 else None
    try:
        async with SessionFactory() as session:
            changed = await update_deal_stage(
                session, message.from_user.id, int(parts[0]), parts[1], reason
            )
    except (ValueError, PermissionError) as exc:
        await send_screen(message, str(exc))
        return
    await send_screen(message, "Этап сделки обновлён." if changed else "Сделка не найдена или нет доступа.")
