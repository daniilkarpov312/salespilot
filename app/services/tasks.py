from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Activity, Task
from app.services.accounts import get_active_membership
from app.services.permissions import has_permission


async def create_task(session: AsyncSession, telegram_id: int, title: str,
                      due_at: datetime | None = None) -> Task:
    row = await get_active_membership(session, telegram_id)
    if row is None:
        raise ValueError("Сначала выполните /start.")
    user, membership, _ = row
    if not has_permission(membership, "tasks.create"):
        raise PermissionError("У вашей роли нет права создавать задачи.")
    task = Task(
        organization_id=membership.organization_id,
        owner_user_id=user.id,
        title=title.strip(),
        due_at=due_at,
    )
    session.add(task)
    await session.flush()
    session.add(Activity(
        organization_id=membership.organization_id,
        actor_user_id=user.id,
        action="task.created",
        details=f"Создана задача: {task.title}",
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


async def complete_task(session: AsyncSession, telegram_id: int, task_id: int) -> bool:
    row = await get_active_membership(session, telegram_id)
    if row is None:
        return False
    user, membership, _ = row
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
    session.add(Activity(
        organization_id=membership.organization_id,
        actor_user_id=user.id,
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
    elif due_at is not None:
        task.due_at = due_at

    session.add(Activity(
        organization_id=organization.id,
        actor_user_id=user.id,
        action="task.updated",
        details=f"Обновлена задача #{task.id}: {task.title}",
    ))
    await session.commit()
    return True
