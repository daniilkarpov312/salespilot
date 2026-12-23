from aiogram import F, Router
from aiogram.filters import Command

from aiogram.types import Message

from app.bot.keyboards.main import more_menu_keyboard
from app.bot.ui import send_screen

router = Router(name="help")


@router.message(Command("help"))
@router.message(F.text == "❓ Помощь")
async def help_handler(message: Message) -> None:
    await send_screen(
        message,
        "❓ Помощь по SalesPilot\n\n"
        "Управляй CRM с помощью кнопок внизу экрана.\n\n"
        "👥 Клиенты — карточки, поиск, заметки и архив.\n"
        "💼 Сделки — создание, список и этапы продаж.\n"
        "📅 Задачи — планирование и напоминания.\n"
        "🎯 Продажи — техники, возражения и шаблоны.\n"
        "📊 Аналитика — показатели и результаты.\n"
        "👥 Команда — сотрудники и доступы.\n"
        "⚙️ Ещё — организация, импорт и экспорт.\n\n"
        "Переходи между разделами кнопками — экран будет заменяться, "
        "а отправленные сообщения будут автоматически удаляться.",
        reply_markup=more_menu_keyboard(),
    )
