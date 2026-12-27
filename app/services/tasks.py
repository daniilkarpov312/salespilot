from calendar import monthrange
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Activity, Client, Task
from app.services.accounts import get_active_membership
from app.services.permissions import has_permission


RECURRENCE_RULES = {"none", "daily", "weekly", "monthly"}


def _next_due_date(value: datetime, rule: str) -> datetime:
    if rule == "daily":
        return value + timedelta(days=1)
    if rule == "weekly":
        return value + timedelta(weeks=1)
    if rule == "monthly":
        year = value.year + (1 if value.month == 12 else 0)
        month = 1 if value.month == 12 else value.month + 1
        day = min(value.day, monthrange(year, month)[1])
        return value.replace(year=year, month=month, day=day)
    raise ValueError("Неизвестный период повторения задачи.")


async def create_task(
    session: AsyncSession,
    telegram_id: int,
    title: str,
    due_at: datetime | None = None,
    recurrence_rule: str = "none",
    recurrence_until: date | None = None,
    client_id: int | None = None,
) -> Task:
    row = await get_active_membership(session, telegram_id)
    if row is None:
        raise ValueError("Сначала выполните /start.")
    user, membership, _ = row
    clean_title = title.strip()
    if not 2 <= len(clean_title) <= 200:
        raise ValueError("Название задачи должно содержать от 2 до 200 символов.")
    if recurrence_rule not in RECURRENCE_RULES:
        raise ValueError("Повторение может быть daily, weekly или monthly.")
    if recurrence_rule == "none" and recurrence_until is not None:
        raise ValueError("Для даты окончания укажи период повторения.")
    if recurrence_rule != "none" and (due_at is None or recurrence_until is None):
        raise ValueError("Для повторяющейся задачи нужны срок и дата окончания.")
    if recurrence_rule != "none" and due_at is not None and recurrence_until is not None:
        local_due = due_at
        if local_due.tzinfo is None:
            local_due = local_due.replace(tzinfo=timezone.utc)
        try:
            local_due = local_due.astimezone(ZoneInfo(user.timezone))
        except ZoneInfoNotFoundError:
            local_due = local_due.astimezone(timezone.utc)
        if recurrence_until < local_due.date():
            raise ValueError("Дата окончания повторения не может быть раньше первого срока.")
    if not has_permission(membership, "tasks.create"):
        raise PermissionError("У вашей роли нет права создавать задачи.")
    linked_client = None
    if client_id is not None:
        if not (has_permission(membership, "clients.view_own") or has_permission(membership, "clients.view_all")):
            raise PermissionError("У твоей роли нет права связывать задачу с клиентом.")
        client_query = select(Client).where(
            Client.id == client_id,
            Client.organization_id == membership.organization_id,
            Client.is_archived.is_(False),
        )
        if not has_permission(membership, "clients.view_all"):
            client_query = client_query.where(Client.owner_user_id == user.id)
        linked_client = (await session.execute(client_query)).scalar_one_or_none()
        if linked_client is None:
            raise ValueError("Клиент не найден или нет доступа.")
    task = Task(
        organization_id=membership.organization_id,
        owner_user_id=user.id,
        client_id=linked_client.id if linked_client else None,
        title=clean_title,
        due_at=due_at,
        recurrence_rule=recurrence_rule,
        recurrence_until=recurrence_until,
    )
    session.add(task)
    await session.flush()
    session.add(Activity(
        organization_id=membership.organization_id,
        actor_user_id=user.id,
        task_id=task.id,
        client_id=linked_client.id if linked_client else None,
        action="task.created",
        details=(
            f"Создана задача по клиенту #{linked_client.id}: {task.title}"
            if linked_client else f"Создана задача: {task.title}"
        ),
    ))
    await session.commit()
    return task


async def list_tasks(session: AsyncSession, telegram_id: int, limit: int = 20) -> list[Task]:
    row = await get_active_membership(session, telegram_id)
    if row is None:
        return []
    user, membership, _ = row
    if not (has_permission(membership, "tasks.view_own") or has_permission(membership, "tasks.view_all")):
        return []
    query = select(Task).where(
        Task.organization_id == membership.organization_id,
        Task.status == "open",
    )
    if not has_permission(membership, "tasks.view_all"):
        query = query.where(Task.owner_user_id == user.id)
    result = await session.execute(query.order_by(Task.due_at.is_(None), Task.due_at, Task.id.desc()).limit(limit))
    return list(result.scalars().all())


async def list_client_tasks(
    session: AsyncSession,
    telegram_id: int,
    client_id: int,
    limit: int = 5,
) -> list[Task]:
    context = await get_active_membership(session, telegram_id)
    if context is None:
        return []
    user, membership, organization = context
    if not (has_permission(membership, "clients.view_own") or has_permission(membership, "clients.view_all")):
        return []
    if not (has_permission(membership, "tasks.view_own") or has_permission(membership, "tasks.view_all")):
        return []

    client_query = select(Client.id).where(
        Client.id == client_id,
        Client.organization_id == organization.id,
        Client.is_archived.is_(False),
    )
    if not has_permission(membership, "clients.view_all"):
        client_query = client_query.where(Client.owner_user_id == user.id)
    if (await session.execute(client_query)).scalar_one_or_none() is None:
        return []

    query = select(Task).where(
        Task.organization_id == organization.id,
        Task.client_id == client_id,
        Task.status == "open",
    )
    if not has_permission(membership, "tasks.view_all"):
        query = query.where(Task.owner_user_id == user.id)
    result = await session.execute(
        query.order_by(Task.due_at.is_(None), Task.due_at, Task.id.desc()).limit(max(1, min(limit, 20)))
    )
    return list(result.scalars().all())


async def complete_task(session: AsyncSession, telegram_id: int, task_id: int) -> bool:
    row = await get_active_membership(session, telegram_id)
    if row is None:
        return False
    user, membership, organization = row
    query = select(Task).where(
        Task.id == task_id,
        Task.organization_id == membership.organization_id,
        Task.status == "open",
    )
    if not has_permission(membership, "tasks.complete_all"):
        if not has_permission(membership, "tasks.complete_own"):
            return False
        query = query.where(Task.owner_user_id == user.id)
    task = (await session.execute(query)).scalar_one_or_none()
    if task is None:
        return False
    task.status = "done"
    if (
        task.recurrence_rule in {"daily", "weekly", "monthly"}
        and task.due_at is not None
        and task.recurrence_until is not None
    ):
        due_value = task.due_at
        if due_value.tzinfo is None:
            due_value = due_value.replace(tzinfo=timezone.utc)
        try:
            zone = ZoneInfo(user.timezone)
        except ZoneInfoNotFoundError:
            zone = ZoneInfo("UTC")
        next_due_local = _next_due_date(due_value.astimezone(zone), task.recurrence_rule)
        if next_due_local.date() <= task.recurrence_until:
            next_task = Task(
                organization_id=organization.id,
                owner_user_id=task.owner_user_id,
                client_id=task.client_id,
                title=task.title,
                due_at=next_due_local.astimezone(timezone.utc),
                recurrence_rule=task.recurrence_rule,
                recurrence_until=task.recurrence_until,
            )
            session.add(next_task)
            await session.flush()
            session.add(Activity(
                organization_id=organization.id,
                actor_user_id=user.id,
                task_id=next_task.id,
                action="task.recurring_created",
                details=f"Создан следующий повтор задачи: {task.title}",
            ))
    session.add(Activity(
        organization_id=membership.organization_id,
        actor_user_id=user.id,
        task_id=task.id,
        action="task.completed",
        details=f"Выполнена задача #{task.id}: {task.title}",
    ))
    await session.commit()
    return True

async def update_task(
    session: AsyncSession,
    telegram_id: int,
    task_id: int,
    title: str | None = None,
    due_at: datetime | None = None,
    clear_due: bool = False,
) -> bool:
    if title is None and due_at is None and not clear_due:
        raise ValueError("Укажи новое название или срок задачи.")
    if title is not None:
        title = title.strip()
        if not 2 <= len(title) <= 200:
            raise ValueError("Название задачи должно содержать от 2 до 200 символов.")

    row = await get_active_membership(session, telegram_id)
    if row is None:
        return False
    user, membership, organization = row
    if not (has_permission(membership, "tasks.edit_own") or has_permission(membership, "tasks.edit_all")):
        raise PermissionError("У твоей роли нет права редактировать задачи.")

    query = select(Task).where(
        Task.id == task_id,
        Task.organization_id == organization.id,
        Task.status == "open",
    )
    if not has_permission(membership, "tasks.edit_all"):
        query = query.where(Task.owner_user_id == user.id)
    task = (await session.execute(query)).scalar_one_or_none()
    if task is None:
        return False

    if title is not None:
        task.title = title
    if clear_due:
        task.due_at = None
        task.reminded_at = None
        task.recurrence_rule = "none"
        task.recurrence_until = None
    elif due_at is not None:
        if task.recurrence_rule != "none" and task.recurrence_until is not None:
            local_due = due_at
            if local_due.tzinfo is None:
                local_due = local_due.replace(tzinfo=timezone.utc)
            try:
                local_due_date = local_due.astimezone(ZoneInfo(user.timezone or "UTC")).date()
            except ZoneInfoNotFoundError:
                local_due_date = local_due.astimezone(timezone.utc).date()
            if local_due_date > task.recurrence_until:
                raise ValueError("Новый срок повторяющейся задачи не может быть позже даты окончания повторения.")
        task.due_at = due_at
        # A previously sent reminder belongs to the old deadline. Rescheduling
        # must make the task eligible for a reminder at its new deadline.
        task.reminded_at = None

    session.add(Activity(
        organization_id=organization.id,
        actor_user_id=user.id,
        task_id=task.id,
        action="task.updated",
        details=f"Обновлена задача #{task.id}: {task.title}",
    ))
    await session.commit()
    return True
