from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Activity, Client, Deal, Membership, Task, User
from app.services.accounts import get_active_membership
from app.services.permissions import has_permission


async def _member_context(session: AsyncSession, telegram_id: int):
    return await get_active_membership(session, telegram_id)


async def add_client(
    session: AsyncSession,
    telegram_id: int,
    name: str,
    phone: str | None = None,
    client_type: str = "person",
    company_name: str | None = None,
    email: str | None = None,
    contact_name: str | None = None,
    tax_id: str | None = None,
    address: str | None = None,
    industry: str | None = None,
    source: str | None = None,
    city: str | None = None,
) -> Client:
    context = await _member_context(session, telegram_id)
    if context is None:
        raise ValueError("Сначала выполните /start.")
    user, membership, organization = context
    clean_name = name.strip()
    if not 2 <= len(clean_name) <= 200:
        raise ValueError("Имя или название клиента должно содержать от 2 до 200 символов.")
    field_values = {
        "phone": phone, "company_name": company_name, "email": email,
        "contact_name": contact_name, "tax_id": tax_id, "address": address,
        "industry": industry, "source": source, "city": city,
    }
    field_limits = {
        "phone": 40, "company_name": 200, "email": 254, "contact_name": 160,
        "tax_id": 20, "address": 255, "industry": 120, "source": 80, "city": 100,
    }
    cleaned = {
        field: value.strip() if value is not None else None
        for field, value in field_values.items()
    }
    for field, value in cleaned.items():
        if value is not None and len(value) > field_limits[field]:
            raise ValueError(f"Поле {field} превышает допустимую длину.")
    if not has_permission(membership, "clients.create"):
        raise PermissionError("У вашей роли нет права создавать клиентов.")
    if client_type not in {"person", "company"}:
        raise ValueError("Неизвестный тип клиента.")
    client = Client(
        organization_id=organization.id,
        owner_user_id=user.id,
        client_type=client_type,
        name=clean_name,
        phone=cleaned["phone"],
        company_name=cleaned["company_name"],
        email=cleaned["email"],
        contact_name=cleaned["contact_name"],
        tax_id=cleaned["tax_id"],
        address=cleaned["address"],
        industry=cleaned["industry"],
        source=cleaned["source"],
        city=cleaned["city"],
    )
    session.add(client)
    await session.flush()
    session.add(Activity(
        organization_id=organization.id,
        actor_user_id=user.id,
        client_id=client.id,
        action="client.created",
        details=f"Создан клиент: {client.name}",
    ))
    await session.commit()
    return client


async def list_clients(session: AsyncSession, telegram_id: int, limit: int = 10) -> list[Client]:
    context = await _member_context(session, telegram_id)
    if context is None:
        return []
    user, membership, organization = context
    if not (has_permission(membership, "clients.view_own") or has_permission(membership, "clients.view_all")):
        return []
    query = select(Client).where(
        Client.organization_id == organization.id,
        Client.is_archived.is_(False),
    )
    if not has_permission(membership, "clients.view_all"):
        query = query.where(Client.owner_user_id == user.id)
    result = await session.execute(query.order_by(Client.id.desc()).limit(limit))
    return list(result.scalars().all())


async def get_client(session: AsyncSession, telegram_id: int, client_id: int) -> Client | None:
    context = await _member_context(session, telegram_id)
    if context is None:
        return None
    user, membership, organization = context
    if not (has_permission(membership, "clients.view_own") or has_permission(membership, "clients.view_all")):
        return None
    query = select(Client).where(
        Client.id == client_id,
        Client.organization_id == organization.id,
        Client.is_archived.is_(False),
    )
    if not has_permission(membership, "clients.view_all"):
        query = query.where(Client.owner_user_id == user.id)
    return (await session.execute(query)).scalar_one_or_none()


async def update_client_field(
    session: AsyncSession, telegram_id: int, client_id: int, field: str, value: str
) -> bool:
    fields = {
        "name", "phone", "email", "company_name", "contact_name",
        "tax_id", "address", "industry", "source", "city", "comment", "status",
    }
    if field not in fields:
        raise ValueError("Неизвестное поле карточки клиента.")
    context = await _member_context(session, telegram_id)
    if context is None:
        return False
    user, membership, organization = context
    if not (has_permission(membership, "clients.edit_own") or has_permission(membership, "clients.edit_all")):
        raise PermissionError("У твоей роли нет права редактировать клиентов.")
    query = select(Client).where(
        Client.id == client_id,
        Client.organization_id == organization.id,
        Client.is_archived.is_(False),
    )
    if not has_permission(membership, "clients.edit_all"):
        query = query.where(Client.owner_user_id == user.id)
    client = (await session.execute(query)).scalar_one_or_none()
    if client is None:
        return False
    clean_value = value.strip()
    limits = {
        "name": 200, "phone": 40, "email": 254, "company_name": 200,
        "contact_name": 160, "tax_id": 20, "address": 255,
        "industry": 120, "source": 80, "city": 100, "comment": 4000, "status": 30,
    }
    if len(clean_value) > limits[field] or (field in {"name", "status"} and not clean_value):
        raise ValueError("Проверь значение поля: пустое значение или превышение длины.")
    setattr(client, field, clean_value or None)
    session.add(Activity(
        organization_id=organization.id,
        actor_user_id=user.id,
        client_id=client.id,
        action="client.updated",
        details=f"Обновлено поле {field} у клиента #{client.id}",
    ))
    await session.commit()
    return True


async def add_client_note(session: AsyncSession, telegram_id: int, client_id: int, note: str) -> bool:
    context = await _member_context(session, telegram_id)
    if context is None:
        return False
    user, membership, organization = context
    if not has_permission(membership, "clients.note"):
        raise PermissionError("У твоей роли нет права добавлять заметки.")
    client_query = select(Client).where(
        Client.id == client_id,
        Client.organization_id == organization.id,
        Client.is_archived.is_(False),
    )
    if not has_permission(membership, "clients.view_all"):
        client_query = client_query.where(Client.owner_user_id == user.id)
    client = (await session.execute(client_query)).scalar_one_or_none()
    if client is None:
        return False
    clean_note = note.strip()
    if not 2 <= len(clean_note) <= 2000:
        raise ValueError("Заметка должна содержать от 2 до 2000 символов.")
    session.add(Activity(
        organization_id=organization.id,
        actor_user_id=user.id,
        client_id=client.id,
        action="client.note",
        details=clean_note,
    ))
    await session.commit()
    return True


async def list_client_notes(session: AsyncSession, telegram_id: int, client_id: int) -> list[Activity]:
    context = await _member_context(session, telegram_id)
    if context is None:
        return []
    _, _, organization = context
    if await get_client(session, telegram_id, client_id) is None:
        return []
    result = await session.execute(
        select(Activity).where(
            Activity.organization_id == organization.id,
            Activity.client_id == client_id,
            Activity.action == "client.note",
        ).order_by(Activity.id.desc()).limit(30)
    )
    return list(result.scalars().all())


async def set_client_archived(
    session: AsyncSession, telegram_id: int, client_id: int, archived: bool
) -> bool:
    context = await _member_context(session, telegram_id)
    if context is None:
        return False
    user, membership, organization = context
    if not has_permission(membership, "clients.archive"):
        raise PermissionError("У вашей роли нет права архивировать клиентов.")
    query = select(Client).where(
        Client.id == client_id,
        Client.organization_id == organization.id,
        Client.is_archived.is_(not archived),
    )
    if not has_permission(membership, "clients.edit_all"):
        query = query.where(Client.owner_user_id == user.id)
    client = (await session.execute(query)).scalar_one_or_none()
    if client is None:
        return False
    client.is_archived = archived
    session.add(Activity(
        organization_id=organization.id,
        actor_user_id=user.id,
        client_id=client.id,
        action="client.archived" if archived else "client.restored",
        details=f"{'В архив' if archived else 'Восстановлен'} клиент #{client.id}: {client.name}",
    ))
    await session.commit()
    return True


async def transfer_client(
    session: AsyncSession, telegram_id: int, client_id: int, target_telegram_id: int
) -> bool:
    context = await _member_context(session, telegram_id)
    if context is None:
        return False
    actor, membership, organization = context
    if not has_permission(membership, "clients.transfer"):
        raise PermissionError("У твоей роли нет права передавать клиентов.")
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
        raise ValueError("Получатель не состоит в этой организации.")
    target_user, target_membership = target_row
    if not (
        (has_permission(target_membership, "clients.view_own") or has_permission(target_membership, "clients.view_all"))
        and (has_permission(target_membership, "clients.edit_own") or has_permission(target_membership, "clients.edit_all"))
    ):
        raise PermissionError("Получателю нельзя назначить клиента: нужны права просмотра и изменения карточек клиентов.")
    client_query = select(Client).where(
        Client.id == client_id,
        Client.organization_id == organization.id,
        Client.is_archived.is_(False),
    )
    if not has_permission(membership, "clients.edit_all"):
        client_query = client_query.where(Client.owner_user_id == actor.id)
    client = (await session.execute(client_query)).scalar_one_or_none()
    if client is None:
        return False
    active_deals = (await session.execute(
        select(Deal).where(
            Deal.organization_id == organization.id,
            Deal.client_id == client.id,
            Deal.stage.not_in({"won", "lost"}),
        )
    )).scalars().all()
    open_tasks = (await session.execute(
        select(Task).where(
            Task.organization_id == organization.id,
            Task.client_id == client.id,
            Task.status == "open",
        )
    )).scalars().all()
    if active_deals and not (
        (has_permission(target_membership, "deals.view_own") or has_permission(target_membership, "deals.view_all"))
        and (has_permission(target_membership, "deals.edit_own") or has_permission(target_membership, "deals.edit_all"))
    ):
        raise PermissionError("Получателю нельзя передать активные сделки: нужны права просмотра и изменения сделок.")
    if open_tasks and not (
        (has_permission(target_membership, "tasks.view_own") or has_permission(target_membership, "tasks.view_all"))
        and (
            has_permission(target_membership, "tasks.edit_own")
            or has_permission(target_membership, "tasks.edit_all")
            or has_permission(target_membership, "tasks.complete_own")
            or has_permission(target_membership, "tasks.complete_all")
        )
    ):
        raise PermissionError("Получателю нельзя передать открытые задачи: нужны права просмотра и работы с задачами.")

    previous_owner_id = client.owner_user_id
    client.owner_user_id = target_user.id
    if previous_owner_id != target_user.id:
        # A pending reminder follows the client to the new responsible manager.
        client.contact_reminded_at = None
    for deal in active_deals:
        deal.owner_user_id = target_user.id
        if previous_owner_id != target_user.id:
            # The new owner must receive any pending follow-up notification.
            deal.next_contact_reminded_at = None
    for task in open_tasks:
        task.owner_user_id = target_user.id
        if previous_owner_id != target_user.id:
            # A reminder sent to the previous owner must not suppress the new one.
            task.reminded_at = None
    session.add(Activity(
        organization_id=organization.id,
        actor_user_id=actor.id,
        client_id=client.id,
        action="client.transferred",
        details=f"Клиент #{client.id} передан пользователю {target_telegram_id}; прежний владелец ID {previous_owner_id}",
    ))
    await session.commit()
    return True


async def list_archived_clients(
    session: AsyncSession, telegram_id: int, limit: int = 20
) -> list[Client]:
    context = await _member_context(session, telegram_id)
    if context is None:
        return []
    user, membership, organization = context
    if not (has_permission(membership, "clients.view_own") or has_permission(membership, "clients.view_all")):
        return []
    query = select(Client).where(
        Client.organization_id == organization.id,
        Client.is_archived.is_(True),
    )
    if not has_permission(membership, "clients.view_all"):
        query = query.where(Client.owner_user_id == user.id)
    result = await session.execute(query.order_by(Client.id.desc()).limit(limit))
    return list(result.scalars().all())


async def list_client_activity(
    session: AsyncSession, telegram_id: int, client_id: int, limit: int = 30
) -> list[Activity]:
    context = await _member_context(session, telegram_id)
    if context is None:
        return []
    _, _, organization = context
    if await get_client(session, telegram_id, client_id) is None:
        return []
    result = await session.execute(
        select(Activity).where(
            Activity.organization_id == organization.id,
            Activity.client_id == client_id,
        ).order_by(Activity.id.desc()).limit(limit)
    )
    return list(result.scalars().all())


async def set_client_followup(session: AsyncSession, telegram_id: int, client_id: int, due_at) -> bool:
    context = await _member_context(session, telegram_id)
    if context is None:
        return False
    user, membership, organization = context
    if not (has_permission(membership, "clients.edit_own") or has_permission(membership, "clients.edit_all")):
        raise PermissionError("У твоей роли нет права менять карточку клиента.")
    query = select(Client).where(
        Client.id == client_id,
        Client.organization_id == organization.id,
        Client.is_archived.is_(False),
    )
    if not has_permission(membership, "clients.edit_all"):
        query = query.where(Client.owner_user_id == user.id)
    client = (await session.execute(query)).scalar_one_or_none()
    if client is None:
        return False
    client.next_contact_at = due_at
    client.contact_reminded_at = None
    session.add(Activity(
        organization_id=organization.id,
        actor_user_id=user.id,
        client_id=client.id,
        action="client.followup_set" if due_at else "client.followup_cleared",
        details=(f"Следующий контакт: {due_at.isoformat()}" if due_at else "Дата следующего контакта очищена"),
    ))
    await session.commit()
    return True
