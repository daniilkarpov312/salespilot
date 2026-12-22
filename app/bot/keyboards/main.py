from aiogram.types import KeyboardButton, ReplyKeyboardMarkup


def _keyboard(rows: list[list[str]], placeholder: str) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=item) for item in row] for row in rows],
        resize_keyboard=True,
        input_field_placeholder=placeholder,
        selective=True,
    )


def main_menu_keyboard() -> ReplyKeyboardMarkup:
    """Compact top-level navigation; detailed actions live in section menus."""
    return _keyboard([
        ["🏠 Главная", "👥 Клиенты"],
        ["💼 Сделки", "📅 Задачи"],
        ["🎯 Продажи", "📊 Аналитика"],
        ["👥 Команда", "⚙️ Ещё"],
    ], "Выберите раздел SalesPilot")


def clients_menu_keyboard() -> ReplyKeyboardMarkup:
    return _keyboard([
        ["📋 Список клиентов", "➕ Добавить клиента"],
        ["🔎 Поиск клиента", "🏢 Добавить компанию"],
        ["🗂 Архив клиентов", "📝 Заметки"],
        ["⬅️ Главное меню"],
    ], "Раздел клиентов")


def deals_menu_keyboard() -> ReplyKeyboardMarkup:
    return _keyboard([
        ["📋 Список сделок", "➕ Новая сделка"],
        ["🧭 Воронка продаж", "⬅️ Главное меню"],
    ], "Раздел сделок")


def tasks_menu_keyboard() -> ReplyKeyboardMarkup:
    return _keyboard([
        ["📋 Мои задачи", "➕ Новая задача"],
        ["⏰ Напоминания", "⬅️ Главное меню"],
    ], "Раздел задач")


def sales_menu_keyboard() -> ReplyKeyboardMarkup:
    return _keyboard([
        ["🧠 Техники продаж", "🛡 Возражения"],
        ["💬 Шаблоны сообщений", "⬅️ Главное меню"],
    ], "Инструменты продаж")


def sales_techniques_keyboard() -> ReplyKeyboardMarkup:
    return _keyboard([
        ["🧩 SPIN", "✨ FAB"],
        ["📣 AIDA", "🤝 Выявление потребности"],
        ["🔒 Закрытие сделки", "🎭 Тренировка диалога"],
        ["⬅️ К продажам"],
    ], "Выберите технику продаж")


def more_menu_keyboard() -> ReplyKeyboardMarkup:
    return _keyboard([
        ["👤 Профиль", "🏢 Организация"],
        ["📥 Импорт", "📤 Экспорт"],
        ["❓ Помощь", "⬅️ Главное меню"],
    ], "Дополнительные функции")
