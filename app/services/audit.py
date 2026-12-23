from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Activity, Client, User
from app.services.accounts import get_active_membership
from app.services.permissions import has_permission


async def list_audit_events(
    session: AsyncSession, telegram_id: int, client_id: int | None = None, limit: int = 30
) -> list[tuple[Activity, User]]:
    context = await get_active_membership(session, telegram_id)
    if context is None:
        return []
    _, membership, organization = context
    if not has_permission(membership, "audit.view"):
        raise PermissionError("У твоей роли нет доступа к журналу действий.")
    query = (
        select(Activity, User)
        .join(User, User.id == Activity.actor_user_id)
        .where(Activity.organization_id == organization.id)
    )
    if client_id is not None:
        query = query.join(Client, Client.id == Activity.client_id).where(
            Activity.client_id == client_id,
            Client.organization_id == organization.id,
        )
        if not has_permission(membership, "clients.view_all"):
            query = query.where(Client.owner_user_id == membership.user_id)
    result = await session.execute(query.order_by(Activity.id.desc()).limit(limit))
    return list(result.all())
