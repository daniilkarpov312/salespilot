from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message

from app.bot.keyboards.main import sales_menu_keyboard
from app.bot.ui import send_screen
from app.services.sales_playbook import find_objection, list_objections

router = Router(name="playbook")


class ObjectionForm(StatesGroup):
    query = State()


@router.message(Command("playbook"))
@router.message(F.text.in_({"🛡 Возражения", "🎯 Библиотека возражений"}))
async def playbook_handler(message: Message, state: FSMContext | None = None) -> None:
    items = list_objections()
    lines = ["📚 Библиотека работы с возражениями:"]
    lines.extend(f"• {item['title']}" for item in items)
    lines.append("\nОпиши возражение клиента своими словами — подберу ответ и следующий шаг.")
    if state is not None:
        await state.set_state(ObjectionForm.query)
    await send_screen(message, "\n".join(lines), reply_markup=sales_menu_keyboard())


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
        f"🎯 {item['title']}\n\n"
        f"**1. Как понять причину**\n{item['diagnosis']}\n\n"
        f"**2. Базовый ответ**\n{item['response']}\n\n"
        f"**3. Пример фразы**\n{item['script']}\n\n"
        f"**4. Уточняющий вопрос**\n{item['question']}\n\n"
        f"**5. Следующий шаг**\n{item['next_step']}\n\n"
        f"**Что зафиксировать в CRM**\n{item['crm_action']}\n\n"
        f"**Чего избегать**\n{item['avoid']}",
        parse_mode="Markdown",
        reply_markup=sales_menu_keyboard(),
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
        f"🎯 {item['title']}\n\n{item['response']}\n\n{item['script']}\n\nСледующий шаг: {item['next_step']}",
    )
