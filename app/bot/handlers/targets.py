from decimal import Decimal, InvalidOperation

from aiogram import F, Router

from aiogram.types import Message
from sqlalchemy import select
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

from app.bot.keyboards.main import analytics_menu_keyboard, team_target_member_keyboard

from app.database.session import SessionFactory
from app.database.models import Membership, User
from app.services.accounts import get_active_membership
from app.services.permissions import has_permission
from app.services.sales_targets import get_sales_target_progress, set_sales_target

from app.bot.ui import send_screen

router = Router(name="targets")


class TargetForm(StatesGroup):
    amount = State()
    member_view = State()
    member_set = State()
    member_amount = State()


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


async def _target_members(session, telegram_id: int, permission: str) -> list[tuple[int, str]]:
    context = await get_active_membership(session, telegram_id)
    if context is None:
        raise ValueError("Сначала открой главное меню.")
    _, membership, organization = context
    if not has_permission(membership, permission):
        raise PermissionError("У твоей роли нет доступа к планам команды.")
    result = await session.execute(
        select(User.telegram_id, User.first_name, User.username)
        .join(Membership, Membership.user_id == User.id)
        .where(
            Membership.organization_id == organization.id,
            Membership.is_active.is_(True),
        )
        .order_by(User.first_name, User.id)
    )
    return [
        (telegram_id_value, first_name or username or str(telegram_id_value))
        for telegram_id_value, first_name, username in result.all()
    ]


def _format_target_progress(progress: dict) -> str:
    if progress["target_minor"] == 0:
        return f"🎯 План · {progress['user']}\\nНа этот месяц план ещё не установлен."
    return (
        f"🎯 План · {progress['user']}\\n"
        f"Период: {progress['period_start']:%d.%m}–{progress['period_end']:%d.%m}\\n\\n"
        f"План: {progress['target_minor'] / 100:,.2f} ₽\\n"
        f"Продажи: {progress['sold_minor'] / 100:,.2f} ₽\\n"
        f"Закрыто сделок: {progress['deals_count']}\\n"
        f"Выполнение: {progress['progress']}%"
    ).replace(",", " ")


@router.message(F.text == "👥 Планы команды")
async def team_targets_button(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    try:
        async with SessionFactory() as session:
            members = await _target_members(session, message.from_user.id, "targets.view_all")
    except (ValueError, PermissionError) as exc:
        await send_screen(message, str(exc), reply_markup=analytics_menu_keyboard())
        return
    if not members:
        await send_screen(message, "В команде пока нет сотрудников.", reply_markup=analytics_menu_keyboard())
        return
    await state.set_state(TargetForm.member_view)
    await send_screen(
        message,
        "Выбери сотрудника, чтобы посмотреть его месячный план и выполнение.",
        reply_markup=team_target_member_keyboard(members, "view"),
    )


@router.message(TargetForm.member_view, F.text.startswith("👤 "))
async def show_team_member_target(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    raw = (message.text or "").rsplit("ID ", 1)
    if len(raw) != 2 or not raw[1].isdigit():
        await send_screen(message, "Не удалось определить сотрудника. Выбери его из списка.")
        return
    try:
        async with SessionFactory() as session:
            progress = await get_sales_target_progress(
                session, message.from_user.id, int(raw[1])
            )
    except (ValueError, PermissionError) as exc:
        await state.clear()
        await send_screen(message, str(exc), reply_markup=analytics_menu_keyboard())
        return
    await state.clear()
    await send_screen(
        message,
        _format_target_progress(progress) if progress else "Не удалось загрузить план.",
        reply_markup=analytics_menu_keyboard(),
    )


@router.message(F.text == "➕ План сотруднику")
async def start_team_target_setup(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    try:
        async with SessionFactory() as session:
            members = await _target_members(session, message.from_user.id, "targets.manage")
    except (ValueError, PermissionError) as exc:
        await send_screen(message, str(exc), reply_markup=analytics_menu_keyboard())
        return
    if not members:
        await send_screen(message, "В команде пока нет сотрудников.", reply_markup=analytics_menu_keyboard())
        return
    await state.set_state(TargetForm.member_set)
    await send_screen(
        message,
        "Выбери сотрудника, которому нужно назначить месячный план.",
        reply_markup=team_target_member_keyboard(members, "set"),
    )


@router.message(TargetForm.member_set, F.text.startswith("🎯 "))
async def select_team_target_member(message: Message, state: FSMContext) -> None:
    raw = (message.text or "").rsplit("ID ", 1)
    if len(raw) != 2 or not raw[1].isdigit():
        await send_screen(message, "Не удалось определить сотрудника. Выбери его из списка.")
        return
    await state.update_data(target_member_id=int(raw[1]))
    await state.set_state(TargetForm.member_amount)
    await send_screen(message, "Введи месячный план сотрудника в рублях, например 150000 или 150000.50.")


@router.message(TargetForm.member_amount)
async def set_team_target_amount(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    data = await state.get_data()
    target_member_id = data.get("target_member_id")
    if not isinstance(target_member_id, int) or isinstance(target_member_id, bool) or target_member_id <= 0:
        await state.clear()
        await send_screen(message, "Не выбран сотрудник. Открой раздел «Планы сотруднику» ещё раз.", reply_markup=analytics_menu_keyboard())
        return
    try:
        amount_minor = _parse_rubles((message.text or "").strip())
        async with SessionFactory() as session:
            target = await set_sales_target(
                session, message.from_user.id, amount_minor, target_member_id
            )
    except (ValueError, PermissionError) as exc:
        await send_screen(message, str(exc), reply_markup=analytics_menu_keyboard())
        return
    await state.clear()
    await send_screen(
        message,
        f"🎯 План сотрудника установлен: {target.amount_target_minor / 100:,.2f} ₽ на период "
        f"{target.period_start:%d.%m}–{target.period_end:%d.%m}.".replace(",", " "),
        reply_markup=analytics_menu_keyboard(),
    )


@router.message(F.text == "⬅️ К аналитике")
async def back_to_analytics(message: Message, state: FSMContext) -> None:
    await state.clear()
    await send_screen(message, "📊 Аналитика и планы продаж.", reply_markup=analytics_menu_keyboard())
