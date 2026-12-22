from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Activity, Client, Membership, User
from app.services.permissions import has_permission


async def _member_context(session: AsyncSession, telegram_id: int):
    result = await session.execute(
        select(User, Membership).join(Membership, Membership.user_id == User.id)
        .where(User.telegram_id == telegram_id, Membership.is_active.is_(True))
        .order_by(Membership.id)
    )
    return result.first()


async def add_client(session: AsyncSession, telegram_id: int, name: str, phone: str | None = None,
                     client_type: str = "person", company_name: str | None = None) -> Client:
    row = await _member_context(session, telegram_id)
    if row is None:
        raise ValueError("Сначала выполните /start.")
    user, membership = row
    if not has_permission(membership, "clients.create"):
        raise PermissionError("У вашей роли нет права создавать клиентов.")
    if client_type not in {"person", "company"}:
        raise ValueError("Неизвестный тип клиента.")
    client = Client(
        organization_id=membership.organization_id,
        owner_user_id=user.id,
        client_type=client_type,
        name=name.strip(),
        phone=phone.strip() if phone else None,
        company_name=company_name.strip() if company_name else None,
    )
    session.add(client)
    await session.flush()
    session.add(Activity(
        organization_id=membership.organization_id,
        actor_user_id=user.id,
        client_id=client.id,
        action="client.created",
        details=f"Создан клиент: {client.name}",
    ))
    await session.commit()
    return client


async def list_clients(session: AsyncSession, telegram_id: int, limit: int = 10) -> list[Client]:
    row = await _member_context(session, telegram_id)
    if row is None:
        return []
    user, membership = row
    if not (has_permission(membership, "clients.view_own") or has_permission(membership, "clients.view_all")):
        return []
    query = select(Client).where(
        Client.organization_id == membership.organization_id,
        Client.is_archived.is_(False),
    )
    if not has_permission(membership, "clients.view_all"):
        query = query.where(Client.owner_user_id == user.id)
    result = await session.execute(query.order_by(Client.id.desc()).limit(limit))
    return list(result.scalars().all())


async def set_client_archived(session: AsyncSession, telegram_id: int, client_id: int,
                              archived: bool) -> bool:
    row = await _member_context(session, telegram_id)
    if row is None:
        return False
    user, membership = row
    if not has_permission(membership, "clients.archive"):
        raise PermissionError("У вашей роли нет права архивировать клиентов.")
    query = select(Client).where(
        Client.id == client_id,
        Client.organization_id == membership.organization_id,
        Client.is_archived.is_(not archived),
    )
    if not has_permission(membership, "clients.edit_all"):
        query = query.where(Client.owner_user_id == user.id)
    client = (await session.execute(query)).scalar_one_or_none()
    if client is None:
        return False
    client.is_archived = archived
    session.add(Activity(
        organization_id=membership.organization_id,
        actor_user_id=user.id,
        client_id=client.id,
        action="client.archived" if archived else "client.restored",
        details=f"{'В архив' if archived else 'Восстановлен'} клиент #{client.id}: {client.name}",
    ))
    await session.commit()
    return True
