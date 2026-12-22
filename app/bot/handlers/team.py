from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message
from sqlalchemy import select

from app.database.models import Activity, Membership, User
from app.database.session import SessionFactory
from app.services.accounts import get_active_membership
from app.services.permissions import has_permission

router = Router(name="team")

ALLOWED_PERMISSIONS = {
    "clients.view_own", "clients.view_all", "clients.create", "clients.note",
    "clients.edit_own", "clients.edit_all", "clients.archive", "clients.import",
    "clients.export", "clients.transfer", "deals.view_own", "deals.view_all",
    "deals.create", "deals.edit_own", "deals.edit_all", "tasks.view_own",
    "tasks.view_all", "tasks.create", "tasks.complete_own", "tasks.complete_all",
    "team.manage", "analytics.view_own", "analytics.view", "templates.view", "templates.manage",
    "targets.set_own", "targets.view_own", "targets.view_all", "targets.manage",
}


async def _manager_context(session, telegram_id: int):
    context = await get_active_membership(session, telegram_id)
    if context is None:
        raise ValueError("Сначала выполни /start.")
    user, membership, organization = context
    if not has_permission(membership, "team.manage"):
        raise PermissionError("У тебя нет права управлять командой.")
    return user, membership, organization


@router.message(Command("members"))
async def members_handler(message: Message) -> None:
    if message.from_user is None:
        return
    try:
        async with SessionFactory() as session:
            _, _, organization = await _manager_context(session, message.from_user.id)
            result = await session.execute(
                select(User, Membership).join(Membership, Membership.user_id == User.id)
                .where(Membership.organization_id == organization.id, Membership.is_active.is_(True))
                .order_by(User.id)
            )
            rows = result.all()
    except (ValueError, PermissionError) as exc:
        await message.answer(str(exc))
        return
    lines = [f"👥 Команда · {organization.name}"]
    for user, member in rows:
        lines.append(f"• {user.first_name or user.username or user.telegram_id} · ID {user.telegram_id} · {member.role}")
    lines.append("\nИзменить права: /grant TELEGRAM_ID permission true|false")
    lines.append("Изменить роль: /setrole TELEGRAM_ID manager|observer")
    await message.answer("\n".join(lines))


@router.message(Command("grant"))
async def grant_permission_handler(message: Message) -> None:
    if message.from_user is None:
        return
    parts = (message.text or "").split()
    if len(parts) != 4 or not parts[1].isdigit() or parts[2] not in ALLOWED_PERMISSIONS or parts[3].lower() not in {"true", "false"}:
        await message.answer("Формат: /grant TELEGRAM_ID clients.view_all true|false\nСписок команды: /members")
        return
    target_telegram_id = int(parts[1])
    permission = parts[2]
    value = parts[3].lower() == "true"
    try:
        async with SessionFactory() as session:
            actor, actor_membership, organization = await _manager_context(session, message.from_user.id)
            if actor_membership.role != "owner" and value and not has_permission(actor_membership, permission):
                raise PermissionError("Нельзя выдать сотруднику право, которого нет у тебя самого.")
            target_row = (await session.execute(
                select(User, Membership)
                .join(Membership, Membership.user_id == User.id)
                .where(
                    User.telegram_id == target_telegram_id,
                    Membership.organization_id == organization.id,
                    Membership.is_active.is_(True),
                )
            )).first()
            if target_row is None:
                raise ValueError("Сотрудник не найден в этой организации.")
            _, target_membership = target_row
            if actor_membership.role != "owner" and (
                target_membership.role in {"owner", "admin"} or permission == "team.manage"
            ):
                raise PermissionError("Администратор не может менять права владельца или другого администратора.")
            overrides = dict(target_membership.permissions or {})
            overrides[permission] = value
            target_membership.permissions = overrides
            session.add(Activity(
                organization_id=organization.id,
                actor_user_id=actor.id,
                action="membership.permission_changed",
                details=f"Пользователь {target_telegram_id}: {permission}={value}",
            ))
            await session.commit()
    except (ValueError, PermissionError) as exc:
        await message.answer(str(exc))
        return
    await message.answer(f"✅ Право {permission} для пользователя {target_telegram_id}: {'включено' if value else 'выключено'}.")


@router.message(Command("setrole"))
async def set_role_handler(message: Message) -> None:
    if message.from_user is None:
        return
    parts = (message.text or "").split()
    if len(parts) != 3 or not parts[1].isdigit() or parts[2] not in {"admin", "manager", "observer"}:
        await message.answer("Формат: /setrole TELEGRAM_ID admin|manager|observer")
        return
    target_id = int(parts[1])
    new_role = parts[2]
    try:
        async with SessionFactory() as session:
            actor, actor_membership, organization = await _manager_context(session, message.from_user.id)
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
                raise ValueError("Сотрудник не найден.")
            _, target_membership = target_row
            if target_membership.role == "owner":
                raise PermissionError("Нельзя изменить роль владельца.")
            if actor_membership.role != "owner" and target_membership.role == "admin":
                raise PermissionError("Администратор не может менять роль другого администратора.")
            if actor_membership.role != "owner" and new_role == "admin":
                raise PermissionError("Только владелец может назначать администраторов.")
            target_membership.role = new_role
            # Role defaults change; discard old explicit grants to prevent privilege leakage.
            target_membership.permissions = {}
            session.add(Activity(
                organization_id=organization.id,
                actor_user_id=actor.id,
                action="membership.role_changed",
                details=f"Пользователь {target_id}: роль {new_role}",
            ))
            await session.commit()
    except (ValueError, PermissionError) as exc:
        await message.answer(str(exc))
        return
    await message.answer(f"✅ Роль пользователя {target_id} изменена на {new_role}.")
