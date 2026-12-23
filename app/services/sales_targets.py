from calendar import monthrange
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Activity, Deal, SalesTarget, User, Membership
from app.services.accounts import get_active_membership
from app.services.permissions import has_permission


def current_period(zone_name: str) -> tuple[date, date, datetime, datetime]:
    today = datetime.now(ZoneInfo(zone_name)).date()
    start = date(today.year, today.month, 1)
    end = date(today.year, today.month, monthrange(today.year, today.month)[1])
    start_utc = datetime.combine(start, time.min, tzinfo=ZoneInfo(zone_name)).astimezone(timezone.utc)
    next_utc = (
        datetime.combine(end + timedelta(days=1), time.min, tzinfo=ZoneInfo(zone_name))
        .astimezone(timezone.utc)
    )
    return start, end, start_utc, next_utc


async def set_sales_target(
    session: AsyncSession,
    telegram_id: int,
    amount_minor: int,
    target_telegram_id: int | None = None,
) -> SalesTarget:
    context = await get_active_membership(session, telegram_id)
    if context is None:
        raise ValueError("Сначала выполни /start.")
    actor, membership, organization = context
    if target_telegram_id is not None and (
        isinstance(target_telegram_id, bool)
        or not isinstance(target_telegram_id, int)
        or target_telegram_id <= 0
    ):
        raise ValueError("Некорректный Telegram ID сотрудника.")
    if isinstance(amount_minor, bool) or not isinstance(amount_minor, int):
        raise ValueError("Сумма плана должна быть целым количеством копеек.")
    if amount_minor < 0 or amount_minor > 100_000_000_000:
        raise ValueError("Проверь сумму плана.")
    target_id = target_telegram_id or telegram_id
    if target_id != telegram_id and not has_permission(membership, "targets.manage"):
        raise PermissionError("Только владелец или руководитель может задавать план другому сотруднику.")
    if target_id == telegram_id and not (
        has_permission(membership, "targets.set_own") or has_permission(membership, "targets.manage")
    ):
        raise PermissionError("У твоей роли нет права устанавливать план.")
    target_row = (await session.execute(
        select(User, Membership)
        .join(Membership, Membership.user_id == User.id)
        .where(
            User.telegram_id == target_id,
            Membership.organization_id == organization.id,
            Membership.is_active.is_(True),
        )
    )).first()
    if target_row is None:
        raise ValueError("Сотрудник не найден в этой организации.")
    target_user, _ = target_row
    start, end, _, _ = current_period(target_user.timezone or "UTC")
    target = (await session.execute(
        select(SalesTarget).where(
            SalesTarget.organization_id == organization.id,
            SalesTarget.user_id == target_user.id,
            SalesTarget.period_start == start,
        )
    )).scalar_one_or_none()
    if target is None:
        target = SalesTarget(
            organization_id=organization.id,
            user_id=target_user.id,
            period_start=start,
            period_end=end,
            amount_target_minor=amount_minor,
        )
        session.add(target)
    else:
        target.period_end = end
        target.amount_target_minor = amount_minor
    session.add(Activity(
        organization_id=organization.id,
        actor_user_id=actor.id,
        target_user_id=target_user.id,
        action="sales_target.set",
        # The audit feed is broader than target visibility. Do not expose
        # target amounts or the target member's identity through audit details.
        details=f"Обновлён месячный план на период {start:%Y-%m-%d}–{end:%Y-%m-%d}",
    ))
    await session.commit()
    return target


async def get_sales_target_progress(
    session: AsyncSession,
    telegram_id: int,
    target_telegram_id: int | None = None,
) -> dict | None:
    context = await get_active_membership(session, telegram_id)
    if context is None:
        return None
    _actor, membership, organization = context
    if target_telegram_id is not None and (
        isinstance(target_telegram_id, bool)
        or not isinstance(target_telegram_id, int)
        or target_telegram_id <= 0
    ):
        raise ValueError("Некорректный Telegram ID сотрудника.")
    target_id = target_telegram_id or telegram_id
    if target_id != telegram_id and not has_permission(membership, "targets.view_all"):
        raise PermissionError("У тебя нет права просматривать план другого сотрудника.")
    if target_id == telegram_id and not (
        has_permission(membership, "targets.view_own") or has_permission(membership, "targets.view_all")
    ):
        raise PermissionError("У твоей роли нет доступа к планам продаж.")
    target_row = (await session.execute(
        select(User, Membership)
        .join(Membership, Membership.user_id == User.id)
        .where(
            User.telegram_id == target_id,
            Membership.organization_id == organization.id,
            Membership.is_active.is_(True),
        )
    )).first()
    if target_row is None:
        raise ValueError("Сотрудник не найден в этой организации.")
    target_user, _ = target_row
    start, end, start_utc, next_utc = current_period(target_user.timezone or "UTC")
    target = (await session.execute(
        select(SalesTarget).where(
            SalesTarget.organization_id == organization.id,
            SalesTarget.user_id == target_user.id,
            SalesTarget.period_start == start,
        )
    )).scalar_one_or_none()
    deal_filter = [
        Deal.organization_id == organization.id,
        Deal.owner_user_id == target_user.id,
        Deal.stage == "won",
        Deal.closed_at >= start_utc,
        Deal.closed_at < next_utc,
    ]
    deals_count = await session.scalar(
        select(func.count()).select_from(Deal).where(*deal_filter)
    )
    sold_minor = await session.scalar(
        select(func.coalesce(func.sum(Deal.amount_minor), 0)).where(*deal_filter)
    )
    target_minor = target.amount_target_minor if target else 0
    progress = round((sold_minor or 0) * 100 / target_minor) if target_minor else 0
    return {
        "user": target_user.first_name or str(target_user.telegram_id),
        "period_start": start,
        "period_end": end,
        "target_minor": target_minor,
        "sold_minor": sold_minor or 0,
        "deals_count": deals_count or 0,
        "progress": progress,
    }
