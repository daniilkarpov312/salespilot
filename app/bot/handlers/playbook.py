from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from app.bot.keyboards.main import sales_menu_keyboard
from app.bot.ui import send_screen
from app.services.sales_playbook import find_objection, list_objections

router = Router(name="playbook")


class ObjectionForm(StatesGroup):
    query = State()


def _objections_keyboard() -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(
            text=item["title"],
            callback_data=f"objection:item:{item['key']}",
        )]
        for item in list_objections()
    ]
    rows.append([
        InlineKeyboardButton(text="⬅️ К продажам", callback_data="objection:sales")
    ])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _objection_detail_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="⬅️ Ко всем возражениям", callback_data="objection:list")
    ]])


def _objection_text(item: dict[str, object]) -> str:
    return (
        f"🎯 {item['title']}\n\n"
        f"**1. Как понять причину**\n{item['diagnosis']}\n\n"
        f"**2. Базовый ответ**\n{item['response']}\n\n"
        f"**3. Пример фразы**\n{item['script']}\n\n"
        f"**4. Уточняющий вопрос**\n{item['question']}\n\n"
        f"**5. Следующий шаг**\n{item['next_step']}\n\n"
        f"**Что зафиксировать в CRM**\n{item['crm_action']}\n\n"
        f"**Чего избегать**\n{item['avoid']}"
    )


@router.message(Command("playbook"))
@router.message(F.text.in_({"🛡 Возражения", "🎯 Библиотека возражений"}))
async def playbook_handler(message: Message, state: FSMContext | None = None) -> None:
    lines = ["📚 Библиотека работы с возражениями:", ""]
    lines.append("Нажми на возражение, чтобы открыть готовую отработку.")
    lines.append("Или опиши ситуацию клиента обычным сообщением — подберу подходящий вариант.")
    if state is not None:
        await state.set_state(ObjectionForm.query)
    await send_screen(
        message,
        "\n".join(lines),
        reply_markup=_objections_keyboard(),
    )


@router.callback_query(F.data == "objection:sales")
async def objection_sales_callback(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    if callback.message is not None:
        await send_screen(
            callback.message,
            "🎯 Инструменты продаж\\nТехники, возражения и готовые сообщения.",
            reply_markup=sales_menu_keyboard(),
        )
    await callback.answer()


@router.callback_query(F.data == "objection:list")
async def objection_list_callback(callback: CallbackQuery, state: FSMContext) -> None:
    if state is not None:
        await state.set_state(ObjectionForm.query)
    if callback.message is not None:
        await send_screen(
            callback.message,
            "📚 Библиотека работы с возражениями:\n\n"
            "Нажми на возражение, чтобы открыть готовую отработку. "
            "Или опиши ситуацию клиента обычным сообщением.",
            reply_markup=_objections_keyboard(),
        )
    await callback.answer()


@router.callback_query(F.data.startswith("objection:item:"))
async def objection_detail_callback(callback: CallbackQuery, state: FSMContext) -> None:
    key = callback.data.rsplit(":", 1)[-1]
    item = next((entry for entry in list_objections() if entry["key"] == key), None)
    if state is not None:
        await state.clear()
    if item is None:
        await callback.answer("Не удалось найти это возражение. Открой библиотеку заново.", show_alert=True)
        return
    if callback.message is not None:
        await send_screen(
            callback.message,
            _objection_text(item),
            parse_mode="Markdown",
            reply_markup=_objection_detail_keyboard(),
        )
    await callback.answer()


@router.message(ObjectionForm.query)
async def objection_text_handler(message: Message, state: FSMContext) -> None:
    query = (message.text or "").strip()
    if not query:
        await send_screen(message, "Напиши возражение текстом, например: «дорого» или «нужно подумать».", reply_markup=sales_menu_keyboard())
        return
    item = find_objection(query)
    if item is None:
        await send_screen(message, "Не нашёл точное совпадение. Попробуй описать возражение другими словами.", reply_markup=sales_menu_keyboard())
        return
    await state.clear()
    await send_screen(
        message,
        _objection_text(item),
        parse_mode="Markdown",
        reply_markup=_objection_detail_keyboard(),
    )


@router.message(Command("objection"))
async def objection_handler(message: Message) -> None:
    query = (message.text or "").partition(" ")[2].strip()
    item = find_objection(query) if query else None
    if item is None:
        await send_screen(message, "Не нашёл подходящее возражение. Открой раздел «Возражения» и опиши ситуацию своими словами.")
        return
    await send_screen(
        message,
        _objection_text(item),
        parse_mode="Markdown",
        reply_markup=_objection_detail_keyboard(),
    )
