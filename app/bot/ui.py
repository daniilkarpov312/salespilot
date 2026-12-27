from __future__ import annotations

import logging

from aiogram.exceptions import TelegramAPIError
from aiogram.types import Message, ReplyKeyboardMarkup


from app.bot.keyboards.main import main_menu_keyboard

logger = logging.getLogger(__name__)

NAVIGATION_BUTTONS = {
    "/start", "🏠 Главная", "☀️ Мой день", "👥 Клиенты", "📋 Список клиентов",
    "➕ Добавить клиента", "🔎 Поиск клиента", "🏢 Добавить компанию",
    "🗂 Архив клиентов", "📝 Заметки", "💼 Сделки", "📋 Список сделок",
    "➕ Новая сделка", "🧭 Воронка продаж", "📅 Задачи", "📋 Мои задачи",
    "➕ Новая задача", "⏰ Напоминания", "🎯 Продажи", "🧠 Техники продаж",
    "🛡 Возражения", "💬 Шаблоны сообщений", "📊 Аналитика", "👥 Команда",
    "⚙️ Ещё", "🦷 Стоматология", "🔎 Умный поиск", "🔎 Поиск по стоматологии", "🦷 Виды лечения",
    "🔍 Симптомы и жалобы", "📖 Термины", "💬 Объяснить пациенту",
    "⚖️ Сравнение методов", "🛡 Возражения пациентов", "🧭 Этапы общения",
    "🎓 Обучение менеджера", "✉️ Шаблоны сообщений", "❓ Вопросы пациенту",
    "🔎 Найти по описанию", "😟 Жалобы и симптомы", "🦷 Услуги и лечение",
    "💬 Объяснения пациентам", "📚 Термины", "🧑‍💼 Помощь менеджеру",
    "⬅️ К стоматологии",
    "👤 Профиль", "🏢 Организация", "📥 Импорт", "📤 Экспорт",
    "❓ Помощь", "⬅️ Главное меню", "⬅️ К продажам",
    "🔔 Настройки сводки", "📄 Экспорт XLSX", "🔄 Изменить этап сделки",
    "⚙️ Фильтр клиентов", "📋 Мои пространства", "➕ Создать пространство",
    "🔄 Сменить пространство", "📊 Общая аналитика", "🎯 Мой план", "👥 Планы команды", "➕ План сотруднику", "⬅️ К аналитике",
    "⚙️ Настроить план", "🧾 Журнал действий", "➕ Создать шаблон",
    "🗑 Удалить шаблон", "➕ Добавить этап", "➖ Удалить этап", "↕️ Порядок этапов",
    "🔧 Изменить роль", "🔐 Права доступа", "📚 Профили импорта",
    "⬅️ К импорту", "⬅️ К дополнительным функциям",
    "⬅️ К сделкам", "⬅️ К карточке сделки", "⬅️ К шаблонам", "⬅️ К воронке", "⬅️ В задачи", "⬅️ К клиентам",
    "⬅️ В команду", "⬅️ В организацию", "⬅️ К выбору сделки", "❌ Отмена",
    "✏️ Данные сделки", "🔁 Повторяющаяся задача", "🏭 Отраслевые сценарии",
    "📊 По воронкам", "📈 Конверсия по месяцам", "👥 Отчёт по команде",
    "👤 Список сотрудников", "➕ Пригласить сотрудника", "➖ Удалить сотрудника",
    "🔐 Безопасность", "📋 Список шаблонов", "🗂 Мои воронки",
    "📋 Этапы воронки", "📌 Обязательные поля",
}

# These back/cancel handlers are filtered by the active FSM state, so they must run before cleanup.
STATEFUL_NAVIGATION_BUTTONS = {
    "⬅️ К сделкам", "⬅️ К карточке сделки", "⬅️ К выбору сделки", "⬅️ В команду",
    "⬅️ В организацию", "❌ Отмена",
}

# One replaceable screen and the last section keyboard per private chat/user.
_screen_messages: dict[int, int] = {}
_screen_images: dict[int, list[int]] = {}
_screen_reply_markups: dict[int, ReplyKeyboardMarkup] = {}


async def send_screen(message: Message, text: str, **kwargs):
    """Replace the previous bot screen, then send the new one."""
    if not hasattr(message, "chat") or message.chat.type != "private":
        return await message.answer(text, **kwargs)
    key = message.chat.id
    supplied_markup = kwargs.get("reply_markup")
    if isinstance(supplied_markup, ReplyKeyboardMarkup):
        _screen_reply_markups[key] = supplied_markup
    elif "reply_markup" not in kwargs:
        kwargs["reply_markup"] = _screen_reply_markups.setdefault(key, main_menu_keyboard())
    previous_id = _screen_messages.get(key)
    previous_image_ids = _screen_images.pop(key, [])
    if isinstance(previous_image_ids, int):
        previous_image_ids = [previous_image_ids]
    for message_id in ([previous_id] if previous_id is not None else []) + previous_image_ids:
        try:
            await message.bot.delete_message(chat_id=message.chat.id, message_id=message_id)
        except TelegramAPIError:
            logger.debug("Could not remove previous screen %s", message_id, exc_info=True)
    sent = await message.answer(text, **kwargs)
    _screen_messages[key] = sent.message_id
    return sent


async def send_photo_screen(
    message: Message,
    text: str,
    photo: str,
    caption: str,
    extra_photos: list[tuple[str, str]] | None = None,
    **kwargs,
):
    """Replace the current screen with an image followed by its full text."""
    if not hasattr(message, "chat") or message.chat.type != "private":
        return await message.answer(text, **kwargs)
    key = message.chat.id
    supplied_markup = kwargs.get("reply_markup")
    if isinstance(supplied_markup, ReplyKeyboardMarkup):
        _screen_reply_markups[key] = supplied_markup
    elif "reply_markup" not in kwargs:
        kwargs["reply_markup"] = _screen_reply_markups.setdefault(key, main_menu_keyboard())

    previous_id = _screen_messages.get(key)
    previous_image_ids = _screen_images.pop(key, [])
    if isinstance(previous_image_ids, int):
        previous_image_ids = [previous_image_ids]
    for message_id in ([previous_id] if previous_id is not None else []) + previous_image_ids:
        try:
            await message.bot.delete_message(chat_id=message.chat.id, message_id=message_id)
        except TelegramAPIError:
            logger.debug("Could not remove previous screen %s", message_id, exc_info=True)

    try:
        sent_photo = await message.answer_photo(photo=photo, caption=caption)
    except TelegramAPIError:
        logger.warning("Could not send dentistry illustration", exc_info=True)
        return await send_screen(message, text, **kwargs)

    image_ids = [sent_photo.message_id]
    for extra_photo, extra_caption in extra_photos or []:
        try:
            sent_extra = await message.answer_photo(photo=extra_photo, caption=extra_caption)
            image_ids.append(sent_extra.message_id)
        except TelegramAPIError:
            logger.warning("Could not send one of the dentistry stage illustrations", exc_info=True)

    sent_text = await message.answer(text, **kwargs)
    _screen_images[key] = image_ids
    _screen_messages[key] = sent_text.message_id
    return sent_text


async def delete_incoming_message(message: Message) -> None:
    """Best-effort cleanup of user input after its handler has processed it."""
    if not hasattr(message, "chat") or message.chat.type != "private":
        return
    try:
        await message.delete()
    except TelegramAPIError:
        logger.debug("Could not delete incoming message %s", message.message_id, exc_info=True)


class DeleteIncomingMessageMiddleware:
    async def __call__(self, handler, event: Message, data: dict):
        # CRM records can contain personal and commercial data. Never process
        # messages from groups or channels where other members could see replies.
        if not hasattr(event, "chat") or event.chat.type != "private":
            return None
        state = data.get("state")
        text = (getattr(event, "text", None) or "").strip()
        is_command = text.startswith("/")
        should_clear_state = state is not None and (is_command or text in NAVIGATION_BUTTONS)
        defer_state_clear = text in STATEFUL_NAVIGATION_BUTTONS and not is_command
        initial_state = await state.get_state() if should_clear_state and defer_state_clear else None
        if should_clear_state and not defer_state_clear:
            await state.clear()
        try:
            # State-filtered back/cancel handlers need the current state to match.
            # Preserve an intentional transition to another FSM step, but clear
            # the form if no handler changed the state (including an unmatched button).
            return await handler(event, data)
        finally:
            if should_clear_state and defer_state_clear and await state.get_state() == initial_state:
                await state.clear()
            await delete_incoming_message(event)


class PrivateCallbackMiddleware:
    async def __call__(self, handler, event, data: dict):
        message = getattr(event, "message", None)
        chat = getattr(message, "chat", None)
        if chat is None or chat.type != "private":
            answer = getattr(event, "answer", None)
            if answer is not None:
                await answer()
            return None
        return await handler(event, data)
