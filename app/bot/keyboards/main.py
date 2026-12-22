from aiogram.types import KeyboardButton, ReplyKeyboardMarkup


def main_menu_keyboard() -> ReplyKeyboardMarkup:
    """Return the compact primary navigation keyboard."""
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text="🏠 Главная"),
                KeyboardButton(text="👥 Клиенты"),
            ],
            [
                KeyboardButton(text="➕ Добавить"),
                KeyboardButton(text="✅ Задачи"),
                KeyboardButton(text="👤 Профиль"),
            ],
        ],
        resize_keyboard=True,
        input_field_placeholder="Выберите раздел SalesPilot",
        selective=True,
    )
