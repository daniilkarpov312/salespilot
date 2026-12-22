from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import Message

from app.bot.keyboards.main import sales_menu_keyboard
from app.database.session import SessionFactory
from app.services.templates import create_template, delete_template, get_template, list_templates

from app.bot.ui import send_screen

router = Router(name="templates")


@router.message(Command("templates"))
@router.message(F.text == "💬 Шаблоны сообщений")
async def templates_handler(message: Message) -> None:
    if message.from_user is None:
        return
    async with SessionFactory() as session:
        templates = await list_templates(session, message.from_user.id)
    if not templates:
        await send_screen(message, "Шаблонов пока нет или нет доступа. Создай первый шаблон в разделе шаблонов.", reply_markup=sales_menu_keyboard())
        return
    lines = ["💬 Шаблоны сообщений:"]
    lines.extend(f"#{item.id} · {item.title}" for item in templates)
    lines.append("")
    lines.append("")
    await send_screen(message, "\n".join(lines), reply_markup=sales_menu_keyboard())


@router.message(Command("template_add"))
async def template_add_handler(message: Message) -> None:
    if message.from_user is None:
        return
    raw = (message.text or "").partition(" ")[2]
    parts = raw.split("|", 1)
    if len(parts) != 2:
        await send_screen(message, "Укажи название и текст шаблона через |.")
        return
    try:
        async with SessionFactory() as session:
            template = await create_template(session, message.from_user.id, parts[0], parts[1])
    except (ValueError, PermissionError) as exc:
        await send_screen(message, str(exc))
        return
    await send_screen(message, f"✅ Шаблон #{template.id} «{template.title}» сохранён.")


@router.message(Command("template_delete"))
async def template_delete_handler(message: Message) -> None:
    if message.from_user is None:
        return
    raw_id = (message.text or "").partition(" ")[2].strip()
    if not raw_id.isdigit():
        await send_screen(message, "Укажи номер шаблона, который нужно удалить.")
        return
    try:
        async with SessionFactory() as session:
            deleted = await delete_template(session, message.from_user.id, int(raw_id))
    except PermissionError as exc:
        await send_screen(message, str(exc))
        return
    await send_screen(message, "Шаблон удалён." if deleted else "Шаблон не найден или нет доступа.")


@router.message(Command("template"))
async def template_detail_handler(message: Message) -> None:
    if message.from_user is None:
        return
    raw_id = (message.text or "").partition(" ")[2].strip()
    if not raw_id.isdigit():
        await send_screen(message, "Открой шаблон из списка.")
        return
    async with SessionFactory() as session:
        template = await get_template(session, message.from_user.id, int(raw_id))
    if template is None:
        await send_screen(message, "Шаблон не найден или нет доступа.")
        return
    await send_screen(message, f"💬 {template.title}\n\n{template.body}", reply_markup=sales_menu_keyboard())
