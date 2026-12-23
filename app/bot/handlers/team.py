from aiogram import F, Router

from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import KeyboardButton, Message, ReplyKeyboardMarkup
from sqlalchemy import select

from app.bot.keyboards.main import team_menu_keyboard, team_roles_keyboard, team_confirm_keyboard, team_member_select_keyboard, team_role_select_keyboard, team_permissions_keyboard, permission_value_keyboard
from app.database.models import Activity, Membership, User
from app.database.session import SessionFactory
from app.services.accounts import change_member_role, create_invitation, get_active_membership, remove_member
from app.services.permissions import has_permission
from app.bot.ui import send_screen

router = Router(name="team")


class TeamFlow(StatesGroup):
    choosing_invite_role = State()
    choosing_member_to_remove = State()
    confirming_member_removal = State()
    choosing_role_member = State()
    choosing_role = State()
    choosing_permission_member = State()
    choosing_permission = State()
    choosing_permission_value = State()


ALLOWED_PERMISSIONS = {
    "clients.view_own", "clients.view_all", "clients.create", "clients.note",
    "clients.edit_own", "clients.edit_all", "clients.archive", "clients.import",
    "clients.export", "clients.transfer", "deals.view_own", "deals.view_all",
    "deals.create", "deals.edit_own", "deals.edit_all", "tasks.view_own",
    "tasks.view_all", "tasks.create", "tasks.edit_own", "tasks.edit_all",
    "tasks.complete_own", "tasks.complete_all", "team.manage", "analytics.view_own",
    "analytics.view", "templates.view", "templates.manage", "targets.set_own",
    "targets.view_own", "targets.view_all", "targets.manage", "pipelines.view",
    "pipelines.manage", "audit.view",
}


async def _manager_context(session, telegram_id: int):
    context = await get_active_membership(session, telegram_id)
    if context is None:
        raise ValueError("Сначала открой главное меню.")
    user, membership, organization = context
    if not has_permission(membership, "team.manage"):
        raise PermissionError("У тебя нет права управлять командой.")
    return user, membership, organization


async def _show_members(message: Message, keyboard=True) -> None:
    if message.from_user is None:
        return
    try:
        async with SessionFactory() as session:
            _, membership, organization = await _manager_context(session, message.from_user.id)
            result = await session.execute(
                select(User, Membership)
                .join(Membership, Membership.user_id == User.id)
                .where(Membership.organization_id == organization.id, Membership.is_active.is_(True))
                .order_by(User.id)
            )
            rows = result.all()
    except (ValueError, PermissionError) as exc:
        await send_screen(message, str(exc), reply_markup=team_menu_keyboard())
        return
    lines = [f"👥 Команда · {organization.name}"]
    for user, member in rows:
        lines.append(f"• {user.first_name or user.username or user.telegram_id} · ID {user.telegram_id} · {member.role}")
    lines.extend(["", f"Всего участников: {len(rows)}"])
    await send_screen(message, "\n".join(lines), reply_markup=team_menu_keyboard(is_owner=membership.role == "owner") if keyboard else None)


@router.message(F.text == "👥 Команда")
async def members_handler(message: Message) -> None:
    await _show_members(message)


@router.message(F.text == "👤 Список сотрудников")
async def team_list_button(message: Message) -> None:
    await _show_members(message)


@router.message(F.text == "➕ Пригласить сотрудника")
async def start_invitation(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    try:
        async with SessionFactory() as session:
            _, membership, _ = await _manager_context(session, message.from_user.id)
        await state.update_data(team_is_owner=membership.role == "owner")
        await state.set_state(TeamFlow.choosing_invite_role)
        prompt = "Выбери роль для приглашения:\nМенеджер — работа с клиентами и сделками.\nНаблюдатель — просмотр доступной информации."
        if membership.role == "owner":
            prompt += "\nАдминистратор — расширенное управление командой."
        await send_screen(message, prompt, reply_markup=team_roles_keyboard(allow_admin=membership.role == "owner"))
    except (ValueError, PermissionError) as exc:
        await send_screen(message, str(exc), reply_markup=team_menu_keyboard())


@router.message(TeamFlow.choosing_invite_role, F.text.in_({"👔 Менеджер", "👀 Наблюдатель", "🛡 Администратор"}))
async def create_invite_from_button(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    role = {"👔 Менеджер": "manager", "👀 Наблюдатель": "observer", "🛡 Администратор": "admin"}[message.text]
    try:
        async with SessionFactory() as session:
            invitation = await create_invitation(session, message.from_user.id, role)
        bot_user = await message.bot.get_me()
    except (ValueError, PermissionError) as exc:
        await state.clear()
        await send_screen(message, str(exc), reply_markup=team_menu_keyboard())
        return
    data = await state.get_data()
    is_owner = bool(data.get("team_is_owner"))
    await state.clear()
    link = f"https://t.me/{bot_user.username}?start=invite_{invitation.token}"
    await send_screen(
        message,
        f"✅ Приглашение создано на 7 дней. Роль: {role}.\nОтправь ссылку сотруднику:\n{link}",
        reply_markup=team_menu_keyboard(is_owner=is_owner),
    )


@router.message(F.text == "➖ Удалить сотрудника")
async def choose_member_to_remove(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    try:
        async with SessionFactory() as session:
            _, membership, organization = await _manager_context(session, message.from_user.id)
            if membership.role != "owner":
                raise PermissionError("Удалять сотрудников может только владелец организации.")
            result = await session.execute(
                select(User, Membership)
                .join(Membership, Membership.user_id == User.id)
                .where(
                    Membership.organization_id == organization.id,
                    Membership.is_active.is_(True),
                    Membership.role != "owner",
                )
                .order_by(User.id)
            )
            rows = result.all()
    except (ValueError, PermissionError) as exc:
        await send_screen(message, str(exc), reply_markup=team_menu_keyboard())
        return
    if not rows:
        await send_screen(message, "В организации нет сотрудников, которых можно отключить.", reply_markup=team_menu_keyboard())
        return
    buttons = [
        [KeyboardButton(text=f"🗑 {user.first_name or user.username or 'Сотрудник'} · ID {user.telegram_id}")]
        for user, _ in rows
    ]
    buttons.append([KeyboardButton(text="⬅️ В команду")])
    await state.set_state(TeamFlow.choosing_member_to_remove)
    await send_screen(
        message,
        "Выбери сотрудника, которого нужно отключить:",
        reply_markup=ReplyKeyboardMarkup(keyboard=buttons, resize_keyboard=True),
    )


@router.message(TeamFlow.choosing_member_to_remove, F.text.startswith("🗑 "))
async def select_member_for_removal(message: Message, state: FSMContext) -> None:
    import re
    match = re.search(r"ID (\d+)$", message.text or "")
    if not match:
        await send_screen(message, "Не удалось определить сотрудника. Выбери его из списка.")
        return
    target_id = int(match.group(1))
    await state.update_data(remove_target_id=target_id)
    await state.set_state(TeamFlow.confirming_member_removal)
    await send_screen(
        message,
        f"Отключить участника с Telegram ID {target_id} от этой организации?\nАккаунт и история сохранятся. Его клиенты, сделки и открытые задачи перейдут владельцу организации; завершённые задачи останутся в истории.",
        reply_markup=team_confirm_keyboard(),
    )


@router.message(TeamFlow.confirming_member_removal, F.text == "✅ Да, отключить")
async def confirm_member_removal(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    data = await state.get_data()
    target_id = data.get("remove_target_id")
    if not target_id:
        await state.clear()
        await send_screen(message, "Выбор сотрудника сброшен. Начни заново.", reply_markup=team_menu_keyboard())
        return
    try:
        async with SessionFactory() as session:
            await remove_member(session, message.from_user.id, int(target_id))
    except (ValueError, PermissionError) as exc:
        await state.clear()
        await send_screen(message, str(exc), reply_markup=team_menu_keyboard())
        return
    await state.clear()
    await send_screen(
        message,
        f"✅ Участник {target_id} отключён. Клиенты, активные сделки и открытые задачи переданы владельцу; аккаунт и история CRM сохранены. Неиспользованные приглашения отозваны.",
        reply_markup=team_menu_keyboard(),
    )


@router.message(TeamFlow.confirming_member_removal, F.text == "❌ Отмена")
@router.message(TeamFlow.choosing_member_to_remove, F.text == "⬅️ В команду")
@router.message(TeamFlow.confirming_member_removal, F.text == "⬅️ В команду")
@router.message(TeamFlow.choosing_invite_role, F.text == "⬅️ В команду")
async def cancel_team_action(message: Message, state: FSMContext) -> None:
    await state.clear()
    await send_screen(message, "Управление командой.", reply_markup=team_menu_keyboard())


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


async def set_role_handler(message: Message) -> None:
    if message.from_user is None:
        return
    parts = (message.text or "").split()
    if len(parts) != 3 or not parts[1].isdigit() or parts[2] not in {"admin", "manager", "observer"}:
        await send_screen(message, "Укажи Telegram ID сотрудника и новую роль.")
        return
    try:
        async with SessionFactory() as session:
            await change_member_role(session, message.from_user.id, int(parts[1]), parts[2])
    except (ValueError, PermissionError) as exc:
        await send_screen(message, str(exc))
        return
    await send_screen(
        message,
        f"✅ Роль пользователя {parts[1]} изменена на {parts[2]}. Индивидуальные права сброшены, неиспользованные приглашения отозваны.",
        reply_markup=team_menu_keyboard(),
    )


@router.message(F.text == "🔧 Изменить роль")
async def start_change_member_role(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    try:
        async with SessionFactory() as session:
            _, membership, organization = await _manager_context(session, message.from_user.id)
            if membership.role != "owner":
                raise PermissionError("Изменять роли сотрудников может только владелец организации.")
            result = await session.execute(
                select(User, Membership)
                .join(Membership, Membership.user_id == User.id)
                .where(
                    Membership.organization_id == organization.id,
                    Membership.is_active.is_(True),
                    Membership.role != "owner",
                )
                .order_by(User.id)
            )
            rows = result.all()
    except (ValueError, PermissionError) as exc:
        await send_screen(message, str(exc), reply_markup=team_menu_keyboard())
        return
    if not rows:
        await send_screen(message, "В организации пока нет сотрудников.", reply_markup=team_menu_keyboard())
        return
    items = [
        (user.telegram_id, user.first_name or user.username or str(user.telegram_id))
        for user, _ in rows
    ]
    await state.set_state(TeamFlow.choosing_role_member)
    await send_screen(message, "Выбери сотрудника, которому нужно изменить роль:", reply_markup=team_member_select_keyboard(items))


@router.message(TeamFlow.choosing_role_member, F.text.startswith("👤 "))
async def select_member_for_role(message: Message, state: FSMContext) -> None:
    import re
    match = re.search(r"ID (\d+)$", message.text or "")
    if not match:
        await send_screen(message, "Не удалось определить сотрудника. Выбери его из списка.")
        return
    await state.update_data(role_target_id=int(match.group(1)))
    await state.set_state(TeamFlow.choosing_role)
    await send_screen(message, "Выбери новую роль сотрудника:", reply_markup=team_role_select_keyboard())


@router.message(TeamFlow.choosing_role, F.text.in_({"👔 Менеджер", "👀 Наблюдатель", "🛡 Администратор"}))
async def apply_member_role(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    data = await state.get_data()
    role = {"👔 Менеджер": "manager", "👀 Наблюдатель": "observer", "🛡 Администратор": "admin"}[message.text]
    try:
        async with SessionFactory() as session:
            await change_member_role(session, message.from_user.id, int(data["role_target_id"]), role)
    except (ValueError, PermissionError) as exc:
        await state.clear()
        await send_screen(message, str(exc), reply_markup=team_menu_keyboard())
        return
    await state.clear()
    await send_screen(message, "Роль сотрудника обновлена. Индивидуальные права сброшены, неиспользованные приглашения отозваны.", reply_markup=team_menu_keyboard())


@router.message(TeamFlow.choosing_role_member, F.text == "⬅️ В команду")
@router.message(TeamFlow.choosing_role, F.text == "⬅️ В команду")
async def cancel_role_change(message: Message, state: FSMContext) -> None:
    await state.clear()
    await send_screen(message, "Управление командой.", reply_markup=team_menu_keyboard())


PERMISSION_LABELS = {
    "clients.view_own": "Просмотр своих клиентов",
    "clients.view_all": "Просмотр всех клиентов",
    "clients.create": "Создание клиентов",
    "clients.note": "Заметки клиентов",
    "clients.edit_own": "Изменение своих клиентов",
    "clients.edit_all": "Изменение всех клиентов",
    "clients.archive": "Архив клиентов",
    "clients.import": "Импорт клиентов",
    "clients.export": "Экспорт клиентов",
    "clients.transfer": "Передача клиентов",
    "deals.view_own": "Просмотр своих сделок",
    "deals.view_all": "Просмотр всех сделок",
    "deals.create": "Создание сделок",
    "deals.edit_own": "Изменение своих сделок",
    "deals.edit_all": "Изменение всех сделок",
    "tasks.view_own": "Просмотр своих задач",
    "tasks.view_all": "Просмотр всех задач",
    "tasks.create": "Создание задач",
    "tasks.edit_own": "Изменение своих задач",
    "tasks.edit_all": "Изменение всех задач",
    "tasks.complete_own": "Завершение своих задач",
    "tasks.complete_all": "Завершение всех задач",
    "analytics.view_own": "Своя аналитика",
    "analytics.view": "Общая аналитика",
    "templates.view": "Просмотр шаблонов",
    "templates.manage": "Управление шаблонами",
    "targets.set_own": "Установка своего плана",
    "targets.view_own": "Просмотр своего плана",
    "targets.view_all": "Просмотр планов команды",
    "targets.manage": "Управление планами",
    "pipelines.view": "Просмотр воронки",
    "pipelines.manage": "Изменение воронки",
    "audit.view": "Просмотр журнала действий",
}


@router.message(F.text == "🔐 Права доступа")
async def start_permission_management(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    try:
        async with SessionFactory() as session:
            _, membership, organization = await _manager_context(session, message.from_user.id)
            if membership.role != "owner":
                raise PermissionError("Настраивать индивидуальные права может только владелец организации.")
            result = await session.execute(
                select(User, Membership)
                .join(Membership, Membership.user_id == User.id)
                .where(
                    Membership.organization_id == organization.id,
                    Membership.is_active.is_(True),
                    Membership.role != "owner",
                )
                .order_by(User.id)
            )
            rows = result.all()
    except (ValueError, PermissionError) as exc:
        await send_screen(message, str(exc), reply_markup=team_menu_keyboard())
        return
    if not rows:
        await send_screen(message, "В организации пока нет сотрудников.", reply_markup=team_menu_keyboard())
        return
    items = [
        (user.telegram_id, user.first_name or user.username or str(user.telegram_id))
        for user, _ in rows
    ]
    await state.set_state(TeamFlow.choosing_permission_member)
    await send_screen(message, "Выбери сотрудника для настройки индивидуальных прав:", reply_markup=team_member_select_keyboard(items, "permission"))


@router.message(TeamFlow.choosing_permission_member, F.text.startswith("🔐 "))
async def select_permission_member(message: Message, state: FSMContext) -> None:
    import re
    match = re.search(r"ID (\d+)$", message.text or "")
    if not match:
        await send_screen(message, "Не удалось определить сотрудника. Выбери его из списка.")
        return
    await state.update_data(permission_target_id=int(match.group(1)))
    items = [(key, label) for key, label in PERMISSION_LABELS.items()]
    await state.set_state(TeamFlow.choosing_permission)
    await send_screen(message, "Выбери право, которое нужно изменить:", reply_markup=team_permissions_keyboard(items))


@router.message(TeamFlow.choosing_permission, F.text.startswith("🔐 "))
async def select_permission_key(message: Message, state: FSMContext) -> None:
    import re
    match = re.search(r"· ([a-z_.]+)$", message.text or "")
    if not match or match.group(1) not in ALLOWED_PERMISSIONS:
        await send_screen(message, "Не удалось определить право. Выбери его из списка.")
        return
    await state.update_data(permission_key=match.group(1))
    await state.set_state(TeamFlow.choosing_permission_value)
    await send_screen(message, "Включить или выключить выбранное право?", reply_markup=permission_value_keyboard())


@router.message(TeamFlow.choosing_permission_value, F.text.in_({"✅ Включить право", "⛔ Выключить право"}))
async def apply_permission_value(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    data = await state.get_data()
    permission = data.get("permission_key")
    target_id = data.get("permission_target_id")
    value = message.text == "✅ Включить право"
    try:
        async with SessionFactory() as session:
            actor, actor_membership, organization = await _manager_context(session, message.from_user.id)
            if actor_membership.role != "owner":
                raise PermissionError("Настраивать индивидуальные права может только владелец организации.")
            target_row = (await session.execute(
                select(User, Membership)
                .join(Membership, Membership.user_id == User.id)
                .where(
                    User.telegram_id == int(target_id),
                    Membership.organization_id == organization.id,
                    Membership.is_active.is_(True),
                )
            )).first()
            if target_row is None:
                raise ValueError("Сотрудник не найден в этой организации.")
            _, target_membership = target_row
            overrides = dict(target_membership.permissions or {})
            overrides[permission] = value
            target_membership.permissions = overrides
            session.add(Activity(
                organization_id=organization.id,
                actor_user_id=actor.id,
                action="membership.permission_changed",
                details=f"Пользователь {target_id}: {permission}={value}",
            ))
            await session.commit()
    except (ValueError, PermissionError) as exc:
        await state.clear()
        await send_screen(message, str(exc), reply_markup=team_menu_keyboard())
        return
    await state.clear()
    await send_screen(message, f"Право «{PERMISSION_LABELS[permission]}» {'включено' if value else 'выключено'}.", reply_markup=team_menu_keyboard())


@router.message(TeamFlow.choosing_permission_member, F.text == "⬅️ В команду")
@router.message(TeamFlow.choosing_permission, F.text == "⬅️ В команду")
@router.message(TeamFlow.choosing_permission_value, F.text == "⬅️ В команду")
async def cancel_permission_management(message: Message, state: FSMContext) -> None:
    await state.clear()
    await send_screen(message, "Управление командой.", reply_markup=team_menu_keyboard())
