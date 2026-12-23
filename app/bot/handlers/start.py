from aiogram import Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

from app.bot.keyboards.main import main_menu_keyboard
from app.database.session import SessionFactory
from app.services.accounts import accept_invitation, get_or_create_user

from app.bot.ui import send_screen

router = Router(name="start")


@router.message(Command("cancel"))
async def cancel_handler(message: Message, state: FSMContext) -> None:
    await state.clear()
    await send_screen(
        message,
        "Текущее действие отменено. Главное меню SalesPilot.",
        reply_markup=main_menu_keyboard(),
    )


@router.message(CommandStart())
async def start_handler(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    await state.clear()
    payload = (message.text or "").partition(" ")[2].strip()
    if payload.startswith("invite_"):
        token = payload.removeprefix("invite_")
        try:
            async with SessionFactory() as session:
                organization = await accept_invitation(session, message.from_user, token)
        except ValueError as exc:
            await send_screen(message, str(exc))
            return
        await send_screen(
            message,
            f"🎉 Ты присоединился к организации «{organization.name}».",
            reply_markup=main_menu_keyboard(),
        )
        return
    async with SessionFactory() as session:
        _, organization = await get_or_create_user(session, message.from_user)
    first_name = message.from_user.first_name or "друг"
    await send_screen(
        message,
        f"Привет, {first_name}! 👋\n\n"
        "Добро пожаловать в SalesPilot. Твоё рабочее пространство готово.\n"
        f"🏢 {organization.name}\n\n"
        "Добавляй клиентов, веди сделки и не забывай о задачах.",
        reply_markup=main_menu_keyboard(),
    )
