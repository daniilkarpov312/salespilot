from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

from aiogram.types import Message
from sqlalchemy import select

from app.bot.keyboards.main import tasks_menu_keyboard, task_list_keyboard, digest_settings_keyboard, recurrence_choice_keyboard, task_edit_due_keyboard
from app.database.models import Client, User
from app.database.session import SessionFactory
from app.services.accounts import get_active_membership
from app.services.tasks import complete_task, create_task, list_tasks, update_task
from app.services.permissions import has_permission

from app.bot.ui import send_screen

router = Router(name="tasks")


class NewTaskForm(StatesGroup):
    title = State()


class TaskSettingsForm(StatesGroup):
    digest_time = State()
    timezone = State()
    edit_title = State()
    edit_due = State()


class RecurringTaskForm(StatesGroup):
    title = State()
    due = State()
    rule = State()
    until = State()


@router.message(F.text == "⏰ Напоминания")
async def digest_toggle_handler(message: Message) -> None:
    if message.from_user is None:
        return
    action = (message.text or "").partition(" ")[2].strip().lower()
    async with SessionFactory() as session:
        user = (await session.execute(
            select(User).where(User.telegram_id == message.from_user.id)
        )).scalar_one_or_none()
        if user is None:
            await send_screen(message, "Сначала открой главное меню.")
            return
        if action in {"on", "вкл", "включить"}:
            user.daily_digest_enabled = True
        elif action in {"off", "выкл", "выключить"}:
            user.daily_digest_enabled = False
        elif action:
            await send_screen(message, "Выбери, включить или отключить ежедневную сводку.")
            return
        await session.commit()
        enabled = user.daily_digest_enabled
        digest_time = user.daily_digest_time
    await send_screen(message, 
        f"Ежедневная сводка: {'включена' if enabled else 'выключена'}. "
        f"Время: {digest_time}.", reply_markup=digest_settings_keyboard(enabled)
    )


async def digest_time_handler(message: Message) -> None:
    if message.from_user is None:
        return
    time_text = (message.text or "").partition(" ")[2].strip()
    if not time_text:
        await send_screen(message, "Укажи время в формате HH:MM, например 09:00.")
        return
    try:
        datetime.strptime(time_text, "%H:%M")
    except ValueError:
        await send_screen(message, "Время должно быть в формате HH:MM, например 09:00.")
        return
    async with SessionFactory() as session:
        user = (await session.execute(
            select(User).where(User.telegram_id == message.from_user.id)
        )).scalar_one_or_none()
        if user is None:
            await send_screen(message, "Сначала открой главное меню.")
            return
        user.daily_digest_time = time_text
        await session.commit()
    await send_screen(message, f"Время ежедневной сводки: {time_text}.")


async def set_timezone_handler(message: Message) -> None:
    if message.from_user is None:
        return
    zone_name = (message.text or "").partition(" ")[2].strip()
    if not zone_name:
        async with SessionFactory() as session:
            context = await get_active_membership(session, message.from_user.id)
        zone = context[0].timezone if context else "UTC"
        await send_screen(message, f"Текущий часовой пояс: {zone}.")
        return
    try:
        ZoneInfo(zone_name)
    except ZoneInfoNotFoundError:
        await send_screen(message, "Неизвестный часовой пояс. Укажи часовой пояс из базы IANA, например Europe/Moscow.")
        return
    async with SessionFactory() as session:
        user = (await session.execute(select(User).where(User.telegram_id == message.from_user.id))).scalar_one_or_none()
        if user is None:
            await send_screen(message, "Сначала открой главное меню.")
            return
        user.timezone = zone_name
        await session.commit()
    await send_screen(message, f"Часовой пояс установлен: {zone_name}.")


@router.message(F.text == "➕ Новая задача")
async def add_task_handler(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    if (message.text or "").strip() == "➕ Новая задача":
        await state.set_state(NewTaskForm.title)
        await send_screen(message, "Напиши название задачи.")
        return
    raw = (message.text or "").partition(" ")[2].strip()
    due_at = None
    zone_name = "UTC"
    if "|" in raw:
        when_text, title = [part.strip() for part in raw.split("|", 1)]
        try:
            async with SessionFactory() as session:
                user = (await session.execute(
                    select(User).where(User.telegram_id == message.from_user.id)
                )).scalar_one_or_none()
                zone_name = user.timezone if user else "UTC"
            local_time = datetime.strptime(when_text, "%Y-%m-%d %H:%M").replace(tzinfo=ZoneInfo(zone_name))
            due_at = local_time.astimezone(timezone.utc)
        except (ValueError, ZoneInfoNotFoundError):
            await send_screen(message, "Дата должна быть в формате YYYY-MM-DD HH:MM. Например: 2026-12-23 14:00.")
            return
    else:
        title = raw
    if len(title) < 2:
        await send_screen(message, "Напиши название задачи. Чтобы добавить срок, сначала укажи дату и время.")
        return
    if len(title) > 200:
        await send_screen(message, "Название задачи должно быть не длиннее 200 символов.")
        return
    try:
        async with SessionFactory() as session:
            task = await create_task(session, message.from_user.id, title, due_at)
    except (ValueError, PermissionError) as exc:
        await send_screen(message, str(exc))
        return
    due_text = f"\nСрок: {due_at.astimezone(ZoneInfo(zone_name)).strftime('%d.%m.%Y %H:%M')} ({zone_name})" if due_at else ""
    await send_screen(message, f"✅ Задача #{task.id} создана: {task.title}{due_text}")


@router.message(NewTaskForm.title, F.text != "/cancel")
async def new_task_title_handler(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    title = (message.text or "").strip()
    if not 2 <= len(title) <= 200:
        await send_screen(message, "Название должно содержать от 2 до 200 символов. Попробуй ещё раз.")
        return
    try:
        async with SessionFactory() as session:
            task = await create_task(session, message.from_user.id, title)
    except (ValueError, PermissionError) as exc:
        await state.clear()
        await send_screen(message, str(exc))
        return
    await state.clear()
    await send_screen(message, f"✅ Задача #{task.id} создана: {task.title}")


@router.message(F.text == "📋 Мои задачи")
@router.message(F.text == "✅ Задачи")
async def tasks_handler(message: Message) -> None:
    if message.from_user is None:
        return
    async with SessionFactory() as session:
        tasks = await list_tasks(session, message.from_user.id)
        context = await get_active_membership(session, message.from_user.id)
        client_ids = {task.client_id for task in tasks if task.client_id is not None}
        client_names = {}
        can_view_clients = bool(
            context and (
                has_permission(context[1], "clients.view_own")
                or has_permission(context[1], "clients.view_all")
            )
        )
        if context and client_ids and can_view_clients:
            result = await session.execute(
                select(Client.id, Client.name).where(
                    Client.organization_id == context[2].id,
                    Client.id.in_(client_ids),
                )
            )
            client_names = dict(result.all())
    if not tasks:
        await send_screen(message, "🎉 Активных задач нет. Нажми «Новая задача», чтобы создать первую.", reply_markup=tasks_menu_keyboard())
        return
    zone = ZoneInfo(context[0].timezone if context else "UTC")
    lines = ["✅ Активные задачи:"]
    for task in tasks:
        if task.due_at:
            due_value = task.due_at
            if due_value.tzinfo is None:
                due_value = due_value.replace(tzinfo=timezone.utc)
            due = due_value.astimezone(zone).strftime("%d.%m %H:%M")
        else:
            due = "без срока"
        repeat_label = {"daily": "ежедневно", "weekly": "еженедельно", "monthly": "ежемесячно"}.get(task.recurrence_rule)
        repeat_text = f" · {repeat_label} до {task.recurrence_until.strftime('%d.%m.%Y')}" if repeat_label and task.recurrence_until else ""
        client_text = ""
        if task.client_id is not None:
            client_text = (
                f" · {client_names.get(task.client_id, f'клиент #{task.client_id}')}"
                if can_view_clients else " · есть связанный клиент"
            )
        lines.append(f"#{task.id} · {task.title} · {due}{repeat_text}{client_text}")
    lines.append("")
    await send_screen(message, "\n".join(lines), reply_markup=task_list_keyboard([(task.id, task.title) for task in tasks]))


async def done_task_handler(message: Message) -> None:
    if message.from_user is None:
        return
    raw_id = (message.text or "").partition(" ")[2].strip()
    if not raw_id.isdigit():
        await send_screen(message, "Укажи номер задачи.")
        return
    async with SessionFactory() as session:
        completed = await complete_task(session, message.from_user.id, int(raw_id))
    await send_screen(message, "✅ Задача выполнена." if completed else "Задача не найдена или у тебя нет доступа.")

async def edit_task_handler(message: Message) -> None:
    if message.from_user is None:
        return
    parts = [part.strip() for part in (message.text or "").partition(" ")[2].split("|")]
    if len(parts) != 3 or not parts[0].isdigit():
        await send_screen(message, 
            "Укажи номер задачи, новое название и срок через |.\n"
            "Чтобы убрать срок, укажи вместо него «без срока»."
        )
        return

    task_id, title, due_text = int(parts[0]), parts[1], parts[2]
    clear_due = due_text.lower() in {"без срока", "none", "no"}
    due_at = None
    if not clear_due:
        try:
            async with SessionFactory() as session:
                user = (await session.execute(
                    select(User).where(User.telegram_id == message.from_user.id)
                )).scalar_one_or_none()
                zone_name = user.timezone if user else "UTC"
            local_time = datetime.strptime(due_text, "%Y-%m-%d %H:%M").replace(
                tzinfo=ZoneInfo(zone_name)
            )
            due_at = local_time.astimezone(timezone.utc)
        except (ValueError, ZoneInfoNotFoundError):
            await send_screen(message, "Срок должен быть в формате YYYY-MM-DD HH:MM или «без срока».")
            return

    try:
        async with SessionFactory() as session:
            changed = await update_task(
                session, message.from_user.id, task_id,
                title=title, due_at=due_at, clear_due=clear_due,
            )
    except (ValueError, PermissionError) as exc:
        await send_screen(message, str(exc))
        return
    await send_screen(message, "✅ Задача обновлена." if changed else "Задача не найдена или нет доступа.")

async def add_recurring_task_handler(message: Message) -> None:
    if message.from_user is None:
        return
    parts = [part.strip() for part in (message.text or "").partition(" ")[2].split("|")]
    if len(parts) != 3:
        await send_screen(message, 
            "Укажи периодичность, дату и время, название задачи и дату окончания через |.\n"
            "Период: daily, weekly или monthly. Последняя дата обязательна."
        )
        return
    schedule = parts[0].split(maxsplit=1)
    if len(schedule) != 2 or schedule[0].lower() not in {"daily", "weekly", "monthly"}:
        await send_screen(message, "Период должен быть daily, weekly или monthly.")
        return
    recurrence_rule, due_text = schedule[0].lower(), schedule[1]
    title = parts[1]
    try:
        recurrence_until = date.fromisoformat(parts[2])
        async with SessionFactory() as session:
            user = (await session.execute(
                select(User).where(User.telegram_id == message.from_user.id)
            )).scalar_one_or_none()
            zone_name = user.timezone if user else "UTC"
        local_due = datetime.strptime(due_text, "%Y-%m-%d %H:%M").replace(
            tzinfo=ZoneInfo(zone_name)
        )
        due_at = local_due.astimezone(timezone.utc)
    except (ValueError, ZoneInfoNotFoundError):
        await send_screen(message, "Проверь дату и время: YYYY-MM-DD HH:MM | YYYY-MM-DD.")
        return
    if not 2 <= len(title) <= 200:
        await send_screen(message, "Название задачи должно содержать от 2 до 200 символов.")
        return
    try:
        async with SessionFactory() as session:
            task = await create_task(
                session,
                message.from_user.id,
                title,
                due_at,
                recurrence_rule=recurrence_rule,
                recurrence_until=recurrence_until,
            )
    except (ValueError, PermissionError) as exc:
        await send_screen(message, str(exc))
        return
    await send_screen(message, 
        f"🔁 Повторяющаяся задача #{task.id} создана: {task.title}\n"
        f"Период: {recurrence_rule}; до {recurrence_until.strftime('%d.%m.%Y')}."
    )


@router.message(F.text == "🔔 Настройки сводки")
async def open_digest_settings(message: Message) -> None:
    if message.from_user is None:
        return
    async with SessionFactory() as session:
        user = (await session.execute(select(User).where(User.telegram_id == message.from_user.id))).scalar_one_or_none()
        if user is None:
            await send_screen(message, "Сначала открой главное меню.")
            return
        enabled = user.daily_digest_enabled
        digest_time = user.daily_digest_time
    await send_screen(message, f"Ежедневная сводка: {'включена' if enabled else 'выключена'}. Время: {digest_time}.", reply_markup=digest_settings_keyboard(enabled))


@router.message(F.text.in_({"🔔 Включить сводку", "🔕 Выключить сводку"}))
async def toggle_digest_button(message: Message) -> None:
    if message.from_user is None:
        return
    enabled = message.text == "🔔 Включить сводку"
    async with SessionFactory() as session:
        user = (await session.execute(select(User).where(User.telegram_id == message.from_user.id))).scalar_one_or_none()
        if user is None:
            await send_screen(message, "Сначала открой главное меню.")
            return
        user.daily_digest_enabled = enabled
        digest_time = user.daily_digest_time
        await session.commit()
    await send_screen(message, f"Ежедневная сводка {'включена' if enabled else 'выключена'}. Время: {digest_time}.", reply_markup=digest_settings_keyboard(enabled))


@router.message(F.text == "🕘 Время сводки")
async def start_digest_time_button(message: Message, state: FSMContext) -> None:
    await state.set_state(TaskSettingsForm.digest_time)
    await send_screen(message, "Введи время ежедневной сводки в формате HH:MM, например 09:00.")


@router.message(TaskSettingsForm.digest_time)
async def save_digest_time_button(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    time_text = (message.text or "").strip()
    try:
        datetime.strptime(time_text, "%H:%M")
    except ValueError:
        await send_screen(message, "Время должно быть в формате HH:MM, например 09:00.")
        return
    async with SessionFactory() as session:
        user = (await session.execute(select(User).where(User.telegram_id == message.from_user.id))).scalar_one_or_none()
        if user is None:
            await state.clear()
            await send_screen(message, "Сначала открой главное меню.")
            return
        user.daily_digest_time = time_text
        await session.commit()
        enabled = user.daily_digest_enabled
    await state.clear()
    await send_screen(message, f"Время ежедневной сводки установлено: {time_text}.", reply_markup=digest_settings_keyboard(enabled))


@router.message(F.text == "🌍 Часовой пояс")
async def start_timezone_button(message: Message, state: FSMContext) -> None:
    await state.set_state(TaskSettingsForm.timezone)
    await send_screen(message, "Введи часовой пояс из базы IANA, например Europe/Moscow.")


@router.message(TaskSettingsForm.timezone)
async def save_timezone_button(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    zone_name = (message.text or "").strip()
    try:
        ZoneInfo(zone_name)
    except ZoneInfoNotFoundError:
        await send_screen(message, "Неизвестный часовой пояс. Например: Europe/Moscow.")
        return
    async with SessionFactory() as session:
        user = (await session.execute(select(User).where(User.telegram_id == message.from_user.id))).scalar_one_or_none()
        if user is None:
            await state.clear()
            await send_screen(message, "Сначала открой главное меню.")
            return
        user.timezone = zone_name
        await session.commit()
    await state.clear()
    await send_screen(message, f"Часовой пояс установлен: {zone_name}.", reply_markup=tasks_menu_keyboard())


@router.message(F.text.startswith("✅ Выполнить #"))
async def complete_task_button(message: Message) -> None:
    if message.from_user is None:
        return
    import re
    match = re.search(r"#(\d+)", message.text or "")
    if not match:
        await send_screen(message, "Не удалось определить задачу.")
        return
    async with SessionFactory() as session:
        completed = await complete_task(session, message.from_user.id, int(match.group(1)))
    await send_screen(message, "✅ Задача выполнена." if completed else "Задача не найдена или нет доступа.", reply_markup=tasks_menu_keyboard())


@router.message(F.text == "⬅️ В задачи")
async def back_to_tasks(message: Message, state: FSMContext) -> None:
    await state.clear()
    await send_screen(message, "📅 Задачи и напоминания.", reply_markup=tasks_menu_keyboard())


@router.message(F.text.startswith("✏️ Изменить #"))
async def start_edit_task_button(message: Message, state: FSMContext) -> None:
    import re
    match = re.search(r"#(\d+)", message.text or "")
    if not match:
        await send_screen(message, "Не удалось определить задачу.")
        return
    await state.update_data(edit_task_id=int(match.group(1)))
    await state.set_state(TaskSettingsForm.edit_title)
    await send_screen(message, "Введи новое название задачи.")


@router.message(TaskSettingsForm.edit_title)
async def save_task_title_button(message: Message, state: FSMContext) -> None:
    title = (message.text or "").strip()
    if not 2 <= len(title) <= 200:
        await send_screen(message, "Название должно содержать от 2 до 200 символов.")
        return
    await state.update_data(edit_task_title=title)
    await state.set_state(TaskSettingsForm.edit_due)
    await send_screen(
        message,
        "Теперь срок: введи YYYY-MM-DD HH:MM, оставь прежний срок или убери его.",
        reply_markup=task_edit_due_keyboard(),
    )


async def _finish_task_edit(message: Message, state: FSMContext, due_at: datetime | None = None, clear_due: bool = False) -> None:
    if message.from_user is None:
        return
    data = await state.get_data()
    try:
        async with SessionFactory() as session:
            changed = await update_task(
                session,
                message.from_user.id,
                int(data["edit_task_id"]),
                title=data["edit_task_title"],
                due_at=due_at,
                clear_due=clear_due,
            )
    except (ValueError, PermissionError) as exc:
        await state.clear()
        await send_screen(message, str(exc), reply_markup=tasks_menu_keyboard())
        return
    await state.clear()
    await send_screen(message, "Задача обновлена." if changed else "Задача не найдена или нет доступа.", reply_markup=tasks_menu_keyboard())


@router.message(TaskSettingsForm.edit_due, F.text == "⏭ Оставить срок")
async def keep_task_due(message: Message, state: FSMContext) -> None:
    await _finish_task_edit(message, state)


@router.message(TaskSettingsForm.edit_due, F.text == "🚫 Без срока")
async def clear_task_due(message: Message, state: FSMContext) -> None:
    await _finish_task_edit(message, state, clear_due=True)


@router.message(TaskSettingsForm.edit_due)
async def set_task_due(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    raw = (message.text or "").strip()
    try:
        async with SessionFactory() as session:
            user = (await session.execute(select(User).where(User.telegram_id == message.from_user.id))).scalar_one_or_none()
            zone_name = user.timezone if user else "UTC"
        local_time = datetime.strptime(raw, "%Y-%m-%d %H:%M").replace(tzinfo=ZoneInfo(zone_name))
        due_at = local_time.astimezone(timezone.utc)
    except (ValueError, ZoneInfoNotFoundError):
        await send_screen(message, "Срок должен быть в формате YYYY-MM-DD HH:MM.")
        return
    await _finish_task_edit(message, state, due_at=due_at)


@router.message(F.text == "🔁 Повторяющаяся задача")
async def start_recurring_task_button(message: Message, state: FSMContext) -> None:
    await state.set_state(RecurringTaskForm.title)
    await send_screen(message, "Введи название повторяющейся задачи.")


@router.message(RecurringTaskForm.title)
async def recurring_task_title(message: Message, state: FSMContext) -> None:
    title = (message.text or "").strip()
    if not 2 <= len(title) <= 200:
        await send_screen(message, "Название должно содержать от 2 до 200 символов.")
        return
    await state.update_data(recurring_title=title)
    await state.set_state(RecurringTaskForm.due)
    await send_screen(message, "Введи дату и время первого выполнения: YYYY-MM-DD HH:MM.")


@router.message(RecurringTaskForm.due)
async def recurring_task_due(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    raw = (message.text or "").strip()
    try:
        async with SessionFactory() as session:
            user = (await session.execute(select(User).where(User.telegram_id == message.from_user.id))).scalar_one_or_none()
            zone_name = user.timezone if user else "UTC"
        local_due = datetime.strptime(raw, "%Y-%m-%d %H:%M").replace(tzinfo=ZoneInfo(zone_name))
        due_at = local_due.astimezone(timezone.utc)
    except (ValueError, ZoneInfoNotFoundError):
        await send_screen(message, "Проверь формат даты и времени: YYYY-MM-DD HH:MM.")
        return
    await state.update_data(recurring_due=due_at.isoformat(), recurring_zone=zone_name)
    await state.set_state(RecurringTaskForm.rule)
    await send_screen(message, "Выбери период повторения:", reply_markup=recurrence_choice_keyboard())


@router.message(RecurringTaskForm.rule, F.text.in_({"Ежедневно", "Еженедельно", "Ежемесячно"}))
async def recurring_task_rule(message: Message, state: FSMContext) -> None:
    rule = {"Ежедневно": "daily", "Еженедельно": "weekly", "Ежемесячно": "monthly"}[message.text]
    await state.update_data(recurring_rule=rule)
    await state.set_state(RecurringTaskForm.until)
    await send_screen(message, "Введи дату окончания повторения в формате YYYY-MM-DD.")


@router.message(RecurringTaskForm.until)
async def recurring_task_until(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    try:
        until = date.fromisoformat((message.text or "").strip())
        data = await state.get_data()
        due_at = datetime.fromisoformat(data["recurring_due"])
        async with SessionFactory() as session:
            task = await create_task(
                session,
                message.from_user.id,
                data["recurring_title"],
                due_at,
                recurrence_rule=data["recurring_rule"],
                recurrence_until=until,
            )
    except (ValueError, PermissionError) as exc:
        await state.clear()
        await send_screen(message, str(exc), reply_markup=tasks_menu_keyboard())
        return
    await state.clear()
    await send_screen(message, f"🔁 Повторяющаяся задача #{task.id} создана: {task.title}.", reply_markup=tasks_menu_keyboard())
