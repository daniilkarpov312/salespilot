from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import Message

from app.services.sales_playbook import find_objection, list_objections

router = Router(name="playbook")


@router.message(Command("playbook"))
@router.message(F.text.in_({"🛡 Возражения", "🎯 Библиотека возражений"}))
async def playbook_handler(message: Message) -> None:
    items = list_objections()
    lines = ["📚 Библиотека работы с возражениями:"]
    lines.extend(f"• {item['title']} — /objection {item['key']}" for item in items)
    lines.append("\nВыбери возражение или отправь /objection и свою формулировку.")
    await message.answer("\n".join(lines))


@router.message(Command("objection"))
async def objection_handler(message: Message) -> None:
    query = (message.text or "").partition(" ")[2].strip()
    if not query:
        await message.answer("Напиши возражение. Например: /objection дорого")
        return
    item = find_objection(query)
    if item is None:
        await message.answer("Не нашёл точное совпадение. Посмотри доступные темы: /playbook")
        return
    await message.answer(
        f"🎯 {item['title']}\n\n"
        f"**Ответ:** {item['response']}\n\n"
        f"**Уточняющий вопрос:** {item['question']}\n\n"
        f"**Следующий шаг:** {item['next_step']}\n\n"
        f"**Не стоит:** {item['avoid']}",
        parse_mode="Markdown",
    )
