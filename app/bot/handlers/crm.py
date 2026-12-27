from aiogram import F, Router

from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from sqlalchemy import select
from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.bot.keyboards.main import clients_menu_keyboard, main_menu_keyboard, more_menu_keyboard, client_filter_fields_keyboard
from app.database.models import Client, Task
from app.database.session import SessionFactory
from app.services.accounts import get_active_membership
from app.services.analytics import get_dashboard_stats
from app.services.clients import (
    add_client, add_client_note, get_client, set_client_followup, list_archived_clients, list_client_activity, list_client_notes,
    list_clients, set_client_archived, transfer_client, update_client_field,
)
from app.services.permissions import has_permission
from app.services.tasks import create_task, list_client_tasks

from app.bot.ui import send_screen

router = Router(name="crm")


class ClientForm(StatesGroup):
    name = State()
    phone = State()


class NotesLookup(StatesGroup):
    client_id = State()


class ClientSearchForm(StatesGroup):
    query = State()


class ClientFilterForm(StatesGroup):
    field = State()
    value = State()


class CompanyForm(StatesGroup):
    details = State()


class ClientEditForm(StatesGroup):
    value = State()


class ClientNoteForm(StatesGroup):
    value = State()


class ClientFollowupForm(StatesGroup):
    value = State()


class ClientTaskForm(StatesGroup):
    title = State()


@router.message(F.text.in_({"➕ Добавить", "➕ Добавить клиента"}))
async def add_client_start(message: Message, state: FSMContext) -> None:
    await state.set_state(ClientForm.name)
    await send_screen(message, "Как зовут клиента? Для добавления компании вернись в раздел клиентов и выбери «Добавить компанию». ", reply_markup=clients_menu_keyboard())


@router.message(F.text == "🏢 Добавить компанию")
async def add_company_handler(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    if (message.text or "").strip() == "🏢 Добавить компанию":
        await state.set_state(CompanyForm.details)
        await send_screen(message, "Введи данные через | в формате:\nНазвание | Телефон | Контактное лицо | ИНН | Email | Адрес | Сфера\nОбязательное поле — название.", reply_markup=clients_menu_keyboard())
        return
    parts = [part.strip() for part in (message.text or "").partition(" ")[2].split("|")]
    if len(parts) < 1 or len(parts[0]) < 2:
        await send_screen(message, 
            "Проверь данные: название, телефон, контактное лицо, ИНН, email, адрес и сферу укажи через |."
        )
        return
    values = (parts + [""] * 7)[:7]
    try:
        async with SessionFactory() as session:
            client = await add_client(
                session,
                message.from_user.id,
                values[0],
                values[1] or None,
                client_type="company",
                company_name=values[0],
                contact_name=values[2] or None,
                tax_id=values[3] or None,
                email=values[4] or None,
                address=values[5] or None,
                industry=values[6] or None,
            )
    except (ValueError, PermissionError) as exc:
        await send_screen(message, str(exc))
        return
    await send_screen(message, f"🏢 Компания добавлена: #{client.id} · {client.name}")


@router.message(CompanyForm.details, F.text != "/cancel")
async def add_company_details(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    parts = [part.strip() for part in (message.text or "").split("|")]
    if not parts or len(parts[0]) < 2:
        await send_screen(message, "Укажи название компании и остальные поля через |. Попробуй ещё раз.")
        return
    values = (parts + [""] * 7)[:7]
    try:
        async with SessionFactory() as session:
            client = await add_client(
                session,
                message.from_user.id,
                values[0],
                values[1] or None,
                client_type="company",
                company_name=values[0],
                contact_name=values[2] or None,
                tax_id=values[3] or None,
                email=values[4] or None,
                address=values[5] or None,
                industry=values[6] or None,
            )
    except (ValueError, PermissionError) as exc:
        await state.clear()
        await send_screen(message, str(exc))
        return
    await state.clear()
    await send_screen(message, f"🏢 Компания добавлена: #{client.id} · {client.name}", reply_markup=clients_menu_keyboard())


@router.message(ClientForm.name, F.text != "/cancel")
async def add_client_name(message: Message, state: FSMContext) -> None:
    name = (message.text or "").strip()
    if len(name) < 2 or len(name) > 200:
        await send_screen(message, "Имя или название должно содержать от 2 до 200 символов. Попробуй ещё раз.")
        return
    await state.update_data(name=name)
    await state.set_state(ClientForm.phone)
    await send_screen(message, "Укажи телефон или отправь «—», если телефона пока нет.")


@router.message(ClientForm.phone, F.text != "/cancel")
async def add_client_phone(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    phone = (message.text or "").strip()
    if phone == "—":
        phone = ""
    if len(phone) > 40:
        await send_screen(message, "Телефон слишком длинный. Введи номер ещё раз.")
        return
    data = await state.get_data()
    try:
        async with SessionFactory() as session:
            client = await add_client(session, message.from_user.id, data["name"], phone or None)
    except (ValueError, PermissionError) as exc:
        await state.clear()
        await send_screen(message, str(exc))
        return
    await state.clear()
    await send_screen(message, 
        f"✅ Клиент добавлен\n\n#{client.id} · {client.name}"
        + (f"\nТелефон: {client.phone}" if client.phone else ""),
        reply_markup=main_menu_keyboard(),
    )


@router.message(F.text.in_({"👥 Клиенты", "📋 Список клиентов"}))
async def clients_handler(message: Message) -> None:
    if message.from_user is None:
        return
    async with SessionFactory() as session:
        clients = await list_clients(session, message.from_user.id)
    if not clients:
        await send_screen(message, "Пока клиентов нет. Нажми «➕ Добавить клиента», чтобы создать первого.", reply_markup=clients_menu_keyboard())
        return
    lines = ["👥 Последние клиенты:"]
    lines.extend(
        f"• #{client.id} {client.name}" +
        (f" — {client.phone}" if client.phone else "") +
        (" · Компания" if client.client_type == "company" else "")
        for client in clients
    )
    await send_screen(message, 
        "\n".join(lines),
        reply_markup=_client_list_keyboard(clients),
    )


async def client_detail_handler(message: Message) -> None:
    if message.from_user is None:
        return
    raw_id = (message.text or "").partition(" ")[2].strip()
    if not raw_id.isdigit():
        await send_screen(message, "Открой карточку через список клиентов.")
        return
    async with SessionFactory() as session:
        client = await get_client(session, message.from_user.id, int(raw_id))
    if client is None:
        await send_screen(message, "Клиент не найден или нет доступа.")
        return
    await send_screen(
        message,
        await _client_card_text_for_user(message.from_user.id, client),
        reply_markup=await _client_card_keyboard_for_user(message.from_user.id, client, client.is_archived),
    )



def _normalize_client_edit_value(field: str, value: str) -> str:
    clean_value = value.strip()
    if clean_value == "—":
        clean_value = ""
    if not clean_value and field in {"name", "status"}:
        raise ValueError("Это поле нельзя очистить. Введи непустое значение.")
    return clean_value


async def _user_timezone_name(telegram_id: int) -> str:
    async with SessionFactory() as session:
        context = await get_active_membership(session, telegram_id)
    return context[0].timezone if context else "UTC"


def _client_card_text(
    client: Client, timezone_name: str = "UTC", tasks: list[Task] | None = None
) -> str:
    next_contact = "не запланирован"
    if client.next_contact_at:
        try:
            next_contact = client.next_contact_at.astimezone(ZoneInfo(timezone_name)).strftime("%d.%m.%Y %H:%M")
        except ZoneInfoNotFoundError:
            next_contact = client.next_contact_at.strftime("%d.%m.%Y %H:%M UTC")
    is_company = client.client_type == "company"
    heading = "🏢 Карточка компании" if is_company else "👤 Карточка клиента"
    name_label = "Название" if is_company else "Имя"
    type_label = "Компания (B2B)" if is_company else "Физическое лицо (B2C)"
    task_lines = []
    for task in tasks or []:
        due = "без срока"
        if task.due_at:
            due_value = task.due_at
            if due_value.tzinfo is None:
                due_value = due_value.replace(tzinfo=timezone.utc)
            try:
                due = due_value.astimezone(ZoneInfo(timezone_name)).strftime("%d.%m %H:%M")
            except ZoneInfoNotFoundError:
                due = due_value.strftime("%d.%m %H:%M UTC")
        task_lines.append(f"• #{task.id} · {task.title} · {due}")
    tasks_section = (
        "\n\n📌 Активные задачи:\n" + "\n".join(task_lines)
        if task_lines else ""
    )
    return (
        f"{heading} #{client.id}\n"
        f"Тип: {type_label}\n{name_label}: {client.name}\n"
        f"Телефон: {client.phone or 'не указан'}\n"
        f"Email: {client.email or 'не указан'}\nКомпания: {client.company_name or '—'}\n"
        f"Контактное лицо: {client.contact_name or '—'}\nИНН: {client.tax_id or '—'}\n"
        f"Адрес: {client.address or '—'}\nСфера: {client.industry or '—'}\n"
        f"Источник: {client.source or '—'}\nГород: {client.city or '—'}\n"
        f"Комментарий: {client.comment or '—'}\nСтатус: {client.status}\n"
        f"Следующий контакт: {next_contact} ({timezone_name})"
        f"{tasks_section}"
    )


async def _client_card_text_for_user(telegram_id: int, client: Client) -> str:
    async with SessionFactory() as session:
        context = await get_active_membership(session, telegram_id)
        tasks = await list_client_tasks(session, telegram_id, client.id)
    timezone_name = context[0].timezone if context else "UTC"
    return _client_card_text(client, timezone_name, tasks)


def _client_list_keyboard(clients: list[Client]) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(
            text=f"#{client.id} · {client.name[:45]}",
            callback_data=f"client:open:{client.id}",
        )]
        for client in clients
    ]
    rows.append([InlineKeyboardButton(text="➕ Добавить клиента", callback_data="client:add:0")])
    rows.append([InlineKeyboardButton(text="⬅️ Главное меню", callback_data="client:home:0")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _client_return_keyboard(client_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="⬅️ К карточке клиента", callback_data=f"client:open:{client_id}")
    ]])


def _client_card_keyboard(
    client_id: int,
    archived: bool = False,
    can_edit: bool = True,
    can_note: bool = True,
    can_archive: bool = True,
    can_followup: bool = True,
    can_create_task: bool = True,
) -> InlineKeyboardMarkup:
    rows = []
    if can_edit and not archived:
        rows.append([InlineKeyboardButton(text="✏️ Редактировать", callback_data=f"client:edit:{client_id}")])
    if can_note and not archived:
        rows.append([InlineKeyboardButton(text="📝 Добавить заметку", callback_data=f"client:note:{client_id}")])
    rows.extend([
        [InlineKeyboardButton(text="📚 История", callback_data=f"client:history:{client_id}")],
        [InlineKeyboardButton(text="📒 Заметки", callback_data=f"client:notes:{client_id}")],
    ])
    if can_archive:
        rows.append([InlineKeyboardButton(
            text="↩️ Восстановить из архива" if archived else "🗂 В архив",
            callback_data=f"client:{'restore' if archived else 'archive'}:{client_id}",
        )])
    if can_followup and can_edit and not archived:
        rows.append([InlineKeyboardButton(text="📅 Запланировать контакт", callback_data=f"client:followup:{client_id}")])
    if can_create_task and not archived:
        rows.append([InlineKeyboardButton(text="📌 Создать задачу", callback_data=f"client:task:{client_id}")])
    rows.append([InlineKeyboardButton(text="⬅️ К списку клиентов", callback_data="client:back:0")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def _client_card_keyboard_for_user(
    telegram_id: int, client: Client, archived: bool = False
) -> InlineKeyboardMarkup:
    async with SessionFactory() as session:
        context = await get_active_membership(session, telegram_id)
    if context is None:
        return _client_card_keyboard(
            client.id, archived, False, False, False, False, can_create_task=False
        )
    user, membership, _organization = context
    owns_client = client.owner_user_id == user.id
    can_edit = (
        has_permission(membership, "clients.edit_all")
        or (owns_client and has_permission(membership, "clients.edit_own"))
    )
    can_note = (
        has_permission(membership, "clients.note")
        and (owns_client or has_permission(membership, "clients.view_all"))
    )
    can_archive = (
        has_permission(membership, "clients.archive")
        and (owns_client or has_permission(membership, "clients.edit_all"))
    )
    can_create_task = (
        has_permission(membership, "tasks.create")
        and (has_permission(membership, "clients.view_own") or has_permission(membership, "clients.view_all"))
        and (owns_client or has_permission(membership, "clients.view_all"))
    )
    return _client_card_keyboard(
        client.id,
        archived,
        can_edit=can_edit,
        can_note=can_note,
        can_archive=can_archive,
        can_followup=can_edit,
        can_create_task=can_create_task,
    )


def _parse_client_callback(data: str) -> tuple[str, int, str | None] | None:
    """Validate a client-card callback and return action, client ID and optional field."""
    parts = data.split(":")
    if len(parts) not in {3, 4} or parts[0] != "client" or not parts[2].isdigit():
        return None
    action = parts[1]
    if action in {"home", "back", "add"} and len(parts) == 3 and parts[2] == "0":
        return action, 0, None
    if action == "field":
        allowed = {
            "name", "phone", "email", "company_name", "contact_name", "tax_id",
            "address", "industry", "source", "city", "comment", "status",
        }
        if len(parts) != 4 or parts[3] not in allowed:
            return None
        return action, int(parts[2]), parts[3]
    if len(parts) != 3 or action not in {"open", "edit", "note", "notes", "history", "archive", "restore", "followup", "task"}:
        return None
    return action, int(parts[2]), None


@router.callback_query(F.data.startswith("client:"))
async def client_card_actions(callback: CallbackQuery, state: FSMContext) -> None:
    if callback.from_user is None or callback.data is None:
        await callback.answer()
        return
    parsed = _parse_client_callback(callback.data)
    if parsed is None:
        await callback.answer("Некорректное действие или ID.", show_alert=True)
        return
    action, client_id, field = parsed
    if action in {"open", "edit", "field", "note", "notes", "history", "archive", "restore", "task"}:
        await state.clear()
    if action == "add":
        await state.clear()
        await state.set_state(ClientForm.name)
        await callback.answer()
        await send_screen(
            callback.message,
            "Как зовут клиента? Для добавления компании выбери «🏢 Добавить компанию».",
            reply_markup=clients_menu_keyboard(),
        )
        return
    if action == "home":
        await state.clear()
        await callback.answer()
        await send_screen(
            callback.message, "Главное меню SalesPilot",
            reply_markup=main_menu_keyboard(),
        )
        return
    if action == "back":
        await state.clear()
        async with SessionFactory() as session:
            clients = await list_clients(session, callback.from_user.id)
        await callback.answer()
        if not clients:
            await send_screen(
                callback.message, "Пока клиентов нет.",
                reply_markup=clients_menu_keyboard(),
            )
            return
        lines = ["👥 Последние клиенты:"]
        lines.extend(
            f"• #{client.id} {client.name}" + (f" — {client.phone}" if client.phone else "")
            for client in clients
        )
        await send_screen(
            callback.message, "\n".join(lines),
            reply_markup=_client_list_keyboard(clients),
        )
        return
    if action == "restore":
        try:
            async with SessionFactory() as session:
                changed = await set_client_archived(session, callback.from_user.id, client_id, False)
        except (ValueError, PermissionError) as exc:
            await callback.answer(str(exc), show_alert=True)
            return
        await send_screen(callback.message, "Клиент восстановлен." if changed else "Клиент не найден или нет доступа.")
        await callback.answer()
        return
    async with SessionFactory() as session:
        client = await get_client(session, callback.from_user.id, client_id)
    if client is None:
        await callback.answer("Клиент не найден или нет доступа.", show_alert=True)
        return
    if action in {"edit", "field", "followup", "note", "task"}:
        async with SessionFactory() as session:
            context = await get_active_membership(session, callback.from_user.id)
        if context is None:
            await callback.answer("Нет активного рабочего пространства.", show_alert=True)
            return
        user, membership, _organization = context
        owns_client = client.owner_user_id == user.id
        can_edit = (
            has_permission(membership, "clients.edit_all")
            or (owns_client and has_permission(membership, "clients.edit_own"))
        )
        can_note = (
            has_permission(membership, "clients.note")
            and (owns_client or has_permission(membership, "clients.view_all"))
        )
        if action in {"edit", "followup"} and not can_edit:
            await callback.answer("У тебя нет права редактировать эту карточку.", show_alert=True)
            return
        if action == "note" and not can_note:
            await callback.answer("У тебя нет права добавлять заметки к этому клиенту.", show_alert=True)
            return
        can_create_task = (
            has_permission(membership, "tasks.create")
            and (owns_client or has_permission(membership, "clients.view_all"))
        )
        if action == "task" and not can_create_task:
            await callback.answer("Нет права создавать задачу по этому клиенту.", show_alert=True)
            return
    if action == "task":
        await state.update_data(client_id=client_id)
        await state.set_state(ClientTaskForm.title)
        await send_screen(
            callback.message,
            f"Напиши задачу по клиенту «{client.name}». Например: позвонить, подготовить предложение или уточнить решение.",
            reply_markup=_client_return_keyboard(client_id),
        )
        await callback.answer()
        return
    if action == "followup":
        await state.update_data(client_id=client_id)
        await state.set_state(ClientFollowupForm.value)
        await send_screen(callback.message, "Укажи дату и время следующего контакта в формате YYYY-MM-DD HH:MM (по твоему часовому поясу). Чтобы убрать напоминание, отправь «—».", reply_markup=_client_return_keyboard(client_id))
        await callback.answer()
        return
    if action == "open":
        await send_screen(callback.message, 
            await _client_card_text_for_user(callback.from_user.id, client),
            reply_markup=await _client_card_keyboard_for_user(callback.from_user.id, client, client.is_archived),
        )
    elif action == "edit":
        fields = [
            ("Имя", "name"), ("Телефон", "phone"), ("Email", "email"),
            ("Компания", "company_name"), ("Контакт", "contact_name"),
            ("ИНН", "tax_id"), ("Адрес", "address"), ("Сфера", "industry"),
            ("Источник", "source"), ("Город", "city"), ("Комментарий", "comment"),
            ("Статус", "status"),
        ]
        rows = [[InlineKeyboardButton(text=label, callback_data=f"client:field:{client_id}:{field}")]
                for label, field in fields]
        rows.append([InlineKeyboardButton(text="⬅️ К карточке клиента", callback_data=f"client:open:{client_id}")])
        await send_screen(callback.message, "Выбери поле карточки для изменения:", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))
    elif action == "field":
        field_labels = {
            "name": "Имя / название", "phone": "Телефон", "email": "Email",
            "company_name": "Компания", "contact_name": "Контактное лицо",
            "tax_id": "ИНН", "address": "Адрес", "industry": "Сфера",
            "source": "Источник", "city": "Город", "comment": "Комментарий",
            "status": "Статус",
        }
        await state.update_data(client_id=client_id, field=field)
        await state.set_state(ClientEditForm.value)
        await send_screen(callback.message, 
            f"Введи новое значение для поля «{field_labels[field]}».\n"
            "Чтобы очистить необязательное поле, отправь «—». ",
            reply_markup=_client_return_keyboard(client_id),
        )
    elif action == "note":
        await state.update_data(client_id=client_id)
        await state.set_state(ClientNoteForm.value)
        await send_screen(callback.message, "Отправь текст заметки.", reply_markup=_client_return_keyboard(client_id))
    elif action == "notes":
        async with SessionFactory() as session:
            notes = await list_client_notes(session, callback.from_user.id, client_id)
        if not notes:
            await send_screen(callback.message, "У этого клиента пока нет заметок.", reply_markup=_client_return_keyboard(client_id))
        else:
            lines = ["📒 Заметки клиента:"]
            lines.extend(
                f"• {item.created_at:%d.%m.%Y %H:%M}\n{item.details}"
                for item in notes
            )
            await send_screen(callback.message, "\n\n".join(lines), reply_markup=_client_return_keyboard(client_id))
    elif action == "history":
        async with SessionFactory() as session:
            events = await list_client_activity(session, callback.from_user.id, client_id)
        if not events:
            await send_screen(callback.message, "История действий пока пуста.", reply_markup=_client_return_keyboard(client_id))
        else:
            labels = {
                "client.created": "Клиент создан",
                "client.updated": "Изменение карточки",
                "client.note": "Заметка",
                "client.archived": "Перемещение в архив",
                "client.restored": "Восстановление из архива",
                "client.transferred": "Передача клиента",
                "client.reassigned_after_member_removal": "Переназначение после отключения сотрудника",
                "deal.reassigned_after_member_removal": "Переназначение сделки после отключения сотрудника",
                "task.reassigned_after_member_removal": "Переназначение задачи после отключения сотрудника",
            }
            lines = ["📚 История клиента:"]
            lines.extend(
                f"• {item.created_at:%d.%m.%Y %H:%M} — {labels.get(item.action, item.action)}: {item.details or '—'}"
                for item in events
            )
            await send_screen(callback.message, "\n".join(lines), reply_markup=_client_return_keyboard(client_id))
    elif action == "archive":
        try:
            async with SessionFactory() as session:
                changed = await set_client_archived(session, callback.from_user.id, client_id, True)
        except (ValueError, PermissionError) as exc:
            await callback.answer(str(exc), show_alert=True)
            return
        if changed:
            await send_screen(callback.message, "Клиент перемещён в архив. Восстановить его можно в разделе «Архив клиентов».")
        else:
            await callback.answer("Не удалось изменить архив.", show_alert=True)
    await callback.answer()


@router.message(ClientEditForm.value, F.text != "/cancel")
async def client_edit_value_handler(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    data = await state.get_data()
    try:
        value = _normalize_client_edit_value(data["field"], message.text or "")
    except ValueError as exc:
        await send_screen(message, str(exc))
        return
    try:
        async with SessionFactory() as session:
            changed = await update_client_field(session, message.from_user.id, int(data["client_id"]), data["field"], value)
    except (ValueError, PermissionError) as exc:
        await state.clear()
        await send_screen(message, str(exc))
        return
    client_id = int(data["client_id"])
    await state.clear()
    if not changed:
        await send_screen(message, "Клиент не найден или нет доступа.")
        return
    async with SessionFactory() as session:
        client = await get_client(session, message.from_user.id, client_id)
    if client:
        await send_screen(
            message,
            "✅ Данные обновлены.\n\n" + await _client_card_text_for_user(message.from_user.id, client),
            reply_markup=await _client_card_keyboard_for_user(message.from_user.id, client, client.is_archived),
        )


@router.message(ClientNoteForm.value, F.text != "/cancel")
async def client_note_value_handler(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    data = await state.get_data()
    try:
        async with SessionFactory() as session:
            saved = await add_client_note(session, message.from_user.id, int(data["client_id"]), message.text or "")
    except (ValueError, PermissionError) as exc:
        await state.clear()
        await send_screen(message, str(exc))
        return
    client_id = int(data["client_id"])
    await state.clear()
    if not saved:
        await send_screen(message, "Клиент не найден или нет доступа.")
        return
    async with SessionFactory() as session:
        client = await get_client(session, message.from_user.id, client_id)
    if client is not None:
        await send_screen(message, 
            f"📝 Заметка сохранена для клиента #{client_id}.",
            reply_markup=await _client_card_keyboard_for_user(message.from_user.id, client, client.is_archived),
        )


async def edit_client_handler(message: Message) -> None:
    if message.from_user is None:
        return
    parts = [part.strip() for part in (message.text or "").partition(" ")[2].split("|", 2)]
    if len(parts) != 3 or not parts[0].isdigit():
        await send_screen(message, 
            "Проверь номер клиента, название поля и новое значение.\n"
            "Поля: name, phone, email, company_name, contact_name, tax_id, address, industry, source, city, comment, status"
        )
        return
    try:
        async with SessionFactory() as session:
            changed = await update_client_field(session, message.from_user.id, int(parts[0]), parts[1], parts[2])
    except (ValueError, PermissionError) as exc:
        await send_screen(message, str(exc))
        return
    await send_screen(message, "✅ Карточка обновлена." if changed else "Клиент не найден или нет доступа.")


async def add_note_handler(message: Message) -> None:
    if message.from_user is None:
        return
    raw = (message.text or "").partition(" ")[2]
    parts = raw.split("|", 1)
    if len(parts) != 2 or not parts[0].strip().isdigit():
        await send_screen(message, "Открой карточку клиента и выбери добавление заметки.")
        return
    try:
        async with SessionFactory() as session:
            saved = await add_client_note(session, message.from_user.id, int(parts[0]), parts[1])
    except (ValueError, PermissionError) as exc:
        await send_screen(message, str(exc))
        return
    await send_screen(message, "📝 Заметка сохранена." if saved else "Клиент не найден или нет доступа.")


@router.message(F.text == "📝 Заметки")
async def list_notes_handler(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    raw_id = (message.text or "").partition(" ")[2].strip()
    if not raw_id.isdigit():
        await state.set_state(NotesLookup.client_id)
        await send_screen(message, "Введи номер клиента, чтобы открыть его историю заметок.", reply_markup=clients_menu_keyboard())
        return
    async with SessionFactory() as session:
        notes = await list_client_notes(session, message.from_user.id, int(raw_id))
    if not notes:
        await send_screen(message, "Заметок нет или клиент не найден.", reply_markup=clients_menu_keyboard())
        return
    lines = ["📝 История заметок:"]
    lines.extend(f"• {note.created_at:%d.%m.%Y %H:%M} — {note.details}" for note in notes)
    await send_screen(message, "\n".join(lines), reply_markup=clients_menu_keyboard())


@router.message(NotesLookup.client_id, F.text != "/cancel")
async def notes_lookup_handler(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    raw_id = (message.text or "").strip()
    if not raw_id.isdigit():
        await send_screen(message, "Нужен числовой номер клиента. Попробуй ещё раз.")
        return
    async with SessionFactory() as session:
        notes = await list_client_notes(session, message.from_user.id, int(raw_id))
    await state.clear()
    if not notes:
        await send_screen(message, "Заметок нет или клиент не найден.")
        return
    lines = ["📝 История заметок:"]
    lines.extend(f"• {note.created_at:%d.%m.%Y %H:%M} — {note.details}" for note in notes)
    await send_screen(message, "\n".join(lines))


@router.message(F.text == "🗂 Архив клиентов")
async def archived_clients_handler(message: Message) -> None:
    if message.from_user is None:
        return
    async with SessionFactory() as session:
        clients = await list_archived_clients(session, message.from_user.id)
    if not clients:
        await send_screen(message, "Архив пуст или у тебя нет доступа.", reply_markup=clients_menu_keyboard())
        return
    async with SessionFactory() as session:
        context = await get_active_membership(session, message.from_user.id)
    can_archive_all = bool(context and has_permission(context[1], "clients.edit_all"))
    rows = []
    for client in clients:
        owns_client = bool(context and client.owner_user_id == context[0].id)
        if context and has_permission(context[1], "clients.archive") and (owns_client or can_archive_all):
            rows.append([InlineKeyboardButton(
                text=f"↩️ Восстановить #{client.id} · {client.name[:35]}",
                callback_data=f"client:restore:{client.id}",
            )])
    rows.append([InlineKeyboardButton(
        text="⬅️ К клиентам", callback_data="client:back:0",
    )])
    lines = ["🗂 Архив клиентов:"]
    lines.extend(f"• #{client.id} · {client.name}" for client in clients)
    await send_screen(
        message, "\n".join(lines),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
    )


async def filter_clients_handler(message: Message) -> None:
    if message.from_user is None:
        return
    parts = (message.text or "").split(maxsplit=2)
    if len(parts) != 3 or parts[1] not in {"type", "status", "source", "city", "industry"}:
        await send_screen(message, 
            "Укажи тип фильтра и значение.\n"
            "Поля: type, status, source, city, industry"
        )
        return
    field, value = parts[1], parts[2].strip()
    if not value:
        await send_screen(message, "Укажи значение фильтра.")
        return
    async with SessionFactory() as session:
        context = await get_active_membership(session, message.from_user.id)
        if context is None:
            await send_screen(message, "Сначала открой SalesPilot кнопкой «Начать». ")
            return
        user, membership, organization = context
        if not (has_permission(membership, "clients.view_own") or has_permission(membership, "clients.view_all")):
            await send_screen(message, "У тебя нет права просматривать клиентов.")
            return
        column = {
            "type": Client.client_type,
            "status": Client.status,
            "source": Client.source,
            "city": Client.city,
            "industry": Client.industry,
        }[field]
        query = select(Client).where(
            Client.organization_id == organization.id,
            Client.is_archived.is_(False),
            column.ilike(value) if field == "type" else column.ilike(f"%{value}%"),
        )
        if not has_permission(membership, "clients.view_all"):
            query = query.where(Client.owner_user_id == user.id)
        result = await session.execute(query.order_by(Client.id.desc()).limit(20))
        found = list(result.scalars().all())
    if not found:
        await send_screen(message, "По этому фильтру клиентов не найдено.")
        return
    lines = [f"🔎 Клиенты · {field}: {value}"]
    lines.extend(f"#{item.id} · {item.name}" + (f" · {item.phone}" if item.phone else "") for item in found)
    await send_screen(message, "\n".join(lines))


@router.message(F.text == "🔎 Поиск клиента")
async def search_clients_handler(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    if (message.text or "").strip() == "🔎 Поиск клиента":
        await state.set_state(ClientSearchForm.query)
        await send_screen(message, "Введи имя, телефон, компанию, email или ИНН для поиска.", reply_markup=clients_menu_keyboard())
        return
    term = (message.text or "").partition(" ")[2].strip()
    if len(term) < 2:
        await send_screen(message, "Укажи минимум два символа для поиска.")
        return
    await _send_client_search_results(message, term)


@router.message(ClientSearchForm.query, F.text != "/cancel")
async def client_search_query_handler(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    term = (message.text or "").strip()
    if len(term) < 2:
        await send_screen(message, "Введи минимум два символа для поиска.")
        return
    await state.clear()
    await _send_client_search_results(message, term)


async def _send_client_search_results(message: Message, term: str) -> None:
    async with SessionFactory() as session:
        context = await get_active_membership(session, message.from_user.id)
        if context is None:
            await send_screen(message, "Сначала открой SalesPilot кнопкой «Начать». ")
            return
        user, membership, organization = context
        if not (has_permission(membership, "clients.view_own") or has_permission(membership, "clients.view_all")):
            await send_screen(message, "У тебя нет права просматривать клиентов.")
            return
        query = select(Client).where(
            Client.organization_id == organization.id,
            Client.is_archived.is_(False),
            (Client.name.ilike(f"%{term}%")) | (Client.phone.ilike(f"%{term}%")) |
            (Client.company_name.ilike(f"%{term}%")) | (Client.contact_name.ilike(f"%{term}%")) |
            (Client.email.ilike(f"%{term}%")) | (Client.tax_id.ilike(f"%{term}%")),
        )
        if not has_permission(membership, "clients.view_all"):
            query = query.where(Client.owner_user_id == user.id)
        result = await session.execute(query.order_by(Client.id.desc()).limit(15))
        found = list(result.scalars().all())
    if not found:
        await send_screen(message, "Ничего не найдено.", reply_markup=clients_menu_keyboard())
        return
    await send_screen(message, 
        "\n".join(
            ["🔎 Результаты поиска:"] +
            [f"#{item.id} · {item.name}" + (f" · {item.phone}" if item.phone else "") for item in found]
        ),
        reply_markup=_client_list_keyboard(found),
    )


async def transfer_client_handler(message: Message) -> None:
    if message.from_user is None:
        return
    parts = (message.text or "").split()
    if len(parts) != 3 or not parts[1].isdigit() or not parts[2].isdigit():
        await send_screen(message, "Укажи номер клиента и Telegram ID сотрудника.")
        return
    try:
        async with SessionFactory() as session:
            transferred = await transfer_client(
                session, message.from_user.id, int(parts[1]), int(parts[2])
            )
    except (ValueError, PermissionError) as exc:
        await send_screen(message, str(exc))
        return
    await send_screen(message, "✅ Клиент и связанные активные сделки/задачи переданы." if transferred else "Клиент не найден или нет доступа.")


async def archive_restore_handler(message: Message) -> None:
    if message.from_user is None:
        return
    command = (message.text or "").split(maxsplit=1)
    if len(command) != 2 or not command[1].isdigit():
        await send_screen(message, "Укажи номер клиента.")
        return
    archived = command[0].split("@")[0] == "/archive"
    try:
        async with SessionFactory() as session:
            changed = await set_client_archived(session, message.from_user.id, int(command[1]), archived)
    except PermissionError as exc:
        await send_screen(message, str(exc))
        return
    await send_screen(message, 
        "Клиент перемещён в архив." if archived and changed else
        "Клиент восстановлен." if changed else "Клиент не найден или нет доступа."
    )


async def cancel_handler(message: Message, state: FSMContext) -> None:
    await state.clear()
    await send_screen(message, "Действие отменено.", reply_markup=main_menu_keyboard())


@router.message(F.text == "🏠 Главная")
async def home_handler(message: Message) -> None:
    if message.from_user is None:
        return
    async with SessionFactory() as session:
        stats = await get_dashboard_stats(session, message.from_user.id)
    if stats is None:
        await send_screen(message, "🏠 SalesPilot\n\nВыбери нужный раздел.", reply_markup=main_menu_keyboard())
        return
    await send_screen(message, 
        f"🏠 SalesPilot · {stats['organization']}\n\n"
        f"👥 Клиенты: {stats['clients']}   💼 Сделки: {stats['deals']}\n"
        f"✅ Задачи: {stats['open_tasks']}   📅 Сегодня: {stats['due_today']}\n"
        f"⚠️ Просрочено: {stats['overdue']}\n"
        f"🏆 Продажи: {stats['won_amount']:,.0f} ₽\n"
        f"📈 Конверсия: {stats['conversion']}%\n\n"
        "Используй кнопки разделов для быстрого доступа к действиям.".replace(",", " "),
        reply_markup=main_menu_keyboard(),
    )


@router.message(F.text == "👤 Профиль")
async def profile_handler(message: Message) -> None:
    if message.from_user is None:
        return
    async with SessionFactory() as session:
        context = await get_active_membership(session, message.from_user.id)
    if context is None:
        await send_screen(message, "Сначала открой SalesPilot кнопкой «Начать». ")
        return
    _, membership, organization = context
    await send_screen(message, 
        f"👤 Telegram ID: {message.from_user.id}\n"
        f"🏢 {organization.name}\n"
        f"Роль: {membership.role}\n"
        "Рабочие пространства доступны в разделе «Организация».",
        reply_markup=more_menu_keyboard(),
    )


@router.message(ClientTaskForm.title, F.text != "/cancel")
async def client_task_title_handler(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    title = (message.text or "").strip()
    if not 2 <= len(title) <= 200:
        await send_screen(message, "Название задачи должно содержать от 2 до 200 символов. Попробуй ещё раз.")
        return
    data = await state.get_data()
    client_id = data.get("client_id")
    if not isinstance(client_id, int):
        await state.clear()
        await send_screen(message, "Не удалось определить клиента. Открой его карточку и попробуй снова.")
        return
    try:
        async with SessionFactory() as session:
            task = await create_task(
                session,
                message.from_user.id,
                title,
                client_id=client_id,
            )
    except (ValueError, PermissionError) as exc:
        await state.clear()
        await send_screen(message, str(exc), reply_markup=clients_menu_keyboard())
        return
    await state.clear()
    await send_screen(
        message,
        f"✅ Задача #{task.id} создана и привязана к клиенту.\n{task.title}",
        reply_markup=_client_return_keyboard(client_id),
    )


@router.message(ClientFollowupForm.value, F.text != "/cancel")
async def client_followup_value_handler(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    data = await state.get_data()
    raw_value = (message.text or "").strip()
    due_at = None
    zone_name = "UTC"
    if raw_value != "—":
        try:
            async with SessionFactory() as session:
                context = await get_active_membership(session, message.from_user.id)
            zone_name = context[0].timezone if context else "UTC"
            local_value = datetime.strptime(raw_value, "%Y-%m-%d %H:%M").replace(tzinfo=ZoneInfo(zone_name))
            due_at = local_value.astimezone(timezone.utc)
            if due_at <= datetime.now(timezone.utc):
                raise ValueError
        except (ValueError, ZoneInfoNotFoundError):
            await send_screen(message, "Укажи будущую дату и время в формате YYYY-MM-DD HH:MM.")
            return
    client_id = int(data["client_id"])
    try:
        async with SessionFactory() as session:
            saved = await set_client_followup(session, message.from_user.id, client_id, due_at)
    except (ValueError, PermissionError) as exc:
        await state.clear()
        await send_screen(message, str(exc))
        return
    await state.clear()
    if not saved:
        await send_screen(message, "Клиент не найден или нет доступа.")
        return
    async with SessionFactory() as session:
        client = await get_client(session, message.from_user.id, client_id)
    if client:
        zone_name = await _user_timezone_name(message.from_user.id)
        status = "Напоминание о контакте отменено." if due_at is None else f"Контакт запланирован на {raw_value} ({zone_name})."
        await send_screen(
            message,
            status + "\n\n" + await _client_card_text_for_user(message.from_user.id, client),
            reply_markup=await _client_card_keyboard_for_user(message.from_user.id, client, client.is_archived),
        )


@router.message(F.text == "⚙️ Фильтр клиентов")
async def start_client_filter(message: Message, state: FSMContext) -> None:
    await state.set_state(ClientFilterForm.field)
    await send_screen(message, "Выбери поле, по которому нужно отфильтровать клиентов:", reply_markup=client_filter_fields_keyboard())


@router.message(ClientFilterForm.field, F.text.in_({"Тип клиента", "Статус", "Источник", "Город", "Сфера деятельности"}))
async def choose_client_filter_field(message: Message, state: FSMContext) -> None:
    field = {
        "Тип клиента": "type",
        "Статус": "status",
        "Источник": "source",
        "Город": "city",
        "Сфера деятельности": "industry",
    }[message.text]
    await state.update_data(filter_field=field)
    await state.set_state(ClientFilterForm.value)
    await send_screen(message, "Введи значение фильтра. Можно указать часть слова.")


@router.message(ClientFilterForm.value)
async def apply_client_filter(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    value = (message.text or "").strip()
    if not value:
        await send_screen(message, "Значение фильтра не должно быть пустым.")
        return
    data = await state.get_data()
    field = data.get("filter_field")
    try:
        async with SessionFactory() as session:
            context = await get_active_membership(session, message.from_user.id)
            if context is None:
                raise ValueError("Сначала открой SalesPilot.")
            user, membership, organization = context
            if not (has_permission(membership, "clients.view_own") or has_permission(membership, "clients.view_all")):
                raise PermissionError("У тебя нет права просматривать клиентов.")
            column = {
                "type": Client.client_type,
                "status": Client.status,
                "source": Client.source,
                "city": Client.city,
                "industry": Client.industry,
            }[field]
            query = select(Client).where(
                Client.organization_id == organization.id,
                Client.is_archived.is_(False),
                column.ilike(value) if field == "type" else column.ilike(f"%{value}%"),
            )
            if not has_permission(membership, "clients.view_all"):
                query = query.where(Client.owner_user_id == user.id)
            result = await session.execute(query.order_by(Client.id.desc()).limit(20))
            found = list(result.scalars().all())
    except (ValueError, PermissionError) as exc:
        await state.clear()
        await send_screen(message, str(exc), reply_markup=clients_menu_keyboard())
        return
    await state.clear()
    if not found:
        await send_screen(message, "По этому фильтру клиентов не найдено.", reply_markup=clients_menu_keyboard())
        return
    lines = [f"🔎 Клиенты · {field}: {value}"]
    lines.extend(f"#{item.id} · {item.name}" + (f" · {item.phone}" if item.phone else "") for item in found)
    await send_screen(message, "\n".join(lines), reply_markup=clients_menu_keyboard())


@router.message(F.text == "⬅️ К клиентам")
async def back_to_clients_from_filter(message: Message, state: FSMContext) -> None:
    await state.clear()
    await send_screen(message, "👥 Клиенты", reply_markup=clients_menu_keyboard())
