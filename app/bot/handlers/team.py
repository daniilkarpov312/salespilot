from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import Message
from sqlalchemy import select

from app.bot.keyboards.main import main_menu_keyboard
from app.database.models import Activity, Membership, User
from app.database.session import SessionFactory
from app.services.accounts import change_member_role, get_active_membership, remove_member
from app.services.permissions import has_permission

from app.bot.ui import send_screen

router = Router(name="team")

ALLOWED_PERMISSIONS = {
    "clients.view_own", "clients.view_all", "clients.create", "clients.note",
    "clients.edit_own", "clients.edit_all", "clients.archive", "clients.import",
    "clients.export", "clients.transfer", "deals.view_own", "deals.view_all",
    "deals.create", "deals.edit_own", "deals.edit_all", "tasks.view_own",
    "tasks.view_all", "tasks.create", "tasks.edit_own", "tasks.edit_all", "tasks.complete_own", "tasks.complete_all",
    "team.manage", "analytics.view_own", "analytics.view", "templates.view", "templates.manage",
    "targets.set_own", "targets.view_own", "targets.view_all", "targets.manage",
    "pipelines.view", "pipelines.manage", "audit.view",
}


async def _manager_context(session, telegram_id: int):
    context = await get_active_membership(session, telegram_id)
    if context is None:
        raise ValueError("Сначала открой главное меню.")
    user, membership, organization = context
    if not has_permission(membership, "team.manage"):
        raise PermissionError("У тебя нет права управлять командой.")
    return user, membership, organization


@router.message(Command("members"))
@router.message(F.text == "👥 Команда")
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
        await send_screen(message, str(exc))
        return
    lines = [f"👥 Команда · {organization.name}"]
    for user, member in rows:
        lines.append(f"• {user.first_name or user.username or user.telegram_id} · ID {user.telegram_id} · {member.role}")
    lines.extend(["", "Добавить сотрудника: /invite manager", "Пригласить наблюдателя: /invite observer"])
    if _owner_role := any(member.role == "owner" and user.telegram_id == message.from_user.id for user, member in rows):
        lines.append("Удалить сотрудника: /remove TELEGRAM_ID")
        lines.append("Назначить роль: /setrole TELEGRAM_ID manager|observer|admin")
    await send_screen(message, "\n".join(lines), reply_markup=main_menu_keyboard())


@router.message(Command("grant"))
async def grant_permission_handler(message: Message) -> None:
    if message.from_user is None:
        return
    parts = (message.text or "").split()
    if len(parts) != 4 or not parts[1].isdigit() or parts[2] not in ALLOWED_PERMISSIONS or parts[3].lower() not in {"true", "false"}:
        await send_screen(message, "Укажи Telegram ID сотрудника, право доступа и значение (вкл/выкл).")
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
        await send_screen(message, str(exc))
        return
    await send_screen(message, f"✅ Право {permission} для пользователя {target_telegram_id}: {'включено' if value else 'выключено'}.")


@router.message(Command("setrole"))
async def set_role_handler(message: Message) -> None:
    if message.from_user is None:
        return
    parts = (message.text or "").split()
    if len(parts) != 3 or not parts[1].isdigit() or parts[2] not in {"admin", "manager", "observer"}:
        await send_screen(message, "Укажи Telegram ID сотрудника и новую роль.")
        return
    try:
        async with SessionFactory() as session:
            await change_member_role(
                session, message.from_user.id, int(parts[1]), parts[2]
            )
    except (ValueError, PermissionError) as exc:
        await send_screen(message, str(exc))
        return
    await send_screen(message, 
        f"✅ Роль пользователя {parts[1]} изменена на {parts[2]}. "
        "Индивидуальные права сброшены к настройкам новой роли."
    )


@router.message(Command("remove"))
async def remove_member_handler(message: Message) -> None:
    if message.from_user is None:
        return
    parts = (message.text or "").split()
    if len(parts) != 2 or not parts[1].isdigit():
        await send_screen(message, "Укажи Telegram ID участника: /remove 123456789")
        return
    try:
        async with SessionFactory() as session:
            await remove_member(session, message.from_user.id, int(parts[1]))
    except (ValueError, PermissionError) as exc:
        await send_screen(message, str(exc))
        return
    await send_screen(
        message,
        f"✅ Участник {parts[1]} отключён от этой организации. Его аккаунт и история CRM сохранены.",
    )
