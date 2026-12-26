from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import false, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Client, Deal, Pipeline, Task, User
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


_RU_MONTHS = [
    "янв", "фев", "мар", "апр", "май", "июн",
    "июл", "авг", "сен", "окт", "ноя", "дек",
]


def _month_window(months: int) -> tuple[datetime, datetime, list[datetime]]:
    count = max(3, min(months, 24))
    now = datetime.now(timezone.utc)
    current = datetime(now.year, now.month, 1, tzinfo=timezone.utc)
    month_starts = []
    for offset in range(count - 1, -1, -1):
        index = current.year * 12 + current.month - 1 - offset
        year, month_index = divmod(index, 12)
        month_starts.append(datetime(year, month_index + 1, 1, tzinfo=timezone.utc))
    end_index = current.year * 12 + current.month
    end_year, end_month_index = divmod(end_index, 12)
    end = datetime(end_year, end_month_index + 1, 1, tzinfo=timezone.utc)
    return month_starts[0], end, month_starts


async def _analytics_deal_scope(
    session: AsyncSession, telegram_id: int, pipeline_id: int | None
):
    context = await get_active_membership(session, telegram_id)
    if context is None:
        return None
    user, membership, organization = context
    if not (
        has_permission(membership, "analytics.view")
        or has_permission(membership, "analytics.view_own")
    ):
        return None
    if pipeline_id is not None:
        selected = await session.scalar(select(Pipeline.id).where(
            Pipeline.id == pipeline_id,
            Pipeline.organization_id == organization.id,
        ))
        if selected is None:
            return None
    filters = [Deal.organization_id == organization.id]
    if pipeline_id is not None:
        filters.append(Deal.pipeline_id == pipeline_id)
    if has_permission(membership, "deals.view_all"):
        pass
    elif has_permission(membership, "deals.view_own"):
        filters.append(Deal.owner_user_id == user.id)
    else:
        return None
    return user, membership, organization, filters


async def get_conversion_trend(
    session: AsyncSession,
    telegram_id: int,
    months: int = 6,
    pipeline_id: int | None = None,
) -> list[dict] | None:
    scope = await _analytics_deal_scope(session, telegram_id, pipeline_id)
    if scope is None:
        return None
    _user, _membership, _organization, filters = scope
    start, end, month_starts = _month_window(months)
    result = await session.execute(
        select(Deal.closed_at, Deal.stage, Deal.amount_minor).where(
            *filters,
            Deal.closed_at.is_not(None),
            Deal.closed_at >= start,
            Deal.closed_at < end,
            Deal.stage.in_({"won", "lost"}),
        )
    )
    totals = {
        item.strftime("%Y-%m"): {"month": item, "won": 0, "lost": 0, "won_amount": 0}
        for item in month_starts
    }
    for closed_at, stage, amount_minor in result.all():
        key = closed_at.strftime("%Y-%m")
        bucket = totals.get(key)
        if bucket is None:
            continue
        bucket[stage] += 1
        if stage == "won":
            bucket["won_amount"] += amount_minor or 0
    trend = []
    for key, bucket in totals.items():
        closed = bucket["won"] + bucket["lost"]
        month = bucket["month"]
        trend.append({
            "month": f"{_RU_MONTHS[month.month - 1]} {month.year}",
            "won": bucket["won"],
            "lost": bucket["lost"],
            "closed": closed,
            "conversion": round(bucket["won"] * 100 / closed) if closed else 0,
            "won_amount": bucket["won_amount"] / 100,
        })
    return trend


async def get_team_sales_report(
    session: AsyncSession,
    telegram_id: int,
    months: int = 6,
    pipeline_id: int | None = None,
) -> list[dict] | None:
    scope = await _analytics_deal_scope(session, telegram_id, pipeline_id)
    if scope is None:
        return None
    _user, _membership, _organization, filters = scope
    start, end, _month_starts = _month_window(months)
    result = await session.execute(
        select(
            User.id,
            User.first_name,
            User.username,
            Deal.stage,
            Deal.amount_minor,
        )
        .join(User, User.id == Deal.owner_user_id)
        .where(
            *filters,
            Deal.closed_at.is_not(None),
            Deal.closed_at >= start,
            Deal.closed_at < end,
            Deal.stage.in_({"won", "lost"}),
        )
    )
    totals: dict[int, dict] = {}
    for user_id, first_name, username, stage, amount_minor in result.all():
        row = totals.setdefault(user_id, {
            "user_id": user_id,
            "name": first_name or username or f"Сотрудник #{user_id}",
            "won": 0,
            "lost": 0,
            "won_amount": 0,
        })
        row[stage] += 1
        if stage == "won":
            row["won_amount"] += amount_minor or 0
    report = []
    for row in totals.values():
        closed = row["won"] + row["lost"]
        report.append({
            **row,
            "closed": closed,
            "conversion": round(row["won"] * 100 / closed) if closed else 0,
            "won_amount": row["won_amount"] / 100,
        })
    return sorted(report, key=lambda item: (-item["won_amount"], item["name"].casefold()))
