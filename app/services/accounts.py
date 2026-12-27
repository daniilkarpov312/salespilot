from datetime import datetime, timedelta, timezone
import secrets

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Activity, Client, Deal, Invitation, Membership, Organization, Pipeline, Task, User
from app.services.permissions import has_permission


ORGANIZATION_SECURITY_DEFAULTS = {
    "admin_invites": True,
    "member_exports": True,
}


async def get_active_membership(session: AsyncSession, telegram_id: int):
    result = await session.execute(
        select(User, Membership, Organization)
        .join(Membership, Membership.user_id == User.id)
        .join(Organization, Organization.id == Membership.organization_id)
        .where(
            User.telegram_id == telegram_id,
            Membership.is_active.is_(True),
            (User.active_organization_id == Membership.organization_id)
            | (User.active_organization_id.is_(None)),
        )
        .order_by(Membership.id)
    )
    return result.first()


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

    context = await get_active_membership(session, user.telegram_id)
    if context is None:
        organization = Organization(name=f"{user.first_name or 'Моё'} — личное пространство")
        session.add(organization)
        await session.flush()
        session.add(Pipeline(
            organization_id=organization.id,
            name="Основная",
            stages=list(organization.pipeline_stages or []),
            is_default=True,
        ))
        user.active_organization_id = organization.id
        session.add(Membership(
            user_id=user.id,
            organization_id=organization.id,
            role="owner",
            can_view_all_clients=True,
            can_manage_team=True,
        ))
    else:
        _, membership, organization = context
        user.active_organization_id = membership.organization_id
        user.username = telegram_user.username
        user.first_name = telegram_user.first_name or user.first_name
    await session.commit()
    if context is None:
        await session.refresh(organization)
    return user, organization


async def create_organization(session: AsyncSession, telegram_id: int, name: str) -> Organization:
    user_result = await session.execute(select(User).where(User.telegram_id == telegram_id))
    user = user_result.scalar_one_or_none()
    if user is None:
        raise ValueError("Сначала выполни /start.")
    clean_name = name.strip()
    if len(clean_name) < 2 or len(clean_name) > 160:
        raise ValueError("Название организации должно содержать от 2 до 160 символов.")
    organization = Organization(name=clean_name, kind="team")
    session.add(organization)
    await session.flush()
    session.add(Pipeline(
        organization_id=organization.id,
        name="Основная",
        stages=list(organization.pipeline_stages or []),
        is_default=True,
    ))
    session.add(Membership(
        user_id=user.id,
        organization_id=organization.id,
        role="owner",
        can_view_all_clients=True,
        can_manage_team=True,
    ))
    user.active_organization_id = organization.id
    session.add(Activity(
        organization_id=organization.id,
        actor_user_id=user.id,
        action="organization.created",
        details=f"Создано рабочее пространство: {organization.name}",
    ))
    await session.commit()
    return organization


async def get_organization_security_settings(session: AsyncSession, telegram_id: int) -> dict[str, bool]:
    context = await get_active_membership(session, telegram_id)
    if context is None:
        raise ValueError("Сначала открой главное меню.")
    _user, membership, organization = context
    if membership.role != "owner":
        raise PermissionError("Настраивать безопасность рабочего пространства может только владелец.")
    return {
        **ORGANIZATION_SECURITY_DEFAULTS,
        **(organization.security_settings or {}),
    }


async def update_organization_security_setting(
    session: AsyncSession, telegram_id: int, key: str, enabled: bool
) -> dict[str, bool]:
    if key not in ORGANIZATION_SECURITY_DEFAULTS or not isinstance(enabled, bool):
        raise ValueError("Неизвестная настройка безопасности.")
    context = await get_active_membership(session, telegram_id)
    if context is None:
        raise ValueError("Сначала открой главное меню.")
    user, membership, organization = context
    if membership.role != "owner":
        raise PermissionError("Менять настройки безопасности может только владелец.")
    settings = {
        **ORGANIZATION_SECURITY_DEFAULTS,
        **(organization.security_settings or {}),
    }
    previous = settings[key]
    settings[key] = enabled
    organization.security_settings = settings
    if previous != enabled:
        session.add(Activity(
            organization_id=organization.id,
            actor_user_id=user.id,
            action="organization.security_setting_changed",
            details=f"Настройка {key}: {'включена' if enabled else 'выключена'}",
        ))
        await session.commit()
    return settings


async def list_user_organizations(session: AsyncSession, telegram_id: int):
    result = await session.execute(
        select(Organization, Membership, User.active_organization_id)
        .join(Membership, Membership.organization_id == Organization.id)
        .join(User, User.id == Membership.user_id)
        .where(User.telegram_id == telegram_id, Membership.is_active.is_(True))
        .order_by(Organization.id)
    )
    return result.all()


async def switch_organization(session: AsyncSession, telegram_id: int, organization_id: int) -> bool:
    row = (await session.execute(
        select(User, Membership).join(Membership, Membership.user_id == User.id)
        .where(
            User.telegram_id == telegram_id,
            Membership.organization_id == organization_id,
            Membership.is_active.is_(True),
        )
    )).first()
    if row is None:
        return False
    user, _ = row
    user.active_organization_id = organization_id
    await session.commit()
    return True


async def create_invitation(session: AsyncSession, telegram_id: int, role: str = "manager") -> Invitation:
    context = await get_active_membership(session, telegram_id)
    if context is None:
        raise ValueError("Сначала выполни /start.")
    user, membership, organization = context
    if not has_permission(membership, "team.manage"):
        raise PermissionError("У тебя нет права приглашать сотрудников.")
    security = {**ORGANIZATION_SECURITY_DEFAULTS, **(organization.security_settings or {})}
    if membership.role != "owner" and not security["admin_invites"]:
        raise PermissionError("Владелец отключил возможность приглашать сотрудников администраторам.")
    allowed_roles = {"manager", "observer"} if membership.role != "owner" else {"admin", "manager", "observer"}
    if role not in allowed_roles:
        raise ValueError("Недопустимая роль для приглашения.")
    invitation = Invitation(
        token=secrets.token_urlsafe(12),
        organization_id=organization.id,
        created_by_user_id=user.id,
        role=role,
        expires_at=datetime.now(timezone.utc) + timedelta(days=7),
    )
    session.add(invitation)
    session.add(Activity(
        organization_id=organization.id,
        actor_user_id=user.id,
        action="invitation.created",
        details=f"Создано приглашение для роли {role}; срок действия 7 дней",
    ))
    await session.commit()
    return invitation





async def change_member_role(
    session: AsyncSession, actor_telegram_id: int, target_telegram_id: int, new_role: str
) -> bool:
    if new_role not in {"admin", "manager", "observer"}:
        raise ValueError("Недопустимая роль.")
    context = await get_active_membership(session, actor_telegram_id)
    if context is None:
        raise ValueError("Сначала выполни /start.")
    actor, actor_membership, organization = context
    if actor_membership.role != "owner":
        raise PermissionError("Изменять роли сотрудников может только владелец организации.")
    target_row = (await session.execute(
        select(User, Membership)
        .join(Membership, Membership.user_id == User.id)
        .where(
            User.telegram_id == target_telegram_id,
            Membership.organization_id == organization.id,
            Membership.is_active.is_(True),
        )
        .with_for_update()
    )).first()
    if target_row is None:
        raise ValueError("Сотрудник не найден.")
    target_user, target_membership = target_row
    if target_membership.role == "owner":
        raise PermissionError("Нельзя изменить роль владельца.")
    if actor_membership.role != "owner" and (
        target_membership.role == "admin" or new_role == "admin"
    ):
        raise PermissionError("Только владелец может менять роль администратора или назначать администраторов.")
    if target_membership.role != new_role:
        target_membership.role = new_role
        # Never carry privileged overrides or outstanding invitations into a different role.
        target_membership.permissions = {}
        pending_invitations = (await session.execute(
            select(Invitation).where(
                Invitation.organization_id == organization.id,
                Invitation.created_by_user_id == target_user.id,
                Invitation.is_active.is_(True),
                Invitation.accepted_at.is_(None),
            )
        )).scalars().all()
        for invitation in pending_invitations:
            invitation.is_active = False
        session.add(Activity(
            organization_id=organization.id,
            actor_user_id=actor.id,
            action="membership.role_changed",
            details=f"Пользователь {target_telegram_id}: роль {new_role}; права и {len(pending_invitations)} неиспользованных приглашений сброшены",
        ))
        await session.commit()
    return True


async def remove_member(
    session: AsyncSession, actor_telegram_id: int, target_telegram_id: int
) -> bool:
    """Deactivate a member in the actor's organization without deleting CRM history."""
    context = await get_active_membership(session, actor_telegram_id)
    if context is None:
        raise ValueError("Сначала выполни /start.")
    actor, actor_membership, organization = context
    if actor_membership.role != "owner":
        raise PermissionError("Удалять сотрудников из организации может только владелец.")
    if actor_telegram_id == target_telegram_id:
        raise ValueError("Нельзя удалить самого владельца организации.")

    target_row = (await session.execute(
        select(User, Membership)
        .join(Membership, Membership.user_id == User.id)
        .where(
            User.telegram_id == target_telegram_id,
            Membership.organization_id == organization.id,
            Membership.is_active.is_(True),
        )
        .with_for_update()
    )).first()
    if target_row is None:
        raise ValueError("Активный участник с таким Telegram ID не найден в этой организации.")
    target_user, target_membership = target_row
    if target_membership.role == "owner":
        raise PermissionError("Нельзя удалить владельца организации.")

    target_membership.is_active = False
    pending_invitations = (await session.execute(
        select(Invitation).where(
            Invitation.organization_id == organization.id,
            Invitation.created_by_user_id == target_user.id,
            Invitation.is_active.is_(True),
            Invitation.accepted_at.is_(None),
        )
    )).scalars().all()
    for invitation in pending_invitations:
        invitation.is_active = False

    # Reassign active CRM work to the owner so records do not become stranded
    # under an inactive member. Completed tasks remain attributed historically.
    owned_clients = (await session.execute(
        select(Client).where(
            Client.organization_id == organization.id,
            Client.owner_user_id == target_user.id,
        )
    )).scalars().all()
    for client in owned_clients:
        client.owner_user_id = actor.id
        client.contact_reminded_at = None
        session.add(Activity(
            organization_id=organization.id,
            actor_user_id=actor.id,
            client_id=client.id,
            action="client.reassigned_after_member_removal",
            details=f"Клиент #{client.id} переназначен владельцу после отключения сотрудника {target_telegram_id}",
        ))
    owned_deals = (await session.execute(
        select(Deal).where(
            Deal.organization_id == organization.id,
            Deal.owner_user_id == target_user.id,
            Deal.stage.not_in({"won", "lost"}),
        )
    )).scalars().all()
    for deal in owned_deals:
        previous_owner_id = deal.owner_user_id
        deal.owner_user_id = actor.id
        # A reminder addressed to the removed member must be eligible for the owner.
        deal.next_contact_reminded_at = None
        session.add(Activity(
            organization_id=organization.id,
            actor_user_id=actor.id,
            client_id=deal.client_id,
            deal_id=deal.id,
            action="deal.reassigned_after_member_removal",
            details=f"Сделка #{deal.id} переназначена владельцу после отключения сотрудника {target_telegram_id}; прежний ответственный ID {previous_owner_id}",
        ))
    owned_open_tasks = (await session.execute(
        select(Task).where(
            Task.organization_id == organization.id,
            Task.owner_user_id == target_user.id,
            Task.status == "open",
        )
    )).scalars().all()
    for task in owned_open_tasks:
        previous_owner_id = task.owner_user_id
        task.owner_user_id = actor.id
        # Reassign pending reminders along with the open task.
        task.reminded_at = None
        session.add(Activity(
            organization_id=organization.id,
            actor_user_id=actor.id,
            client_id=task.client_id,
            task_id=task.id,
            action="task.reassigned_after_member_removal",
            details=f"Задача #{task.id} переназначена владельцу после отключения сотрудника {target_telegram_id}; прежний ответственный ID {previous_owner_id}",
        ))

    if target_user.active_organization_id == organization.id:
        another_membership = (await session.execute(
            select(Membership)
            .where(
                Membership.user_id == target_user.id,
                Membership.is_active.is_(True),
                Membership.organization_id != organization.id,
            )
            .order_by(Membership.id)
        )).scalars().first()
        target_user.active_organization_id = (
            another_membership.organization_id if another_membership else None
        )
    session.add(Activity(
        organization_id=organization.id,
        actor_user_id=actor.id,
        action="membership.removed",
        details=f"Участник {target_telegram_id} отключён; {len(owned_clients)} клиентов, {len(owned_deals)} сделок и {len(owned_open_tasks)} открытых задач переданы владельцу; {len(pending_invitations)} приглашений отозваны",
    ))
    await session.commit()
    return True


async def accept_invitation(session: AsyncSession, telegram_user, token: str):
    invitation = (await session.execute(
        select(Invitation).where(
            Invitation.token == token,
            Invitation.is_active.is_(True),
            Invitation.accepted_at.is_(None),
            Invitation.expires_at > datetime.now(timezone.utc),
        )
    )).scalar_one_or_none()
    if invitation is None:
        raise ValueError("Приглашение недействительно или срок его действия истёк.")

    # Lock the inviter membership before the invitation row. Member removal
    # and role changes use the same lock order, preventing stale invitation
    # acceptance and avoiding membership/invitation lock inversion.
    inviter_membership = (await session.execute(
        select(Membership).where(
            Membership.user_id == invitation.created_by_user_id,
            Membership.organization_id == invitation.organization_id,
        ).execution_options(populate_existing=True).with_for_update()
    )).scalar_one_or_none()
    invitation = (await session.execute(
        select(Invitation).where(
            Invitation.id == invitation.id,
            Invitation.is_active.is_(True),
            Invitation.accepted_at.is_(None),
            Invitation.expires_at > datetime.now(timezone.utc),
        ).with_for_update()
    )).scalar_one_or_none()
    if invitation is None:
        raise ValueError("Приглашение недействительно или срок его действия истёк.")
    if inviter_membership is None or not inviter_membership.is_active or not has_permission(inviter_membership, "team.manage"):
        invitation.is_active = False
        await session.commit()
        raise ValueError("Приглашение недействительно: у пригласившего больше нет права приглашать сотрудников.")
    if inviter_membership.role != "owner" and invitation.role == "admin":
        invitation.is_active = False
        await session.commit()
        raise ValueError("Приглашение недействительно: эту роль может приглашать только владелец.")
    organization = (await session.execute(
        select(Organization).where(Organization.id == invitation.organization_id)
    )).scalar_one()
    security = {**ORGANIZATION_SECURITY_DEFAULTS, **(organization.security_settings or {})}
    if inviter_membership.role != "owner" and not security["admin_invites"]:
        invitation.is_active = False
        await session.commit()
        raise ValueError("Приглашение недействительно: владелец отключил приглашения от администраторов.")
    user = (await session.execute(
        select(User).where(User.telegram_id == telegram_user.id)
    )).scalar_one_or_none()
    if user is None:
        user = User(
            telegram_id=telegram_user.id,
            username=telegram_user.username,
            first_name=telegram_user.first_name or "",
        )
        session.add(user)
        await session.flush()
    membership = (await session.execute(
        select(Membership).where(
            Membership.user_id == user.id,
            Membership.organization_id == invitation.organization_id,
        )
    )).scalar_one_or_none()
    if membership is not None and membership.role == "owner":
        raise ValueError("Ты уже владелец этого рабочего пространства.")
    if membership is not None and membership.is_active:
        raise ValueError("Ты уже состоишь в этом рабочем пространстве.")
    if membership is None:
        membership = Membership(
            user_id=user.id,
            organization_id=invitation.organization_id,
            role=invitation.role,
            is_active=True,
        )
        session.add(membership)
    else:
        membership.is_active = True
        membership.role = invitation.role
        # A reactivated member must receive only the invited role defaults.
        membership.permissions = {}
    user.active_organization_id = organization.id
    invitation.accepted_by_user_id = user.id
    invitation.accepted_at = datetime.now(timezone.utc)
    invitation.is_active = False
    session.add(Activity(
        organization_id=organization.id,
        actor_user_id=user.id,
        action="invitation.accepted",
        details=f"Пользователь присоединился к организации с ролью {membership.role}",
    ))
    await session.commit()
    return organization
