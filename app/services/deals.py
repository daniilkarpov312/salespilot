from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Activity, Client, Deal, Pipeline
from app.services.accounts import get_active_membership
from app.services.permissions import has_permission
from app.services.pipelines import get_default_pipeline


async def create_deal(session: AsyncSession, telegram_id: int, client_id: int, title: str,
                      amount_minor: int, currency: str = "RUB", pipeline_id: int | None = None) -> Deal:
    row = await get_active_membership(session, telegram_id)
    if row is None:
        raise ValueError("Сначала выполните /start.")
    user, membership, organization = row
    clean_title = title.strip()
    clean_currency = currency.strip().upper()
    if not 2 <= len(clean_title) <= 200:
        raise ValueError("Название сделки должно содержать от 2 до 200 символов.")
    if isinstance(amount_minor, bool) or not isinstance(amount_minor, int):
        raise ValueError("Сумма сделки должна быть целым количеством копеек.")
    if amount_minor < 0 or amount_minor > 200_000_000_000:
        raise ValueError("Сумма сделки должна быть от 0 до 2 000 000 000 рублей.")
    if clean_currency != "RUB":
        raise ValueError("В первой версии SalesPilot сделки учитываются в рублях (RUB).")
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
    if pipeline_id is None:
        pipeline = await get_default_pipeline(session, organization)
    else:
        pipeline = (await session.execute(select(Pipeline).where(
            Pipeline.id == pipeline_id, Pipeline.organization_id == organization.id
        ))).scalar_one_or_none()
        if pipeline is None:
            raise ValueError("Воронка не найдена в вашем рабочем пространстве.")
    deal = Deal(
        organization_id=membership.organization_id,
        pipeline_id=pipeline.id,
        client_id=client.id,
        owner_user_id=user.id,
        title=clean_title,
        amount_minor=amount_minor,
        currency=clean_currency,
    )
    session.add(deal)
    await session.flush()
    session.add(Activity(
        organization_id=membership.organization_id,
        actor_user_id=user.id,
        client_id=client.id,
        deal_id=deal.id,
        action="deal.created",
        details=f"Создана сделка #{deal.id}: {deal.title}",
    ))
    await session.commit()
    return deal


async def list_deals(session: AsyncSession, telegram_id: int, limit: int = 20) -> list[Deal]:
    row = await get_active_membership(session, telegram_id)
    if row is None:
        return []
    user, membership, _ = row
    if not (has_permission(membership, "deals.view_own") or has_permission(membership, "deals.view_all")):
        return []
    query = select(Deal).where(Deal.organization_id == membership.organization_id)
    if not has_permission(membership, "deals.view_all"):
        query = query.where(Deal.owner_user_id == user.id)
    result = await session.execute(query.order_by(Deal.id.desc()).limit(limit))
    return list(result.scalars().all())


async def update_deal_stage(session: AsyncSession, telegram_id: int, deal_id: int,
                            stage: str, lost_reason: str | None = None) -> bool:
    row = await get_active_membership(session, telegram_id)
    if row is None:
        return False
    user, membership, organization = row
    query = select(Deal).where(
        Deal.id == deal_id,
        Deal.organization_id == membership.organization_id,
    )
    if not has_permission(membership, "deals.edit_all"):
        if not has_permission(membership, "deals.edit_own"):
            raise PermissionError("У вашей роли нет права изменять сделки.")
        query = query.where(Deal.owner_user_id == user.id)
    deal = (await session.execute(query)).scalar_one_or_none()
    if deal is None:
        return False
    pipeline = (await session.execute(select(Pipeline).where(
        Pipeline.id == deal.pipeline_id, Pipeline.organization_id == organization.id
    ))).scalar_one_or_none() if deal.pipeline_id is not None else await get_default_pipeline(session, organization)
    allowed_stages = {item["key"] for item in (pipeline.stages or [])}
    if stage not in allowed_stages:
        raise ValueError("Неизвестный этап сделки. Посмотри этапы её воронки.")
    clean_lost_reason = (lost_reason or "").strip()
    if stage == "lost" and not clean_lost_reason:
        raise ValueError("Для проигранной сделки укажи причину отказа.")
    if stage == "lost" and len(clean_lost_reason) > 2000:
        raise ValueError("Причина отказа не должна превышать 2000 символов.")
    previous_stage = deal.stage
    deal.stage = stage
    deal.lost_reason = clean_lost_reason if stage == "lost" else None
    if stage == "won":
        if previous_stage != "won" or deal.closed_at is None:
            deal.closed_at = datetime.now(timezone.utc)
    elif previous_stage == "won":
        deal.closed_at = None
    session.add(Activity(
        organization_id=membership.organization_id,
        actor_user_id=user.id,
        client_id=deal.client_id,
        deal_id=deal.id,
        action="deal.stage_changed",
        details=f"Сделка #{deal.id} переведена на этап {stage}",
    ))
    await session.commit()
    return True
