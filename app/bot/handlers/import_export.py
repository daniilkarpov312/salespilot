import csv
from io import BytesIO, StringIO

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import BufferedInputFile, Message
from sqlalchemy import select

from app.bot.keyboards.main import more_menu_keyboard
from app.database.models import Client
from app.database.session import SessionFactory
from app.services.accounts import get_active_membership
from app.services.import_export import build_clients_xlsx, import_clients, parse_client_file, safe_csv_cell
from app.services.permissions import has_permission

from app.bot.ui import send_screen

router = Router(name="import_export")


class ImportState(StatesGroup):
    confirm = State()


@router.message(Command("import"))
@router.message(F.text == "📥 Импорт")
async def import_help_handler(message: Message) -> None:
    await send_screen(message, "Для импорта отправь сюда файл .xlsx или .csv (до 5 МБ). Перед загрузкой будет предпросмотр.", reply_markup=more_menu_keyboard())


@router.message(F.document)
async def import_document_handler(message: Message, state: FSMContext) -> None:
    if message.from_user is None or message.document is None:
        return
    await state.clear()
    async with SessionFactory() as session:
        context = await get_active_membership(session, message.from_user.id)
        if context is None:
            await send_screen(message, "Сначала открой SalesPilot кнопкой «Начать».")
            return
        if not has_permission(context[1], "clients.import"):
            await send_screen(message, "У твоей роли нет права импортировать клиентскую базу.")
            return
    document = message.document
    filename = document.file_name or ""
    if not filename.lower().endswith((".xlsx", ".csv")):
        await send_screen(message, "Пришли файл .xlsx или .csv. Максимальный размер — 5 МБ.")
        return
    if document.file_size and document.file_size > 5 * 1024 * 1024:
        await send_screen(message, "Файл больше 5 МБ. Уменьши его и попробуй снова.")
        return
    buffer = BytesIO()
    try:
        await message.bot.download(document.file_id, destination=buffer)
        rows = parse_client_file(filename, buffer.getvalue())
    except ValueError as exc:
        await send_screen(message, str(exc))
        return
    except Exception:
        await send_screen(message, "Не удалось загрузить файл. Попробуй ещё раз.")
        return
    await state.update_data(import_rows=rows)
    await state.set_state(ImportState.confirm)
    lines = [f"📥 Найдено записей: {len(rows)}", "Предварительный просмотр:"]
    lines.extend(f"• {item['name']} · {item.get('phone') or 'без телефона'}" for item in rows[:5])
    lines.append("\nПодтвердить импорт? Ответь «Да» или «Нет».")
    await send_screen(message, "\n".join(lines))


@router.message(ImportState.confirm, F.text.casefold().in_({"да", "yes", "подтвердить"}))
async def confirm_import_handler(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    data = await state.get_data()
    rows = data.get("import_rows", [])
    try:
        async with SessionFactory() as session:
            imported, skipped = await import_clients(session, message.from_user.id, rows)
    except (ValueError, PermissionError) as exc:
        await state.clear()
        await send_screen(message, str(exc))
        return
    await state.clear()
    await send_screen(message, f"✅ Импорт завершён. Добавлено: {imported}. Пропущено дубликатов: {skipped}.")


@router.message(ImportState.confirm, F.text.casefold().in_({"нет", "no", "отмена"}))
async def cancel_import_handler(message: Message, state: FSMContext) -> None:
    await state.clear()
    await send_screen(message, "Импорт отменён.")


@router.message(Command("export"))
@router.message(F.text.in_({"⬇️ Экспорт клиентов", "📤 Экспорт", "📤 Экспорт CSV"}))
async def export_clients_handler(message: Message) -> None:
    if message.from_user is None:
        return
    async with SessionFactory() as session:
        context = await get_active_membership(session, message.from_user.id)
        if context is None:
            await send_screen(message, "Сначала открой главное меню.")
            return
        user, membership, organization = context
        if not has_permission(membership, "clients.export"):
            await send_screen(message, "У тебя нет права экспортировать клиентскую базу.")
            return
        query = select(Client).where(
            Client.organization_id == organization.id,
            Client.is_archived.is_(False),
        )
        if not has_permission(membership, "clients.view_all"):
            query = query.where(Client.owner_user_id == user.id)
        result = await session.execute(query.order_by(Client.id))
        clients = list(result.scalars().all())
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "ID", "Тип", "Имя / Компания", "Телефон", "Email", "Контактное лицо",
        "ИНН", "Адрес", "Сфера", "Источник", "Город", "Комментарий",
    ])
    for client in clients:
        writer.writerow([
            client.id, client.client_type,
            *(safe_csv_cell(value) for value in (
                client.name, client.phone or "", client.email or "",
                client.contact_name or "", client.tax_id or "", client.address or "",
                client.industry or "", client.source or "", client.city or "", client.comment or "",
            )),
        ])
    file = BufferedInputFile(output.getvalue().encode("utf-8-sig"), filename="salespilot_clients.csv")
    await message.answer_document(file, caption=f"Экспортировано клиентов: {len(clients)}")

@router.message(F.text == "📄 Экспорт XLSX")
async def export_clients_xlsx_handler(message: Message) -> None:
    if message.from_user is None:
        return
    async with SessionFactory() as session:
        context = await get_active_membership(session, message.from_user.id)
        if context is None:
            await send_screen(message, "Сначала открой главное меню.")
            return
        user, membership, organization = context
        if not has_permission(membership, "clients.export"):
            await send_screen(message, "У тебя нет права экспортировать клиентскую базу.")
            return
        query = select(Client).where(
            Client.organization_id == organization.id,
            Client.is_archived.is_(False),
        )
        if not has_permission(membership, "clients.view_all"):
            query = query.where(Client.owner_user_id == user.id)
        result = await session.execute(query.order_by(Client.id))
        clients = list(result.scalars().all())
    file = BufferedInputFile(
        build_clients_xlsx(clients),
        filename="salespilot_clients.xlsx",
    )
    await message.answer_document(file, caption=f"Экспортировано клиентов: {len(clients)}")
