from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message

from app.bot.keyboards.main import sales_menu_keyboard, template_menu_keyboard, template_items_keyboard
from app.database.session import SessionFactory
from app.services.templates import create_template, delete_template, get_template, list_templates

from app.bot.ui import send_screen

router = Router(name="templates")


class TemplateForm(StatesGroup):
    title = State()
    body = State()
    delete_choice = State()


@router.message(Command("templates"))
@router.message(F.text.in_({"💬 Шаблоны сообщений", "📋 Список шаблонов"}))
async def templates_handler(message: Message) -> None:
    if message.from_user is None:
        return
    async with SessionFactory() as session:
        templates = await list_templates(session, message.from_user.id)
    if not templates:
        await send_screen(message, "Шаблонов пока нет или нет доступа. Создай первый шаблон в разделе шаблонов.", reply_markup=template_menu_keyboard())
        return
    lines = ["💬 Шаблоны сообщений:"]
    lines.extend(f"#{item.id} · {item.title}" for item in templates)
    lines.append("")
    lines.append("")
    await send_screen(message, "\n".join(lines), reply_markup=template_items_keyboard([(item.id, item.title) for item in templates]))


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


@router.message(F.text == "➕ Создать шаблон")
async def start_template_create(message: Message, state: FSMContext) -> None:
    await state.set_state(TemplateForm.title)
    await send_screen(message, "Введи короткое название шаблона.", reply_markup=template_menu_keyboard())


@router.message(TemplateForm.title)
async def template_title_input(message: Message, state: FSMContext) -> None:
    title = (message.text or "").strip()
    if not title:
        await send_screen(message, "Название не должно быть пустым. Введи название ещё раз.")
        return
    await state.update_data(template_title=title)
    await state.set_state(TemplateForm.body)
    await send_screen(message, "Теперь отправь полный текст шаблона.")


@router.message(TemplateForm.body)
async def template_body_input(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    body = (message.text or "").strip()
    data = await state.get_data()
    try:
        async with SessionFactory() as session:
            template = await create_template(session, message.from_user.id, data.get("template_title", ""), body)
    except (ValueError, PermissionError) as exc:
        await state.clear()
        await send_screen(message, str(exc), reply_markup=template_menu_keyboard())
        return
    await state.clear()
    await send_screen(message, f"✅ Шаблон «{template.title}» сохранён.", reply_markup=template_menu_keyboard())


@router.message(F.text == "🗑 Удалить шаблон")
async def start_template_delete(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    async with SessionFactory() as session:
        items = await list_templates(session, message.from_user.id)
    if not items:
        await send_screen(message, "Нет шаблонов для удаления.", reply_markup=template_menu_keyboard())
        return
    await state.set_state(TemplateForm.delete_choice)
    await send_screen(message, "Выбери шаблон для удаления:", reply_markup=template_items_keyboard([(item.id, item.title) for item in items], "delete"))


@router.message(TemplateForm.delete_choice, F.text.startswith("🗑 "))
async def delete_template_button(message: Message, state: FSMContext) -> None:
    import re
    if message.from_user is None:
        return
    match = re.search(r"#(\d+)$", message.text or "")
    if not match:
        await send_screen(message, "Не удалось определить шаблон. Выбери его из списка.")
        return
    try:
        async with SessionFactory() as session:
            deleted = await delete_template(session, message.from_user.id, int(match.group(1)))
    except PermissionError as exc:
        await state.clear()
        await send_screen(message, str(exc), reply_markup=template_menu_keyboard())
        return
    await state.clear()
    await send_screen(message, "Шаблон удалён." if deleted else "Шаблон не найден или нет доступа.", reply_markup=template_menu_keyboard())


@router.message(F.text == "⬅️ К шаблонам")
async def back_to_templates(message: Message, state: FSMContext) -> None:
    await state.clear()
    await send_screen(message, "💬 Шаблоны сообщений", reply_markup=template_menu_keyboard())


@router.message(F.text.startswith("📄 "))
async def open_template_button(message: Message) -> None:
    import re
    if message.from_user is None:
        return
    match = re.search(r"#(\d+)$", message.text or "")
    if not match:
        await send_screen(message, "Не удалось определить шаблон.", reply_markup=template_menu_keyboard())
        return
    async with SessionFactory() as session:
        template = await get_template(session, message.from_user.id, int(match.group(1)))
    if template is None:
        await send_screen(message, "Шаблон не найден или нет доступа.", reply_markup=template_menu_keyboard())
        return
    await send_screen(message, f"💬 {template.title}\n\n{template.body}", reply_markup=template_menu_keyboard())
