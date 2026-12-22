from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Activity, Client, Deal, Membership, User
from app.services.permissions import has_permission


async def create_deal(session: AsyncSession, telegram_id: int, client_id: int, title: str,
                      amount_minor: int, currency: str = "RUB") -> Deal:
    row = (await session.execute(
        select(User, Membership)
        .join(Membership, Membership.user_id == User.id)
        .where(User.telegram_id == telegram_id, Membership.is_active.is_(True))
        .order_by(Membership.id)
    )).first()
    if row is None:
        raise ValueError("Сначала выполните /start.")
    user, membership = row
    if not has_permission(membership, "deals.create"):
        raise PermissionError("У вашей роли нет права создавать сделки.")
    client = (await session.execute(
        select(Client).where(
            Client.id == client_id,
            Client.organization_id == membership.organization_id,
            Client.is_archived.is_(False),
        )
    )).scalar_one_or_none()
    if client is None:
        raise ValueError("Клиент не найден в вашем рабочем пространстве.")
    if not has_permission(membership, "clients.view_all") and client.owner_user_id != user.id:
        raise PermissionError("Нельзя создать сделку для чужого клиента.")
    deal = Deal(
        organization_id=membership.organization_id,
        client_id=client.id,
        owner_user_id=user.id,
        title=title.strip(),
        amount_minor=amount_minor,
        currency=currency,
    )
    session.add(deal)
    await session.flush()
    session.add(Activity(
        organization_id=membership.organization_id,
        actor_user_id=user.id,
        client_id=client.id,
        action="deal.created",
        details=f"Создана сделка #{deal.id}: {deal.title}",
    ))
    await session.commit()
    return deal


async def list_deals(session: AsyncSession, telegram_id: int, limit: int = 20) -> list[Deal]:
    row = (await session.execute(
        select(User, Membership)
        .join(Membership, Membership.user_id == User.id)
        .where(User.telegram_id == telegram_id, Membership.is_active.is_(True))
        .order_by(Membership.id)
    )).first()
    if row is None:
        return []
    user, membership = row
    if not (has_permission(membership, "deals.view_own") or has_permission(membership, "deals.view_all")):
        return []
    query = select(Deal).where(Deal.organization_id == membership.organization_id)
    if not has_permission(membership, "deals.view_all"):
        query = query.where(Deal.owner_user_id == user.id)
    result = await session.execute(query.order_by(Deal.id.desc()).limit(limit))
    return list(result.scalars().all())
