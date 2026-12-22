from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message
from sqlalchemy import select

from app.bot.keyboards.main import main_menu_keyboard
from app.database.models import Client
from app.database.session import SessionFactory
from app.services.accounts import get_active_membership
from app.services.analytics import get_dashboard_stats
from app.services.clients import add_client, list_clients, set_client_archived, transfer_client
from app.services.permissions import has_permission

router = Router(name="crm")


class ClientForm(StatesGroup):
    name = State()
    phone = State()


@router.message(Command("addclient"))
@router.message(F.text == "➕ Добавить")
async def add_client_start(message: Message, state: FSMContext) -> None:
    await state.set_state(ClientForm.name)
    await message.answer("Как зовут клиента? Для компании используй /addcompany.")


@router.message(Command("addcompany"))
async def add_company_handler(message: Message) -> None:
    if message.from_user is None:
        return
    raw = (message.text or "").partition(" ")[2].strip()
    parts = [part.strip() for part in raw.split("|")]
    if len(parts) < 1 or len(parts[0]) < 2:
        await message.answer("Формат: /addcompany Название компании | Телефон (необязательно)")
        return
    phone = parts[1] if len(parts) > 1 and parts[1] else None
    try:
        async with SessionFactory() as session:
            client = await add_client(
                session, message.from_user.id, parts[0], phone,
                client_type="company", company_name=parts[0],
            )
    except (ValueError, PermissionError) as exc:
        await message.answer(str(exc))
        return
    await message.answer(f"🏢 Компания добавлена: #{client.id} · {client.name}")


@router.message(ClientForm.name)
async def add_client_name(message: Message, state: FSMContext) -> None:
    name = (message.text or "").strip()
    if len(name) < 2 or len(name) > 200:
        await message.answer("Имя или название должно содержать от 2 до 200 символов. Попробуй ещё раз.")
        return
    await state.update_data(name=name)
    await state.set_state(ClientForm.phone)
    await message.answer("Укажи телефон или отправь «—», если телефона пока нет.")


@router.message(ClientForm.phone)
async def add_client_phone(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    phone = (message.text or "").strip()
    if phone == "—":
        phone = ""
    if len(phone) > 40:
        await message.answer("Телефон слишком длинный. Введи номер ещё раз.")
        return
    data = await state.get_data()
    try:
        async with SessionFactory() as session:
            client = await add_client(session, message.from_user.id, data["name"], phone or None)
    except (ValueError, PermissionError) as exc:
        await state.clear()
        await message.answer(str(exc))
        return
    await state.clear()
    await message.answer(
        f"✅ Клиент добавлен\n\n#{client.id} · {client.name}"
        + (f"\nТелефон: {client.phone}" if client.phone else ""),
        reply_markup=main_menu_keyboard(),
    )


@router.message(Command("clients"))
@router.message(F.text == "👥 Клиенты")
async def clients_handler(message: Message) -> None:
    if message.from_user is None:
        return
    async with SessionFactory() as session:
        clients = await list_clients(session, message.from_user.id)
    if not clients:
        await message.answer("Пока клиентов нет. Нажми «➕ Добавить», чтобы создать первого.")
        return
    lines = ["👥 Последние клиенты:"]
    lines.extend(
        f"• #{client.id} {client.name}" +
        (f" — {client.phone}" if client.phone else "") +
        (" · Компания" if client.client_type == "company" else "")
        for client in clients
    )
    lines.append("\nПоиск: /search имя или телефон")
    lines.append("Архив: /archive ID · Восстановить: /restore ID")
    lines.append("Передать: /transfer CLIENT_ID TELEGRAM_ID")
    await message.answer("\n".join(lines), reply_markup=main_menu_keyboard())


@router.message(Command("search"))
async def search_clients_handler(message: Message) -> None:
    if message.from_user is None:
        return
    term = (message.text or "").partition(" ")[2].strip()
    if len(term) < 2:
        await message.answer("Укажи минимум два символа: /search Иван")
        return
    async with SessionFactory() as session:
        context = await get_active_membership(session, message.from_user.id)
        if context is None:
            await message.answer("Сначала выполни /start.")
            return
        user, membership, _ = context
        if not (has_permission(membership, "clients.view_own") or has_permission(membership, "clients.view_all")):
            await message.answer("У тебя нет права просматривать клиентов.")
            return
        query = select(Client).where(
            Client.organization_id == membership.organization_id,
            Client.is_archived.is_(False),
            (Client.name.ilike(f"%{term}%")) | (Client.phone.ilike(f"%{term}%")) |
            (Client.company_name.ilike(f"%{term}%")),
        )
        if not has_permission(membership, "clients.view_all"):
            query = query.where(Client.owner_user_id == user.id)
        result = await session.execute(query.order_by(Client.id.desc()).limit(15))
        found = list(result.scalars().all())
    if not found:
        await message.answer("Ничего не найдено.")
        return
    await message.answer("\n".join(
        ["🔎 Результаты поиска:"] +
        [f"#{item.id} · {item.name}" + (f" · {item.phone}" if item.phone else "") for item in found]
    ))


@router.message(Command("transfer"))
async def transfer_client_handler(message: Message) -> None:
    if message.from_user is None:
        return
    parts = (message.text or "").split()
    if len(parts) != 3 or not parts[1].isdigit() or not parts[2].isdigit():
        await message.answer("Формат: /transfer CLIENT_ID TELEGRAM_ID")
        return
    try:
        async with SessionFactory() as session:
            transferred = await transfer_client(
                session, message.from_user.id, int(parts[1]), int(parts[2])
            )
    except (ValueError, PermissionError) as exc:
        await message.answer(str(exc))
        return
    await message.answer("✅ Клиент и связанные активные сделки/задачи переданы." if transferred else "Клиент не найден или нет доступа.")


@router.message(Command("archive"))
@router.message(Command("restore"))
async def archive_restore_handler(message: Message) -> None:
    if message.from_user is None:
        return
    command = (message.text or "").split(maxsplit=1)
    if len(command) != 2 or not command[1].isdigit():
        await message.answer("Укажи ID клиента: /archive 12 или /restore 12")
        return
    archived = command[0].split("@")[0] == "/archive"
    try:
        async with SessionFactory() as session:
            changed = await set_client_archived(session, message.from_user.id, int(command[1]), archived)
    except PermissionError as exc:
        await message.answer(str(exc))
        return
    await message.answer(
        "Клиент перемещён в архив." if archived and changed else
        "Клиент восстановлен." if changed else "Клиент не найден или нет доступа."
    )


@router.message(Command("cancel"))
async def cancel_handler(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer("Действие отменено.", reply_markup=main_menu_keyboard())


@router.message(F.text == "🏠 Главная")
async def home_handler(message: Message) -> None:
    if message.from_user is None:
        return
    async with SessionFactory() as session:
        stats = await get_dashboard_stats(session, message.from_user.id)
    if stats is None:
        await message.answer("🏠 SalesPilot\n\nТвоё рабочее пространство готово. Нажми /help, чтобы увидеть команды.", reply_markup=main_menu_keyboard())
        return
    await message.answer(
        f"🏠 SalesPilot · {stats['organization']}\n\n"
        f"👥 Клиенты: {stats['clients']}   💼 Сделки: {stats['deals']}\n"
        f"✅ Задачи: {stats['open_tasks']}   ⚠️ Просрочено: {stats['overdue']}\n"
        f"🏆 Продажи: {stats['won_amount']:,.0f} ₽\n"
        f"📈 Конверсия: {stats['conversion']}%\n\n"
        "Быстрые действия: /addclient · /addtask · /stats".replace(",", " "),
        reply_markup=main_menu_keyboard(),
    )


@router.message(F.text == "👤 Профиль")
async def profile_handler(message: Message) -> None:
    if message.from_user is None:
        return
    async with SessionFactory() as session:
        context = await get_active_membership(session, message.from_user.id)
    if context is None:
        await message.answer("Сначала выполни /start.")
        return
    _, membership, organization = context
    await message.answer(
        f"👤 Telegram ID: {message.from_user.id}\n"
        f"🏢 {organization.name}\n"
        f"Роль: {membership.role}\n"
        "Рабочие пространства: /orgs"
    )
