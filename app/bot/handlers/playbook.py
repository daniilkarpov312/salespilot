from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import Message

from app.services.sales_playbook import find_objection, list_objections

from app.bot.ui import send_screen

router = Router(name="playbook")


@router.message(Command("playbook"))
@router.message(F.text.in_({"🛡 Возражения", "🎯 Библиотека возражений"}))
async def playbook_handler(message: Message) -> None:
    items = list_objections()
    lines = ["📚 Библиотека работы с возражениями:"]
    lines.extend(f"• {item['title']} — /objection {item['key']}" for item in items)
    lines.append("\nВыбери возражение или отправь /objection и свою формулировку.")
    await send_screen(message, "\n".join(lines))


@router.message(Command("objection"))
async def objection_handler(message: Message) -> None:
    query = (message.text or "").partition(" ")[2].strip()
    if not query:
        await send_screen(message, "Напиши возражение своими словами, и я подберу подходящий ответ.")
        return
    item = find_objection(query)
    if item is None:
        await send_screen(message, "Не нашёл точное совпадение. Попробуй описать ситуацию другими словами.")
        return
    await send_screen(message, 
        f"🎯 {item['title']}\n\n"
        f"**1. Как понять причину**\n{item['diagnosis']}\n\n"
        f"**2. Базовый ответ**\n{item['response']}\n\n"
        f"**3. Пример фразы**\n{item['script']}\n\n"
        f"**4. Уточняющий вопрос**\n{item['question']}\n\n"
        f"**5. Следующий шаг**\n{item['next_step']}\n\n"
        f"**Что зафиксировать в CRM**\n{item['crm_action']}\n\n"
        f"**Чего избегать**\n{item['avoid']}",
        parse_mode="Markdown",
    )
