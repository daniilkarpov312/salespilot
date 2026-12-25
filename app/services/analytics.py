from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import false, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Client, Deal, Pipeline, Task
from app.services.accounts import get_active_membership
from app.services.permissions import has_permission


async def get_dashboard_stats(
    session: AsyncSession, telegram_id: int, pipeline_id: int | None = None
) -> dict | None:
    context = await get_active_membership(session, telegram_id)
    if context is None:
        return None
    user, membership, organization = context
    if not (has_permission(membership, "analytics.view_own") or has_permission(membership, "analytics.view")):
        return None

    client_filter = [
        Client.organization_id == organization.id,
        Client.is_archived.is_(False),
    ]
    if has_permission(membership, "clients.view_all"):
        pass
    elif has_permission(membership, "clients.view_own"):
        client_filter.append(Client.owner_user_id == user.id)
    else:
        client_filter.append(false())
    clients_count = await session.scalar(
        select(func.count()).select_from(Client).where(*client_filter)
    )

    selected_pipeline = None
    if pipeline_id is not None:
        selected_pipeline = (await session.execute(select(Pipeline).where(
            Pipeline.id == pipeline_id, Pipeline.organization_id == organization.id
        ))).scalar_one_or_none()
        if selected_pipeline is None:
            return None
    deal_filter = [Deal.organization_id == organization.id]
    if pipeline_id is not None:
        deal_filter.append(Deal.pipeline_id == pipeline_id)
    if has_permission(membership, "deals.view_all"):
        pass
    elif has_permission(membership, "deals.view_own"):
        deal_filter.append(Deal.owner_user_id == user.id)
    else:
        deal_filter.append(false())
    deals_count = await session.scalar(
        select(func.count()).select_from(Deal).where(*deal_filter)
    )
    funnel_result = await session.execute(
        select(
            Deal.stage,
            func.count(),
            func.coalesce(func.sum(Deal.amount_minor), 0),
        ).where(*deal_filter).group_by(Deal.stage)
    )
    funnel_totals = {
        key: {"count": count, "amount": amount}
        for key, count, amount in funnel_result.all()
    }
    funnel = [
        {
            "key": item["key"],
            "label": item["label"],
            "count": funnel_totals.get(item["key"], {}).get("count", 0),
            "amount": (funnel_totals.get(item["key"], {}).get("amount", 0) or 0) / 100,
        }
        for item in ((selected_pipeline.stages if selected_pipeline else organization.pipeline_stages) or [])
    ]

    won_filter = [*deal_filter, Deal.stage == "won"]
    won_count = await session.scalar(
        select(func.count()).select_from(Deal).where(*won_filter)
    )
    won_sum = await session.scalar(
        select(func.coalesce(func.sum(Deal.amount_minor), 0)).where(*won_filter)
    )

    task_filter = [Task.organization_id == organization.id, Task.status == "open"]
    if has_permission(membership, "tasks.view_all"):
        pass
    elif has_permission(membership, "tasks.view_own"):
        task_filter.append(Task.owner_user_id == user.id)
    else:
        task_filter.append(false())
    open_tasks = await session.scalar(
        select(func.count()).select_from(Task).where(*task_filter)
    )

    zone = ZoneInfo(user.timezone or "UTC")
    now_local = datetime.now(zone)
    today_start = datetime.combine(now_local.date(), time.min, tzinfo=zone).astimezone(timezone.utc)
    tomorrow_start = (datetime.combine(now_local.date(), time.min, tzinfo=zone) + timedelta(days=1)).astimezone(timezone.utc)
    due_today = await session.scalar(
        select(func.count()).select_from(Task).where(
            *task_filter,
            Task.due_at >= today_start,
            Task.due_at < tomorrow_start,
        )
    )
    overdue = await session.scalar(
        select(func.count()).select_from(Task).where(
            *task_filter,
            Task.due_at.is_not(None),
            Task.due_at < datetime.now(timezone.utc),
        )
    )
    conversion = round((won_count or 0) * 100 / deals_count) if deals_count else 0
    return {
        "organization": organization.name,
        "pipeline": selected_pipeline.name if selected_pipeline else None,
        "clients": clients_count or 0,
        "deals": deals_count or 0,
        "funnel": funnel,
        "won": won_count or 0,
        "won_amount": (won_sum or 0) / 100,
        "conversion": conversion,
        "open_tasks": open_tasks or 0,
        "due_today": due_today or 0,
        "overdue": overdue or 0,
        "timezone": user.timezone or "UTC",
    }
