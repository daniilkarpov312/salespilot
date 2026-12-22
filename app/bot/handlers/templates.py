from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import Message

from app.database.session import SessionFactory
from app.services.templates import create_template, delete_template, get_template, list_templates

router = Router(name="templates")


@router.message(Command("templates"))
@router.message(F.text == "💬 Шаблоны сообщений")
async def templates_handler(message: Message) -> None:
    if message.from_user is None:
        return
    async with SessionFactory() as session:
        templates = await list_templates(session, message.from_user.id)
    if not templates:
        await message.answer("Шаблонов пока нет или нет доступа. Создать: /template_add Название | Текст")
        return
    lines = ["💬 Шаблоны сообщений:"]
    lines.extend(f"#{item.id} · {item.title}" for item in templates)
    lines.append("\nОткрыть: /template ID")
    lines.append("Создать: /template_add Название | Текст")
    await message.answer("\n".join(lines))


@router.message(Command("template_add"))
async def template_add_handler(message: Message) -> None:
    if message.from_user is None:
        return
    raw = (message.text or "").partition(" ")[2]
    parts = raw.split("|", 1)
    if len(parts) != 2:
        await message.answer("Формат: /template_add Название | Текст сообщения")
        return
    try:
        async with SessionFactory() as session:
            template = await create_template(session, message.from_user.id, parts[0], parts[1])
    except (ValueError, PermissionError) as exc:
        await message.answer(str(exc))
        return
    await message.answer(f"✅ Шаблон #{template.id} «{template.title}» сохранён.")


@router.message(Command("template_delete"))
async def template_delete_handler(message: Message) -> None:
    if message.from_user is None:
        return
    raw_id = (message.text or "").partition(" ")[2].strip()
    if not raw_id.isdigit():
        await message.answer("Формат: /template_delete ID")
        return
    try:
        async with SessionFactory() as session:
            deleted = await delete_template(session, message.from_user.id, int(raw_id))
    except PermissionError as exc:
        await message.answer(str(exc))
        return
    await message.answer("Шаблон удалён." if deleted else "Шаблон не найден или нет доступа.")


@router.message(Command("template"))
async def template_detail_handler(message: Message) -> None:
    if message.from_user is None:
        return
    raw_id = (message.text or "").partition(" ")[2].strip()
    if not raw_id.isdigit():
        await message.answer("Формат: /template ID")
        return
    async with SessionFactory() as session:
        template = await get_template(session, message.from_user.id, int(raw_id))
    if template is None:
        await message.answer("Шаблон не найден или нет доступа.")
        return
    await message.answer(f"💬 {template.title}\n\n{template.body}")
