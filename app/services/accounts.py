from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Membership, Organization, User


async def get_or_create_user(session: AsyncSession, telegram_user) -> tuple[User, Organization]:
    result = await session.execute(select(User).where(User.telegram_id == telegram_user.id))
    user = result.scalar_one_or_none()
    if user is None:
        user = User(
            telegram_id=telegram_user.id,
            username=telegram_user.username,
            first_name=telegram_user.first_name or "",
        )
        session.add(user)
        await session.flush()

    membership_result = await session.execute(
        select(Membership).where(Membership.user_id == user.id, Membership.is_active.is_(True))
        .order_by(Membership.id)
    )
    membership = membership_result.scalars().first()
    if membership is None:
        organization = Organization(name=f"{user.first_name or 'Моё'} — личное пространство")
        session.add(organization)
        await session.flush()
        session.add(Membership(
            user_id=user.id,
            organization_id=organization.id,
            role="owner",
            can_view_all_clients=True,
            can_manage_team=True,
        ))
    else:
        organization_result = await session.execute(
            select(Organization).where(Organization.id == membership.organization_id)
        )
        organization = organization_result.scalar_one()
    await session.commit()
    return user, organization


async def get_membership(session: AsyncSession, telegram_id: int):
    result = await session.execute(
        select(User, Membership, Organization)
        .join(Membership, Membership.user_id == User.id)
        .join(Organization, Organization.id == Membership.organization_id)
        .where(User.telegram_id == telegram_id, Membership.is_active.is_(True))
        .order_by(Membership.id)
    )
    return result.first()
