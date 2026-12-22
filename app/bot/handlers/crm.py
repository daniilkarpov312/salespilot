from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message

from app.bot.keyboards.main import main_menu_keyboard
from app.database.session import SessionFactory
from app.services.clients import add_client, list_clients

router = Router(name="crm")


class ClientForm(StatesGroup):
    name = State()
    phone = State()


@router.message(Command("addclient"))
@router.message(F.text == "➕ Добавить")
async def add_client_start(message: Message, state: FSMContext) -> None:
    await state.set_state(ClientForm.name)
    await message.answer("Как зовут клиента? Для компании укажи её название.")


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
    except ValueError as exc:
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
    lines.extend(f"• #{client.id} {client.name}" + (f" — {client.phone}" if client.phone else "") for client in clients)
    await message.answer("\n".join(lines), reply_markup=main_menu_keyboard())


@router.message(Command("cancel"))
async def cancel_handler(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer("Действие отменено.", reply_markup=main_menu_keyboard())


@router.message(F.text == "🏠 Главная")
async def home_handler(message: Message) -> None:
    await message.answer(
        "🏠 SalesPilot\n\nБыстрые команды:\n/addclient — добавить клиента\n"
        "/clients — список клиентов\n/tasks — задачи (следующий модуль)",
        reply_markup=main_menu_keyboard(),
    )


@router.message(F.text == "✅ Задачи")
@router.message(Command("tasks"))
async def tasks_placeholder(message: Message) -> None:
    await message.answer("Раздел задач готовится. Следующий модуль добавит задачи и напоминания.")


@router.message(F.text == "👤 Профиль")
async def profile_handler(message: Message) -> None:
    if message.from_user is None:
        return
    await message.answer(
        f"👤 Telegram ID: {message.from_user.id}\n"
        "Личное рабочее пространство создано. Управление командами будет добавлено следующим этапом."
    )
