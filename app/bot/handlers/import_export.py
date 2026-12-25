import csv
from io import BytesIO, StringIO

from aiogram import F, Router

from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import BufferedInputFile, Message

from app.bot.keyboards.main import (
    import_confirm_keyboard, import_mapping_keyboard, import_menu_keyboard,
    import_profiles_keyboard, more_menu_keyboard,
)
from app.database.session import SessionFactory
from app.services.accounts import get_active_membership
from app.services.import_export import (
    build_clients_xlsx, get_client_file_headers, import_clients, list_exportable_clients,
    parse_client_file, parse_field_mapping, safe_csv_cell,
    list_import_mapping_profiles, find_matching_import_mapping_profile,
    save_import_mapping_profile, delete_import_mapping_profile,
)
from app.services.permissions import has_permission

from app.bot.ui import send_screen

router = Router(name="import_export")


class ImportState(StatesGroup):
    mapping = State()
    confirm = State()
    profile_name = State()


@router.message(F.text == "📥 Импорт")
async def import_help_handler(message: Message) -> None:
    await send_screen(message, "Для импорта отправь сюда файл .xlsx или .csv (до 5 МБ). Перед загрузкой будет предпросмотр. Сопоставления можно сохранить как общие профили организации.", reply_markup=import_menu_keyboard())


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
        if "Не найден обязательный столбец" in str(exc):
            try:
                headers = get_client_file_headers(filename, buffer.getvalue())
            except ValueError as header_error:
                await send_screen(message, str(header_error))
                return
            async with SessionFactory() as session:
                profile = await find_matching_import_mapping_profile(session, message.from_user.id, headers)
            if profile is not None:
                try:
                    rows = parse_client_file(filename, buffer.getvalue(), profile.mapping)
                except ValueError:
                    profile = None
                else:
                    await state.update_data(
                        import_file_id=document.file_id, import_filename=filename,
                        import_headers=headers, import_mapping=profile.mapping,
                        import_profile_id=profile.id,
                    )
                    await _show_import_preview(message, state, rows)
                    return
            await state.update_data(
                import_file_id=document.file_id, import_filename=filename,
                import_headers=headers, import_mapping=None, import_profile_id=None,
            )
            await state.set_state(ImportState.mapping)
            visible_headers = [header[:100] for header in headers[:30] if header]
            header_list = "\n".join(f"• {header}" for header in visible_headers)
            if len(headers) > 30:
                header_list += "\n• … и другие столбцы"
            await send_screen(
                message,
                "Не удалось автоматически определить столбец с именем. "
                "Сопоставь поля с заголовками файла. Формат: name=ФИО; phone=Мобильный; email=Почта. "
                "Обязательно укажи name=... (или company=...).\n\n"
                f"Заголовки файла:\n{header_list}",
                reply_markup=import_mapping_keyboard(),
            )
            return
        await send_screen(message, str(exc))
        return
    except Exception:
        await send_screen(message, "Не удалось загрузить файл. Попробуй ещё раз.")
        return
    try:
        headers = get_client_file_headers(filename, buffer.getvalue())
    except ValueError as exc:
        await send_screen(message, str(exc))
        return
    await state.update_data(
        import_file_id=document.file_id, import_filename=filename,
        import_headers=headers, import_mapping=None, import_profile_id=None,
    )
    await _show_import_preview(message, state, rows)


async def _show_import_preview(message: Message, state: FSMContext, rows: list[dict[str, str]]) -> None:
    await state.update_data(import_rows=rows)
    await state.set_state(ImportState.confirm)
    lines = [f"📥 Найдено записей: {len(rows)}", "Предварительный просмотр:"]
    lines.extend(f"• {item['name']} · {item.get('phone') or 'без телефона'}" for item in rows[:5])
    lines.append("\nПроверь данные и подтверди импорт кнопкой ниже.")
    data = await state.get_data()
    can_save_mapping = bool(data.get("import_mapping")) and not data.get("import_profile_id")
    if can_save_mapping and message.from_user is not None:
        async with SessionFactory() as session:
            context = await get_active_membership(session, message.from_user.id)
            can_save_mapping = bool(context and context[1].role in {"owner", "admin"})
    if data.get("import_profile_saved_name"):
        lines.append(f"Профиль «{data['import_profile_saved_name']}» сохранён для этой организации.")
    await send_screen(
        message, "\n".join(lines),
        reply_markup=import_confirm_keyboard(save_mapping=can_save_mapping),
    )


@router.message(ImportState.confirm, F.text == "🗂 Сопоставить поля")
async def start_import_mapping_handler(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    headers = data.get("import_headers", [])
    visible_headers = [header[:60] for header in headers[:30] if header]
    header_list = "\n".join(f"• {header}" for header in visible_headers)
    if len(headers) > 30:
        header_list += "\n• … и другие столбцы"
    await state.set_state(ImportState.mapping)
    await send_screen(
        message,
        "Сопоставь поля с заголовками файла. Формат: name=ФИО; phone=Мобильный; email=Почта. "
        "Обязательно укажи name=... (или company=...).\n\n"
        f"Заголовки файла:\n{header_list}",
        reply_markup=import_mapping_keyboard(),
    )


@router.message(ImportState.mapping, F.text == "❌ Отмена")
async def cancel_import_mapping_handler(message: Message, state: FSMContext) -> None:
    await state.clear()
    await send_screen(message, "Импорт отменён.", reply_markup=more_menu_keyboard())


@router.message(ImportState.mapping)
async def import_mapping_handler(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    data = await state.get_data()
    try:
        mapping = parse_field_mapping(
            message.text or "",
            data.get("import_headers", []),
        )
        buffer = BytesIO()
        await message.bot.download(data["import_file_id"], destination=buffer)
        rows = parse_client_file(
            data["import_filename"],
            buffer.getvalue(),
            mapping,
        )
    except (ValueError, KeyError) as exc:
        await send_screen(message, f"{exc}\nПопробуй ещё раз или нажми «❌ Отмена».")
        return
    except Exception:
        await state.clear()
        await send_screen(message, "Не удалось повторно загрузить файл. Пришли его ещё раз.", reply_markup=more_menu_keyboard())
        return
    await state.update_data(import_mapping=mapping, import_profile_id=None)
    await _show_import_preview(message, state, rows)


@router.message(ImportState.confirm, F.text == "💾 Сохранить профиль")
async def start_save_import_profile_handler(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    if not data.get("import_mapping"):
        await send_screen(message, "Сначала выполни ручное сопоставление полей.")
        return
    await state.set_state(ImportState.profile_name)
    await send_screen(message, "Введи название профиля (2–80 символов).", reply_markup=import_mapping_keyboard())


@router.message(ImportState.profile_name, F.text == "❌ Отмена")
async def cancel_save_import_profile_handler(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    await state.set_state(ImportState.confirm)
    await _show_import_preview(message, state, data.get("import_rows", []))


@router.message(ImportState.profile_name)
async def save_import_profile_name_handler(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    data = await state.get_data()
    try:
        async with SessionFactory() as session:
            profile = await save_import_mapping_profile(
                session, message.from_user.id, message.text or "", data.get("import_mapping") or {}
            )
    except (ValueError, PermissionError) as exc:
        await state.set_state(ImportState.confirm)
        await send_screen(message, f"{exc} Попробуй другое название или нажми «❌ Отмена».", reply_markup=import_mapping_keyboard())
        return
    await state.update_data(import_profile_id=profile.id, import_profile_saved_name=profile.name)
    await state.set_state(ImportState.confirm)
    await _show_import_preview(message, state, data.get("import_rows", []))


@router.message(F.text == "📚 Профили импорта")
async def import_profiles_handler(message: Message) -> None:
    if message.from_user is None:
        return
    try:
        async with SessionFactory() as session:
            profiles = await list_import_mapping_profiles(session, message.from_user.id)
            context = await get_active_membership(session, message.from_user.id)
            can_manage = bool(context and context[1].role in {"owner", "admin"})
    except (ValueError, PermissionError) as exc:
        await send_screen(message, str(exc), reply_markup=import_menu_keyboard())
        return
    if not profiles:
        await send_screen(message, "В этой организации пока нет сохранённых профилей. Сопоставь столбцы при первой загрузке и сохрани профиль.", reply_markup=import_menu_keyboard())
        return
    lines = ["📚 Общие профили активной организации:"]
    lines.extend(f"• {p.name} — поля: {', '.join(p.mapping.keys())}" for p in profiles)
    lines.append("Профили автоматически применяются, когда заголовки файла совпадают с сохранёнными.")
    if can_manage:
        lines.append("Удалить профиль можно кнопкой ниже.")
    await send_screen(message, "\n".join(lines), reply_markup=import_profiles_keyboard([(p.id, p.name) for p in profiles], can_manage))


@router.message(F.text.startswith("🗑 Удалить профиль · #"))
async def delete_import_profile_handler(message: Message) -> None:
    if message.from_user is None:
        return
    import re
    match = re.match(r"🗑 Удалить профиль · #(\d+)", message.text or "")
    if not match:
        await send_screen(message, "Не удалось определить профиль.")
        return
    try:
        async with SessionFactory() as session:
            await delete_import_mapping_profile(session, message.from_user.id, int(match.group(1)))
            profiles = await list_import_mapping_profiles(session, message.from_user.id)
            context = await get_active_membership(session, message.from_user.id)
            can_manage = bool(context and context[1].role in {"owner", "admin"})
    except (ValueError, PermissionError) as exc:
        await send_screen(message, str(exc), reply_markup=import_menu_keyboard())
        return
    lines = ["Профиль удалён."]
    lines.extend(f"• {p.name} — поля: {', '.join(p.mapping.keys())}" for p in profiles)
    await send_screen(message, "\n".join(lines), reply_markup=import_profiles_keyboard([(p.id, p.name) for p in profiles], can_manage))


@router.message(F.text == "⬅️ К импорту")
async def back_to_import_handler(message: Message) -> None:
    await send_screen(message, "Раздел импорта клиентской базы.", reply_markup=import_menu_keyboard())


@router.message(F.text == "⬅️ К дополнительным функциям")
async def back_to_more_from_import_handler(message: Message) -> None:
    await send_screen(message, "Дополнительные функции SalesPilot.", reply_markup=more_menu_keyboard())


@router.message(ImportState.confirm, F.text == "✅ Подтвердить импорт")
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
        await send_screen(message, str(exc), reply_markup=more_menu_keyboard())
        return
    await state.clear()
    await send_screen(message, f"✅ Импорт завершён. Добавлено: {imported}. Пропущено дубликатов: {skipped}.", reply_markup=more_menu_keyboard())


@router.message(ImportState.confirm, F.text == "❌ Отмена")
async def cancel_import_handler(message: Message, state: FSMContext) -> None:
    await state.clear()
    await send_screen(message, "Импорт отменён.", reply_markup=more_menu_keyboard())


@router.message(F.text.in_({"⬇️ Экспорт клиентов", "📤 Экспорт", "📤 Экспорт CSV"}))
async def export_clients_handler(message: Message) -> None:
    if message.from_user is None:
        return
    try:
        async with SessionFactory() as session:
            clients = await list_exportable_clients(session, message.from_user.id)
    except (PermissionError, ValueError) as exc:
        await send_screen(message, str(exc))
        return
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "ID", "Тип", "Имя / Компания", "Компания", "Телефон", "Email", "Контактное лицо",
        "ИНН", "Адрес", "Сфера", "Источник", "Город", "Комментарий",
    ])
    for client in clients:
        writer.writerow([
            client.id, client.client_type,
            *(safe_csv_cell(value) for value in (
                client.name, client.company_name or "", client.phone or "", client.email or "",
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
    try:
        async with SessionFactory() as session:
            clients = await list_exportable_clients(session, message.from_user.id)
    except (PermissionError, ValueError) as exc:
        await send_screen(message, str(exc))
        return
    file = BufferedInputFile(
        build_clients_xlsx(clients),
        filename="salespilot_clients.xlsx",
    )
    await message.answer_document(file, caption=f"Экспортировано клиентов: {len(clients)}")
