from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Activity, Client, Deal, Task, User
from app.services.accounts import get_active_membership
from app.services.permissions import has_permission


async def list_audit_events(
    session: AsyncSession, telegram_id: int, client_id: int | None = None, limit: int = 30
) -> list[tuple[Activity, User]]:
    context = await get_active_membership(session, telegram_id)
    if context is None:
        return []
    user, membership, organization = context
    if not has_permission(membership, "audit.view"):
        raise PermissionError("У твоей роли нет доступа к журналу действий.")
    query = (
        select(Activity, User)
        .join(User, User.id == Activity.actor_user_id)
        .outerjoin(Client, and_(Client.id == Activity.client_id, Client.organization_id == organization.id))
        .outerjoin(Deal, and_(Deal.id == Activity.deal_id, Deal.organization_id == organization.id))
        .outerjoin(Task, and_(Task.id == Activity.task_id, Task.organization_id == organization.id))
        .where(Activity.organization_id == organization.id)
    )
    if client_id is not None:
        if not (
            has_permission(membership, "clients.view_all")
            or has_permission(membership, "clients.view_own")
        ):
            return []
        query = query.where(
            Activity.client_id == client_id,
            Client.organization_id == organization.id,
        )
        if not has_permission(membership, "clients.view_all"):
            query = query.where(Client.owner_user_id == user.id)

    client_actions = Activity.action.like("client.%")
    if not has_permission(membership, "clients.view_all"):
        if has_permission(membership, "clients.view_own"):
            query = query.where(or_(
                ~client_actions,
                and_(client_actions, Client.owner_user_id == user.id),
            ))
        else:
            query = query.where(~client_actions)

    deal_actions = Activity.action.like("deal.%")
    if not has_permission(membership, "deals.view_all"):
        if has_permission(membership, "deals.view_own"):
            query = query.where(or_(
                ~deal_actions,
                and_(deal_actions, Deal.owner_user_id == user.id),
            ))
        else:
            query = query.where(~deal_actions)

    task_actions = Activity.action.like("task.%")
    if not has_permission(membership, "tasks.view_all"):
        if has_permission(membership, "tasks.view_own"):
            query = query.where(or_(
                ~task_actions,
                and_(task_actions, Task.owner_user_id == user.id),
            ))
        else:
            query = query.where(~task_actions)

    target_actions = Activity.action.like("sales_target.%")
    if not has_permission(membership, "targets.view_all"):
        if has_permission(membership, "targets.view_own"):
            query = query.where(or_(
                ~target_actions,
                and_(target_actions, Activity.target_user_id == user.id),
            ))
        else:
            query = query.where(~target_actions)

    target_actions = Activity.action.like("sales_target.%")
    if not has_permission(membership, "targets.view_all"):
        if has_permission(membership, "targets.view_own"):
            query = query.where(or_(
                ~target_actions,
                and_(target_actions, Activity.target_user_id == user.id),
            ))
        else:
            query = query.where(~target_actions)
    result = await session.execute(query.order_by(Activity.id.desc()).limit(limit))
    return list(result.all())
