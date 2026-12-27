from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Client, Deal, Task
from app.services.accounts import get_active_membership
from app.services.permissions import has_permission


async def get_my_day_items(
    session: AsyncSession,
    telegram_id: int,
    now: datetime | None = None,
    limit: int = 10,
) -> dict | None:
    """Return the current user's overdue/today tasks and client follow-ups.

    The view is intentionally personal even when the member can see the whole
    organization: it only includes records owned by the active user.
    """
    context = await get_active_membership(session, telegram_id)
    if context is None:
        return None
    user, membership, organization = context

    try:
        zone = ZoneInfo(user.timezone or "UTC")
    except ZoneInfoNotFoundError:
        zone = ZoneInfo("UTC")

    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    local_now = current.astimezone(zone)
    local_start = datetime.combine(local_now.date(), time.min, tzinfo=zone)
    local_end = datetime.combine(local_now.date() + timedelta(days=1), time.min, tzinfo=zone)
    start_utc = local_start.astimezone(timezone.utc)
    end_utc = local_end.astimezone(timezone.utc)

    tasks: list[Task] = []
    if has_permission(membership, "tasks.view_own") or has_permission(membership, "tasks.view_all"):
        result = await session.execute(
            select(Task).where(
                Task.organization_id == organization.id,
                Task.owner_user_id == user.id,
                Task.status == "open",
                Task.due_at.is_not(None),
                Task.due_at < end_utc,
            ).order_by(Task.due_at, Task.id).limit(max(1, min(limit, 25)))
        )
        tasks = list(result.scalars().all())

    deals_due_followup: list[Deal] = []
    if has_permission(membership, "deals.view_own") or has_permission(membership, "deals.view_all"):
        result = await session.execute(
            select(Deal).where(
                Deal.organization_id == organization.id,
                Deal.owner_user_id == user.id,
                Deal.closed_at.is_(None),
                Deal.next_contact_at.is_not(None),
                Deal.next_contact_at < end_utc,
            ).order_by(Deal.next_contact_at, Deal.id).limit(max(1, min(limit, 25)))
        )
        deals_due_followup = list(result.scalars().all())

    deals_without_next_step: list[Deal] = []
    if has_permission(membership, "deals.view_own") or has_permission(membership, "deals.view_all"):
        deal_query = select(Deal).where(
            Deal.organization_id == organization.id,
            Deal.owner_user_id == user.id,
            Deal.closed_at.is_(None),
            Deal.next_contact_at.is_(None),
            (Deal.next_step.is_(None) | (Deal.next_step == "")),
            Deal.next_contact_at.is_(None),
        ).order_by(Deal.created_at, Deal.id).limit(max(1, min(limit, 25)))
        result = await session.execute(deal_query)
        deals_without_next_step = list(result.scalars().all())

    followups: list[Client] = []
    if has_permission(membership, "clients.view_own") or has_permission(membership, "clients.view_all"):
        result = await session.execute(
            select(Client).where(
                Client.organization_id == organization.id,
                Client.owner_user_id == user.id,
                Client.is_archived.is_(False),
                Client.next_contact_at.is_not(None),
                Client.next_contact_at < end_utc,
            ).order_by(Client.next_contact_at, Client.id).limit(max(1, min(limit, 25)))
        )
        followups = list(result.scalars().all())

    return {
        "timezone": zone.key,
        "local_date": local_now.date(),
        "start_utc": start_utc,
        "end_utc": end_utc,
        "tasks": tasks,
        "followups": followups,
        "deals_without_next_step": deals_without_next_step,
        "deals_due_followup": deals_due_followup,
        "can_view_deals": (
            has_permission(membership, "deals.view_own")
            or has_permission(membership, "deals.view_all")
        ),
        "can_complete_tasks": (
            has_permission(membership, "tasks.complete_own")
            or has_permission(membership, "tasks.complete_all")
        ),
        "can_view_clients": (
            has_permission(membership, "clients.view_own")
            or has_permission(membership, "clients.view_all")
        ),
    }
