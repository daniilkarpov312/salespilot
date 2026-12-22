from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.filters import Command
from aiogram.types import Message
from sqlalchemy import select

from app.database.models import User
from app.database.session import SessionFactory
from app.services.accounts import get_active_membership
from app.services.tasks import complete_task, create_task, list_tasks, update_task

from app.bot.ui import send_screen

router = Router(name="tasks")


class NewTaskForm(StatesGroup):
    title = State()


@router.message(Command("digest"))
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
            await send_screen(message, "Сначала выполни /start.")
            return
        if action in {"on", "вкл", "включить"}:
            user.daily_digest_enabled = True
        elif action in {"off", "выкл", "выключить"}:
            user.daily_digest_enabled = False
        elif action:
            await send_screen(message, "Формат: /digest on или /digest off")
            return
        await session.commit()
        enabled = user.daily_digest_enabled
        digest_time = user.daily_digest_time
    await send_screen(message, 
        f"Ежедневная сводка: {'включена' if enabled else 'выключена'}. "
        f"Время: {digest_time}.\nИзменить время: /digesttime 09:00"
    )


@router.message(Command("digesttime"))
async def digest_time_handler(message: Message) -> None:
    if message.from_user is None:
        return
    time_text = (message.text or "").partition(" ")[2].strip()
    if not time_text:
        await send_screen(message, "Укажи время в формате HH:MM, например /digesttime 09:00")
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
            await send_screen(message, "Сначала выполни /start.")
            return
        user.daily_digest_time = time_text
        await session.commit()
    await send_screen(message, f"Время ежедневной сводки: {time_text}. Включить её: /digest on")


@router.message(Command("timezone"))
async def set_timezone_handler(message: Message) -> None:
    if message.from_user is None:
        return
    zone_name = (message.text or "").partition(" ")[2].strip()
    if not zone_name:
        async with SessionFactory() as session:
            context = await get_active_membership(session, message.from_user.id)
        zone = context[0].timezone if context else "UTC"
        await send_screen(message, f"Текущий часовой пояс: {zone}.\nУстановить: /timezone Europe/Moscow")
        return
    try:
        ZoneInfo(zone_name)
    except ZoneInfoNotFoundError:
        await send_screen(message, "Неизвестный часовой пояс. Пример: /timezone Europe/Moscow")
        return
    async with SessionFactory() as session:
        user = (await session.execute(select(User).where(User.telegram_id == message.from_user.id))).scalar_one_or_none()
        if user is None:
            await send_screen(message, "Сначала выполни /start.")
            return
        user.timezone = zone_name
        await session.commit()
    await send_screen(message, f"Часовой пояс установлен: {zone_name}.")


@router.message(Command("addtask"))
@router.message(F.text == "➕ Новая задача")
async def add_task_handler(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    if (message.text or "").strip() == "➕ Новая задача":
        await state.set_state(NewTaskForm.title)
        await send_screen(message, "Напиши название задачи. Отмена: /cancel")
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
            await send_screen(message, "Дата должна быть в формате YYYY-MM-DD HH:MM. Пример: /addtask 2026-12-23 14:00 | Позвонить клиенту")
            return
    else:
        title = raw
    if len(title) < 2:
        await send_screen(message, "Напиши задачу: /addtask Позвонить Ивану\nС датой: /addtask 2026-12-23 14:00 | Позвонить Ивану")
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


@router.message(Command("tasks"))
@router.message(F.text == "📋 Мои задачи")
@router.message(F.text == "✅ Задачи")
async def tasks_handler(message: Message) -> None:
    if message.from_user is None:
        return
    async with SessionFactory() as session:
        tasks = await list_tasks(session, message.from_user.id)
        context = await get_active_membership(session, message.from_user.id)
    if not tasks:
        await send_screen(message, "🎉 Активных задач нет. Добавить: /addtask Название")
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
        lines.append(f"#{task.id} · {task.title} · {due}{repeat_text}")
    lines.append("\nЗавершить: /done ID")
    await send_screen(message, "\n".join(lines))


@router.message(Command("done"))
async def done_task_handler(message: Message) -> None:
    if message.from_user is None:
        return
    raw_id = (message.text or "").partition(" ")[2].strip()
    if not raw_id.isdigit():
        await send_screen(message, "Укажи номер задачи: /done 3")
        return
    async with SessionFactory() as session:
        completed = await complete_task(session, message.from_user.id, int(raw_id))
    await send_screen(message, "✅ Задача выполнена." if completed else "Задача не найдена или у тебя нет доступа.")

@router.message(Command("edittask"))
async def edit_task_handler(message: Message) -> None:
    if message.from_user is None:
        return
    parts = [part.strip() for part in (message.text or "").partition(" ")[2].split("|")]
    if len(parts) != 3 or not parts[0].isdigit():
        await send_screen(message, 
            "Формат: /edittask ID | Новое название | YYYY-MM-DD HH:MM\n"
            "Убрать срок: /edittask ID | Новое название | без срока"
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

@router.message(Command("addrecurring"))
async def add_recurring_task_handler(message: Message) -> None:
    if message.from_user is None:
        return
    parts = [part.strip() for part in (message.text or "").partition(" ")[2].split("|")]
    if len(parts) != 3:
        await send_screen(message, 
            "Формат: /addrecurring weekly 2026-12-23 14:00 | Позвонить клиенту | 2027-03-01\n"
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
