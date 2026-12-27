from datetime import date, datetime, timezone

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


async def update_deal_details(
    session: AsyncSession,
    telegram_id: int,
    deal_id: int,
    *,
    amount_minor: int | None = None,
    contact_person: str | None = None,
    next_step: str | None = None,
    next_contact_at: datetime | None = None,
    clear_next_contact_at: bool = False,
    proposal_sent_at: date | str | None = None,
) -> Deal | None:
    row = await get_active_membership(session, telegram_id)
    if row is None:
        return None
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
        return None
    if amount_minor is not None:
        if isinstance(amount_minor, bool) or not isinstance(amount_minor, int) or not 0 <= amount_minor <= 200_000_000_000:
            raise ValueError("Сумма должна быть от 0 до 2 000 000 000 рублей.")
        deal.amount_minor = amount_minor
    if contact_person is not None:
        clean = contact_person.strip()
        if len(clean) > 160:
            raise ValueError("Имя контактного лица не должно превышать 160 символов.")
        deal.contact_person = clean or None
    if next_step is not None:
        clean = next_step.strip()
        if len(clean) > 1000:
            raise ValueError("Следующий шаг не должен превышать 1000 символов.")
        deal.next_step = clean or None
    activity_action = "deal.details_updated"
    activity_details = f"Обновлены данные сделки #{deal.id}"
    if next_contact_at is not None:
        if next_contact_at.tzinfo is None or next_contact_at.utcoffset() is None:
            raise ValueError("Дата следующего контакта должна содержать часовой пояс.")
        deal.next_contact_at = next_contact_at.astimezone(timezone.utc)
        deal.next_contact_reminded_at = None
        activity_action = "deal.followup_scheduled"
        activity_details = (
            f"Следующий контакт назначен: "
            f"{deal.next_contact_at:%d.%m.%Y %H:%M} UTC"
        )
    elif clear_next_contact_at:
        deal.next_contact_at = None
        deal.next_contact_reminded_at = None
        activity_action = "deal.followup_cleared"
        activity_details = "Дата следующего контакта удалена."
    if proposal_sent_at is not None:
        if isinstance(proposal_sent_at, str):
            raw = proposal_sent_at.strip()
            try:
                parsed_date = date.fromisoformat(raw) if raw else None
            except ValueError as exc:
                raise ValueError("Укажи дату в формате ГГГГ-ММ-ДД, например 2026-12-26.") from exc
        elif isinstance(proposal_sent_at, date):
            parsed_date = proposal_sent_at
        else:
            raise ValueError("Некорректная дата отправки предложения.")
        deal.proposal_sent_at = parsed_date
    session.add(Activity(
        organization_id=organization.id,
        actor_user_id=user.id,
        client_id=deal.client_id,
        deal_id=deal.id,
        action=activity_action,
        details=activity_details,
    ))
    await session.commit()
    return deal


async def get_deal(session: AsyncSession, telegram_id: int, deal_id: int) -> Deal | None:
    row = await get_active_membership(session, telegram_id)
    if row is None:
        return None
    user, membership, organization = row
    if not (has_permission(membership, "deals.view_own") or has_permission(membership, "deals.view_all")):
        return None
    query = select(Deal).where(
        Deal.id == deal_id,
        Deal.organization_id == organization.id,
    )
    if not has_permission(membership, "deals.view_all"):
        query = query.where(Deal.owner_user_id == user.id)
    return (await session.execute(query)).scalar_one_or_none()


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


async def list_deal_history(session: AsyncSession, telegram_id: int, deal_id: int, limit: int = 30) -> list[Activity]:
    # Enforce the same organization and owner visibility rules as the deal card.
    deal = await get_deal(session, telegram_id, deal_id)
    if deal is None:
        return []
    result = await session.execute(
        select(Activity).where(
            Activity.organization_id == deal.organization_id,
            Activity.deal_id == deal.id,
        ).order_by(Activity.created_at.desc(), Activity.id.desc()).limit(max(1, min(limit, 100)))
    )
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
    if stage != deal.stage:
        requirements = (pipeline.stage_requirements or {}).get(stage, [])
        if requirements:
            client = (await session.execute(select(Client).where(
                Client.id == deal.client_id,
                Client.organization_id == membership.organization_id,
            ))).scalar_one_or_none()
            values = {
                "amount": deal.amount_minor > 0,
                "contact_person": bool((deal.contact_person or (client.contact_name if client else None) or "").strip()),
                "next_step": bool((deal.next_step or "").strip()),
                "proposal_sent_at": deal.proposal_sent_at is not None,
                "client_phone": bool((client.phone if client else None) and (client.phone or "").strip()),
                "client_email": bool((client.email if client else None) and (client.email or "").strip()),
            }
            from app.services.pipelines import STAGE_REQUIREMENT_FIELDS
            missing = [STAGE_REQUIREMENT_FIELDS[key] for key in requirements if not values.get(key, False)]
            if missing:
                raise ValueError("Перед переходом заполни обязательные поля: " + ", ".join(missing) + ". Нажми «✏️ Данные сделки» в меню сделок. Для телефона и email открой карточку клиента.")
    clean_lost_reason = (lost_reason or "").strip()
    if stage == "lost" and not clean_lost_reason:
        raise ValueError("Для проигранной сделки укажи причину отказа.")
    if stage == "lost" and len(clean_lost_reason) > 2000:
        raise ValueError("Причина отказа не должна превышать 2000 символов.")
    previous_stage = deal.stage
    deal.stage = stage
    deal.lost_reason = clean_lost_reason if stage == "lost" else None
    if stage in {"won", "lost"}:
        if previous_stage != stage or deal.closed_at is None:
            deal.closed_at = datetime.now(timezone.utc)
    elif previous_stage in {"won", "lost"}:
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
