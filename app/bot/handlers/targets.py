from decimal import Decimal, InvalidOperation

from aiogram import F, Router

from aiogram.types import Message
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

from app.bot.keyboards.main import analytics_menu_keyboard

from app.database.session import SessionFactory
from app.services.sales_targets import get_sales_target_progress, set_sales_target

from app.bot.ui import send_screen

router = Router(name="targets")


class TargetForm(StatesGroup):
    amount = State()


def _parse_rubles(value: str) -> int:
    try:
        amount = Decimal(value.replace(",", "."))
    except InvalidOperation as exc:
        raise ValueError("Укажи сумму числом, например 150000 или 150000.50.") from exc
    if not amount.is_finite() or amount < 0 or amount > Decimal("1000000000"):
        raise ValueError("Сумма плана должна быть от 0 до 1 000 000 000 ₽.")
    amount_minor = amount * 100
    if amount_minor != amount_minor.to_integral_value():
        raise ValueError("Укажи не более двух знаков после запятой (копейки).")
    return int(amount_minor)


async def set_target_handler(message: Message) -> None:
    if message.from_user is None:
        return
    parts = (message.text or "").split()
    if len(parts) == 2:
        target_id = None
        amount_text = parts[1]
    elif len(parts) == 3 and parts[1].isdigit():
        target_id = int(parts[1])
        amount_text = parts[2]
    else:
        await send_screen(message, "Укажи сумму плана. Для сотрудника также укажи его Telegram ID. ")
        return
    try:
        amount_minor = _parse_rubles(amount_text)
        async with SessionFactory() as session:
            target = await set_sales_target(
                session, message.from_user.id, amount_minor, target_id
            )
    except (ValueError, PermissionError) as exc:
        await send_screen(message, str(exc))
        return
    await send_screen(message, 
        f"🎯 План установлен: {target.amount_target_minor / 100:,.2f} ₽ "
        f"на период {target.period_start:%d.%m}–{target.period_end:%d.%m}.".replace(",", " ")
    )


async def show_target_handler(message: Message) -> None:
    if message.from_user is None:
        return
    parts = (message.text or "").split()
    target_id = int(parts[1]) if len(parts) == 2 and parts[1].isdigit() else None
    if len(parts) > 2 or (len(parts) == 2 and target_id is None):
        await send_screen(message, "Укажи корректный Telegram ID сотрудника или открой свой план.")
        return
    try:
        async with SessionFactory() as session:
            progress = await get_sales_target_progress(session, message.from_user.id, target_id)
    except (ValueError, PermissionError) as exc:
        await send_screen(message, str(exc))
        return
    if progress is None:
        await send_screen(message, "Сначала открой главное меню.")
        return
    if progress["target_minor"] == 0:
        await send_screen(message, "План на этот месяц ещё не установлен. Установи его в настройках целей.")
        return
    await send_screen(message, 
        f"🎯 План · {progress['user']}\n"
        f"Период: {progress['period_start']:%d.%m}–{progress['period_end']:%d.%m}\n\n"
        f"План: {progress['target_minor'] / 100:,.2f} ₽\n"
        f"Продажи: {progress['sold_minor'] / 100:,.2f} ₽\n"
        f"Закрыто сделок: {progress['deals_count']}\n"
        f"Выполнение: {progress['progress']}%".replace(",", " ")
    )


@router.message(F.text == "🎯 Мой план")
async def target_button_handler(message: Message) -> None:
    if message.from_user is None:
        return
    try:
        async with SessionFactory() as session:
            progress = await get_sales_target_progress(session, message.from_user.id)
    except (ValueError, PermissionError) as exc:
        await send_screen(message, str(exc), reply_markup=analytics_menu_keyboard())
        return
    if progress is None:
        await send_screen(message, "Сначала открой главное меню.", reply_markup=analytics_menu_keyboard())
        return
    if progress["target_minor"] == 0:
        await send_screen(message, "План на этот месяц ещё не установлен. Нажми «Настроить план».", reply_markup=analytics_menu_keyboard())
        return
    await send_screen(
        message,
        f"🎯 План · {progress['user']}\nПериод: {progress['period_start']:%d.%m}–{progress['period_end']:%d.%m}\n\n"
        f"План: {progress['target_minor'] / 100:,.2f} ₽\nПродажи: {progress['sold_minor'] / 100:,.2f} ₽\n"
        f"Закрыто сделок: {progress['deals_count']}\nВыполнение: {progress['progress']}%".replace(",", " "),
        reply_markup=analytics_menu_keyboard(),
    )


@router.message(F.text == "⚙️ Настроить план")
async def target_setup_button(message: Message, state: FSMContext) -> None:
    await state.set_state(TargetForm.amount)
    await send_screen(message, "Введи месячный план продаж в рублях, например 150000.", reply_markup=analytics_menu_keyboard())


@router.message(TargetForm.amount)
async def target_setup_amount(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    try:
        amount_minor = _parse_rubles((message.text or "").strip())
        async with SessionFactory() as session:
            target = await set_sales_target(session, message.from_user.id, amount_minor)
    except (ValueError, PermissionError) as exc:
        await send_screen(message, str(exc), reply_markup=analytics_menu_keyboard())
        return
    await state.clear()
    await send_screen(
        message,
        f"🎯 План установлен: {target.amount_target_minor / 100:,.2f} ₽ на период "
        f"{target.period_start:%d.%m}–{target.period_end:%d.%m}.".replace(",", " "),
        reply_markup=analytics_menu_keyboard(),
    )
