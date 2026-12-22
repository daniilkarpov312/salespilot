from aiogram import F, Router
from aiogram.filters import CommandStart
from aiogram.types import Message

from app.bot.keyboards.main import main_menu_keyboard

router = Router(name="start")


@router.message(CommandStart())
async def start_handler(message: Message) -> None:
    first_name = message.from_user.first_name if message.from_user else "друг"
    await message.answer(
        f"Привет, {first_name}! 👋\n\n"
        "Это SalesPilot — твой компактный центр управления продажами.\n"
        "Сейчас мы собираем первую версию CRM. Выбери нужный раздел:",
        reply_markup=main_menu_keyboard(),
    )


@router.message(F.text.in_({"🏠 Главная", "👥 Клиенты", "➕ Добавить", "✅ Задачи", "👤 Профиль"}))
async def menu_placeholder_handler(message: Message) -> None:
    section = (message.text or "").split(" ", maxsplit=1)[-1]
    await message.answer(
        f"Раздел «{section}» добавляется в SalesPilot 1.0. "
        "Пока это стартовый каркас интерфейса."
    )
