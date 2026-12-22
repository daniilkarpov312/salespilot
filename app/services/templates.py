from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Activity, MessageTemplate
from app.services.accounts import get_active_membership
from app.services.permissions import has_permission


async def list_templates(session: AsyncSession, telegram_id: int) -> list[MessageTemplate]:
    context = await get_active_membership(session, telegram_id)
    if context is None:
        return []
    _, membership, organization = context
    if not (has_permission(membership, "templates.view") or has_permission(membership, "templates.manage")):
        return []
    result = await session.execute(
        select(MessageTemplate)
        .where(MessageTemplate.organization_id == organization.id)
        .order_by(MessageTemplate.id.desc())
        .limit(50)
    )
    return list(result.scalars().all())


async def create_template(session: AsyncSession, telegram_id: int,
                          title: str, body: str) -> MessageTemplate:
    context = await get_active_membership(session, telegram_id)
    if context is None:
        raise ValueError("Сначала выполни /start.")
    user, membership, organization = context
    if not has_permission(membership, "templates.manage"):
        raise PermissionError("У твоей роли нет права создавать шаблоны.")
    title = title.strip()
    body = body.strip()
    if not 2 <= len(title) <= 120 or not 2 <= len(body) <= 2000:
        raise ValueError("Название: 2–120 символов. Текст: 2–2000 символов.")
    template = MessageTemplate(
        organization_id=organization.id,
        created_by_user_id=user.id,
        title=title,
        body=body,
    )
    session.add(template)
    await session.flush()
    session.add(Activity(
        organization_id=organization.id,
        actor_user_id=user.id,
        action="template.created",
        details=f"Создан шаблон #{template.id}: {template.title}",
    ))
    await session.commit()
    return template


async def get_template(session: AsyncSession, telegram_id: int, template_id: int) -> MessageTemplate | None:
    context = await get_active_membership(session, telegram_id)
    if context is None:
        return None
    _, membership, organization = context
    if not (has_permission(membership, "templates.view") or has_permission(membership, "templates.manage")):
        return None
    result = await session.execute(
        select(MessageTemplate).where(
            MessageTemplate.id == template_id,
            MessageTemplate.organization_id == organization.id,
        )
    )
    return result.scalar_one_or_none()


async def delete_template(session: AsyncSession, telegram_id: int, template_id: int) -> bool:
    context = await get_active_membership(session, telegram_id)
    if context is None:
        return False
    user, membership, organization = context
    if not has_permission(membership, "templates.manage"):
        raise PermissionError("У твоей роли нет права удалять шаблоны.")
    result = await session.execute(
        select(MessageTemplate).where(
            MessageTemplate.id == template_id,
            MessageTemplate.organization_id == organization.id,
        )
    )
    template = result.scalar_one_or_none()
    if template is None:
        return False
    session.add(Activity(
        organization_id=organization.id,
        actor_user_id=user.id,
        action="template.deleted",
        details=f"Удалён шаблон #{template.id}: {template.title}",
    ))
    await session.delete(template)
    await session.commit()
    return True
