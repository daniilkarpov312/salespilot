from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.database.base import Base
from app.database import models  # noqa: F401
from app.database.models import Activity, Deal, Invitation, Membership, Task, User
from app.services.clients import add_client, add_client_note, list_clients, transfer_client
from app.services.audit import list_audit_events
from app.services.analytics import get_dashboard_stats
from app.services.import_export import import_clients, list_exportable_clients
from app.services.pipelines import add_pipeline_stage
from app.services.deals import create_deal, update_deal_stage
from app.services.tasks import create_task, update_task
from app.services.sales_targets import get_sales_target_progress, set_sales_target
from app.services.accounts import (
    accept_invitation,
    change_member_role,
    create_invitation,
    create_organization,
    get_active_membership,
    get_or_create_user,
    remove_member,
    switch_organization,
)


@pytest.mark.asyncio
async def test_multiple_workspaces_invitation_and_switching():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)

    owner_tg = SimpleNamespace(id=880001, username="owner", first_name="Owner")
    staff_tg = SimpleNamespace(id=880002, username="staff", first_name="Staff")

    async with factory() as session:
        _, personal = await get_or_create_user(session, owner_tg)
        personal_client = await add_client(session, owner_tg.id, "Личный клиент", "+79990001111")
        team = await create_organization(session, owner_tg.id, "Команда тест")
        active = await get_active_membership(session, owner_tg.id)
        assert active[2].id == team.id

        assert await switch_organization(session, owner_tg.id, personal.id) is True
        assert (await get_active_membership(session, owner_tg.id))[2].id == personal.id
        assert await switch_organization(session, owner_tg.id, team.id) is True
        assert await list_clients(session, owner_tg.id) == []

        invitation = await create_invitation(session, owner_tg.id, "manager")
        with pytest.raises(ValueError, match="владелец"):
            await accept_invitation(session, owner_tg, invitation.token)
        joined = await accept_invitation(session, staff_tg, invitation.token)
        assert joined.id == team.id
        owner_audit = await list_audit_events(session, owner_tg.id)
        audit_actions = {event.action for event, _actor in owner_audit}
        assert {"organization.created", "invitation.created", "invitation.accepted"} <= audit_actions

        staff_context = await get_active_membership(session, staff_tg.id)
        assert staff_context[1].role == "manager"
        assert staff_context[2].id == team.id
        with pytest.raises(PermissionError, match="только владелец"):
            await change_member_role(session, staff_tg.id, staff_tg.id, "observer")
        active_member_invitation = await create_invitation(session, owner_tg.id, "observer")
        with pytest.raises(ValueError, match="уже состоишь"):
            await accept_invitation(session, staff_tg, active_member_invitation.token)
        with pytest.raises(PermissionError):
            await list_audit_events(session, staff_tg.id)
        with pytest.raises(PermissionError):
            await add_pipeline_stage(session, staff_tg.id, "restricted", "Недоступный этап")

        staff_context[1].permissions = {"clients.view_all": True}
        staff_context[1].is_active = False
        await session.commit()
        renewed_invitation = await create_invitation(session, owner_tg.id, "manager")
        await accept_invitation(session, staff_tg, renewed_invitation.token)
        renewed_context = await get_active_membership(session, staff_tg.id)
        assert renewed_context[1].permissions == {}
        assert renewed_context[1].role == "manager"
        renewed_context[1].permissions = {"clients.view_all": True, "team.manage": True}
        await session.commit()
        pending_admin_invitation = await create_invitation(session, staff_tg.id, "observer")
        outsider_tg = SimpleNamespace(id=880003, username="outsider", first_name="Outsider")
        assert await change_member_role(session, owner_tg.id, staff_tg.id, "observer") is True
        assert pending_admin_invitation.is_active is False
        with pytest.raises(ValueError, match="недействительно"):
            await accept_invitation(session, outsider_tg, pending_admin_invitation.token)
        demoted_context = await get_active_membership(session, staff_tg.id)
        assert demoted_context[1].role == "observer"
        assert demoted_context[1].permissions == {}
        from app.services.permissions import has_permission
        assert has_permission(demoted_context[1], "clients.view_all") is False
        assert has_permission(demoted_context[1], "team.manage") is False

        await switch_organization(session, owner_tg.id, team.id)
        client = await add_client(session, owner_tg.id, "Передаваемый клиент", "+79995550000")
        with pytest.raises(PermissionError, match="Получателю"):
            await transfer_client(session, owner_tg.id, client.id, staff_tg.id)
        assert await change_member_role(session, owner_tg.id, staff_tg.id, "manager") is True
        owner_user = (await session.execute(select(User).where(User.telegram_id == owner_tg.id))).scalar_one()
        deal = Deal(organization_id=team.id, client_id=client.id, owner_user_id=owner_user.id, title="Сделка")
        closed_deal = Deal(organization_id=team.id, client_id=client.id, owner_user_id=owner_user.id, title="Закрытая сделка", stage="won")
        open_task = Task(organization_id=team.id, client_id=client.id, owner_user_id=owner_user.id, title="Открытая", status="open")
        completed_task = Task(organization_id=team.id, client_id=client.id, owner_user_id=owner_user.id, title="Завершённая", status="done")
        session.add_all([deal, closed_deal, open_task, completed_task])
        reminder_sent_at = datetime.now(timezone.utc)
        client.contact_reminded_at = reminder_sent_at
        deal.next_contact_reminded_at = reminder_sent_at
        closed_deal.next_contact_reminded_at = reminder_sent_at
        open_task.reminded_at = reminder_sent_at
        completed_task.reminded_at = reminder_sent_at
        await session.commit()
        staff_context = await get_active_membership(session, staff_tg.id)
        staff_context[1].permissions = {
            "clients.view_own": False,
            "clients.edit_own": True,
        }
        await session.commit()
        with pytest.raises(PermissionError, match="просмотра и изменения"):
            await transfer_client(session, owner_tg.id, client.id, staff_tg.id)
        staff_context[1].permissions = {
            "clients.edit_own": True,
            "deals.view_own": True,
            "deals.edit_own": False,
        }
        await session.commit()
        with pytest.raises(PermissionError, match="активные сделки"):
            await transfer_client(session, owner_tg.id, client.id, staff_tg.id)
        staff_context[1].permissions = {"tasks.view_own": False}
        await session.commit()
        with pytest.raises(PermissionError, match="открытые задачи"):
            await transfer_client(session, owner_tg.id, client.id, staff_tg.id)
        staff_context[1].permissions = {}
        await session.commit()
        assert await transfer_client(session, owner_tg.id, client.id, staff_tg.id) is True
        staff_user = (await session.execute(select(User).where(User.telegram_id == staff_tg.id))).scalar_one()
        await session.refresh(deal)
        await session.refresh(closed_deal)
        await session.refresh(open_task)
        await session.refresh(completed_task)
        assert deal.owner_user_id == staff_user.id
        assert deal.next_contact_reminded_at is None
        assert closed_deal.owner_user_id == owner_user.id
        assert closed_deal.next_contact_reminded_at is not None
        assert open_task.owner_user_id == staff_user.id
        assert open_task.reminded_at is None
        assert completed_task.owner_user_id == owner_user.id
        assert completed_task.reminded_at is not None
        await session.refresh(client)
        assert client.contact_reminded_at is None
        assert (await session.execute(select(Activity).where(Activity.client_id == client.id, Activity.action == "client.transferred"))).scalar_one_or_none() is not None
        staff_clients = await list_clients(session, staff_tg.id)
        assert [item.id for item in staff_clients] == [client.id]

        # Removing a team member revokes membership without deleting the account;
        # active work is reassigned while completed history is preserved.
        assert await remove_member(session, owner_tg.id, staff_tg.id) is True
        removed_membership = (await session.execute(
            select(Membership).where(
                Membership.user_id == staff_user.id,
                Membership.organization_id == team.id,
            )
        )).scalar_one()
        assert removed_membership.is_active is False
        assert (await session.execute(select(User).where(User.id == staff_user.id))).scalar_one_or_none() is not None
        await session.refresh(client)
        await session.refresh(deal)
        await session.refresh(closed_deal)
        await session.refresh(open_task)
        await session.refresh(completed_task)
        assert client.owner_user_id == owner_user.id
        assert deal.owner_user_id == owner_user.id
        assert closed_deal.owner_user_id == owner_user.id
        assert open_task.owner_user_id == owner_user.id
        assert completed_task.owner_user_id == owner_user.id
        assert (await session.execute(
            select(Activity).where(
                Activity.organization_id == team.id,
                Activity.client_id == client.id,
                Activity.action == "client.transferred",
            )
        )).scalar_one_or_none() is not None
        assert (await session.execute(
            select(Activity).where(
                Activity.organization_id == team.id,
                Activity.client_id == client.id,
                Activity.action == "client.reassigned_after_member_removal",
            )
        )).scalar_one_or_none() is not None
        assert (await session.execute(
            select(Activity).where(
                Activity.organization_id == team.id,
                Activity.action == "membership.removed",
            )
        )).scalar_one_or_none() is not None

        assert await switch_organization(session, owner_tg.id, personal.id) is True
        assert [item.id for item in await list_clients(session, owner_tg.id)] == [personal_client.id]
        assert await switch_organization(session, owner_tg.id, team.id) is True

        owner = (await session.execute(select(User).where(User.telegram_id == owner_tg.id))).scalar_one()
        memberships = (await session.execute(
            select(Membership).where(Membership.user_id == owner.id)
        )).scalars().all()
        assert len(memberships) == 2

    await engine.dispose()


@pytest.mark.asyncio
async def test_owner_can_remove_member_without_deleting_account_or_crm_history():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)

    owner_tg = SimpleNamespace(id=881001, username="owner", first_name="Owner")
    staff_tg = SimpleNamespace(id=881002, username="staff", first_name="Staff")

    async with factory() as session:
        _, _ = await get_or_create_user(session, owner_tg)
        organization = await create_organization(session, owner_tg.id, "Команда удаления")
        invitation = await create_invitation(session, owner_tg.id, "manager")
        await accept_invitation(session, staff_tg, invitation.token)
        staff_client = await add_client(session, staff_tg.id, "Клиент сотрудника", "+79991112233")
        staff_user = (await session.execute(
            select(User).where(User.telegram_id == staff_tg.id)
        )).scalar_one()
        staff_deal = Deal(
            organization_id=organization.id, client_id=staff_client.id,
            owner_user_id=staff_user.id, title="Активная сделка сотрудника",
        )
        staff_closed_deal = Deal(
            organization_id=organization.id, client_id=staff_client.id,
            owner_user_id=staff_user.id, title="Закрытая сделка сотрудника", stage="won",
        )
        staff_task = Task(
            organization_id=organization.id, client_id=staff_client.id,
            owner_user_id=staff_user.id, title="Открытая задача сотрудника",
        )
        staff_completed_task = Task(
            organization_id=organization.id, client_id=staff_client.id,
            owner_user_id=staff_user.id, title="Завершённая задача сотрудника", status="done",
        )
        session.add_all([staff_deal, staff_closed_deal, staff_task, staff_completed_task])
        reminder_sent_at = datetime.now(timezone.utc)
        staff_client.contact_reminded_at = reminder_sent_at
        staff_deal.next_contact_reminded_at = reminder_sent_at
        staff_closed_deal.next_contact_reminded_at = reminder_sent_at
        staff_task.reminded_at = reminder_sent_at
        staff_completed_task.reminded_at = reminder_sent_at
        await session.commit()
        staff_membership = (await session.execute(
            select(Membership).where(
                Membership.user_id == (await session.execute(
                    select(User.id).where(User.telegram_id == staff_tg.id)
                )).scalar_one(),
                Membership.organization_id == organization.id,
            )
        )).scalar_one()
        staff_membership.permissions = {"team.manage": True}
        await session.commit()
        staff_invitation = await create_invitation(session, staff_tg.id, "observer")
        outsider_tg = SimpleNamespace(id=881003, username="outsider", first_name="Outsider")

        with pytest.raises(PermissionError, match="только владелец"):
            await remove_member(session, staff_tg.id, owner_tg.id)

        assert await remove_member(session, owner_tg.id, staff_tg.id) is True
        revoked_invitation = await session.get(Invitation, staff_invitation.id)
        assert revoked_invitation is not None and revoked_invitation.is_active is False
        # Simulate a race where an invite is committed just after member removal.
        revoked_invitation.is_active = True
        await session.commit()
        async with factory() as invite_session:
            with pytest.raises(ValueError, match="больше нет права"):
                await accept_invitation(invite_session, outsider_tg, staff_invitation.token)
        await session.refresh(revoked_invitation)
        assert revoked_invitation.is_active is False
        staff_user = (await session.execute(
            select(User).where(User.telegram_id == staff_tg.id)
        )).scalar_one()
        membership = (await session.execute(
            select(Membership).where(
                Membership.user_id == staff_user.id,
                Membership.organization_id == organization.id,
            )
        )).scalar_one()
        assert membership.is_active is False
        assert staff_user.active_organization_id is None
        refreshed_client = await session.get(type(staff_client), staff_client.id)
        assert refreshed_client is not None
        owner_user = (await session.execute(
            select(User).where(User.telegram_id == owner_tg.id)
        )).scalar_one()
        assert refreshed_client.owner_user_id == owner_user.id
        for record in (staff_deal, staff_task):
            await session.refresh(record)
            assert record.owner_user_id == owner_user.id
        assert staff_deal.next_contact_reminded_at is None
        assert staff_task.reminded_at is None
        for record in (staff_closed_deal, staff_completed_task):
            await session.refresh(record)
            assert record.owner_user_id == staff_user.id
        assert staff_closed_deal.next_contact_reminded_at is not None
        assert staff_completed_task.reminded_at is not None
        await session.refresh(staff_client)
        assert staff_client.contact_reminded_at is None
        assert (await session.execute(
            select(Activity).where(
                Activity.organization_id == organization.id,
                Activity.action == "deal.reassigned_after_member_removal",
            )
        )).scalar_one_or_none() is not None
        assert (await session.execute(
            select(Activity).where(
                Activity.organization_id == organization.id,
                Activity.action == "task.reassigned_after_member_removal",
            )
        )).scalar_one_or_none() is not None
        with pytest.raises(ValueError, match="не найден"):
            await remove_member(session, owner_tg.id, staff_tg.id)
        event = (await session.execute(
            select(Activity).where(
                Activity.organization_id == organization.id,
                Activity.action == "membership.removed",
            )
        )).scalar_one()
        assert "881002" in event.details

    await engine.dispose()


@pytest.mark.asyncio
async def test_client_audit_history_respects_client_visibility():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    owner_tg = SimpleNamespace(id=881001, username="audit_owner", first_name="Owner")
    staff_tg = SimpleNamespace(id=881002, username="audit_staff", first_name="Staff")

    async with factory() as session:
        await get_or_create_user(session, owner_tg)
        await create_organization(session, owner_tg.id, "Audit visibility")
        invitation = await create_invitation(session, owner_tg.id, "manager")
        await accept_invitation(session, staff_tg, invitation.token)

        owner_client = await add_client(session, owner_tg.id, "Клиент владельца", "+79990001001")
        staff_client = await add_client(session, staff_tg.id, "Клиент сотрудника", "+79990001002")
        assert await add_client_note(session, owner_tg.id, owner_client.id, "Закрытая заметка владельца")
        assert await add_client_note(session, staff_tg.id, staff_client.id, "Заметка сотрудника")
        owner_deal = await create_deal(session, owner_tg.id, owner_client.id, "Сделка владельца", 10000)
        staff_deal = await create_deal(session, staff_tg.id, staff_client.id, "Сделка сотрудника", 20000)
        owner_task = await create_task(session, owner_tg.id, "Задача владельца")
        staff_task = await create_task(session, staff_tg.id, "Задача сотрудника")
        await set_sales_target(session, owner_tg.id, 100_000)
        await set_sales_target(session, owner_tg.id, 200_000, staff_tg.id)

        owner_context = await get_active_membership(session, owner_tg.id)
        staff_context = await get_active_membership(session, staff_tg.id)
        staff_context[1].permissions = {
            "audit.view": True,
            "clients.view_own": True,
            "deals.view_own": True,
            "deals.view_all": False,
            "deals.edit_all": True,
            "tasks.view_own": True,
            "tasks.view_all": False,
            "tasks.edit_all": True,
            "targets.view_own": True,
            "targets.view_all": False,
        }
        await session.commit()
        # The staff member may edit these rows but must not see their audit
        # events because the underlying records belong to the owner.
        assert await update_deal_stage(session, staff_tg.id, owner_deal.id, "negotiation") is True
        assert await update_task(session, staff_tg.id, owner_task.id, title="Задача владельца обновлена") is True
        # Conversely, events performed by the owner on staff-owned rows remain
        # visible to the staff member because record ownership, not actor ID,
        # determines row-level visibility.
        assert await update_deal_stage(session, owner_tg.id, staff_deal.id, "negotiation") is True
        assert await update_task(session, owner_tg.id, staff_task.id, title="Задача сотрудника обновлена") is True
        staff_context[1].permissions = {
            "audit.view": True,
            "clients.view_own": True,
            "deals.view_own": True,
            "tasks.view_own": True,
        }
        await session.commit()

        # Audit access must not bypass record visibility in either a client
        # history request or the organization-wide feed.
        assert await list_audit_events(session, staff_tg.id, client_id=owner_client.id) == []
        own_history = await list_audit_events(session, staff_tg.id, client_id=staff_client.id)
        assert any(event.action == "client.note" for event, _actor in own_history)
        organization_history = await list_audit_events(session, staff_tg.id)
        assert any(event.details == "Заметка сотрудника" for event, _actor in organization_history)
        assert not any(event.details == "Закрытая заметка владельца" for event, _actor in organization_history)
        assert not any(event.deal_id == owner_deal.id for event, _actor in organization_history)
        assert not any(event.task_id == owner_task.id for event, _actor in organization_history)
        assert any(event.deal_id == staff_deal.id for event, _actor in organization_history)
        assert any(event.task_id == staff_task.id for event, _actor in organization_history)
        assert any(event.target_user_id == staff_context[0].id for event, _actor in organization_history)
        assert not any(event.target_user_id == owner_context[0].id for event, _actor in organization_history)

        owner_history = await list_audit_events(session, owner_tg.id, client_id=owner_client.id)
        assert any(event.action == "client.note" for event, _actor in owner_history)

    await engine.dispose()


@pytest.mark.asyncio
async def test_import_is_scoped_to_active_organization_and_assigns_importer():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    owner_tg = SimpleNamespace(id=880031, username="owner_import", first_name="Owner")
    staff_tg = SimpleNamespace(id=880032, username="staff_import", first_name="Staff")

    async with factory() as session:
        owner_user, personal = await get_or_create_user(session, owner_tg)
        personal_client = await add_client(
            session, owner_tg.id, "Личный клиент", "+79990003333"
        )
        team = await create_organization(session, owner_tg.id, "Импорт тест")
        invitation = await create_invitation(session, owner_tg.id, "manager")
        await accept_invitation(session, staff_tg, invitation.token)
        staff_context = await get_active_membership(session, staff_tg.id)
        staff_user, staff_membership, active_team = staff_context
        assert active_team.id == team.id
        staff_membership.permissions = {"clients.import": True}
        await session.commit()

        imported, skipped = await import_clients(session, staff_tg.id, [
            {
                "name": "Клиент из командного импорта",
                "phone": "+7 (999) 000-33-33",
                "type": "person",
            }
        ])
        assert (imported, skipped) == (1, 0)
        team_clients = await list_clients(session, staff_tg.id)
        assert len(team_clients) == 1
        assert team_clients[0].name == "Клиент из командного импорта"
        assert team_clients[0].organization_id == team.id
        assert team_clients[0].owner_user_id == staff_user.id

        # The same phone in a different workspace is not a duplicate.
        assert personal_client.organization_id == personal.id
        assert personal_client.owner_user_id == owner_user.id
        assert personal_client.phone == "+79990003333"

    await engine.dispose()


@pytest.mark.asyncio
async def test_export_requires_view_permission_and_respects_client_ownership():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    owner_tg = SimpleNamespace(id=880041, username="owner_export", first_name="Owner")
    staff_tg = SimpleNamespace(id=880042, username="staff_export", first_name="Staff")

    async with factory() as session:
        await get_or_create_user(session, owner_tg)
        team = await create_organization(session, owner_tg.id, "Экспорт тест")
        owner_client = await add_client(session, owner_tg.id, "Клиент владельца", "+79990004441")
        invitation = await create_invitation(session, owner_tg.id, "manager")
        await accept_invitation(session, staff_tg, invitation.token)
        staff_context = await get_active_membership(session, staff_tg.id)
        staff_user, staff_membership, active_team = staff_context
        assert active_team.id == team.id
        staff_client = await add_client(session, staff_tg.id, "Клиент менеджера", "+79990004442")

        staff_membership.permissions = {
            "clients.export": True,
            "clients.view_own": False,
            "clients.view_all": False,
        }
        await session.commit()
        with pytest.raises(PermissionError, match="просматривать клиентов"):
            await list_exportable_clients(session, staff_tg.id)

        staff_membership.permissions = {
            "clients.export": True,
            "clients.view_own": True,
            "clients.view_all": False,
        }
        await session.commit()
        own_export = await list_exportable_clients(session, staff_tg.id)
        assert [client.id for client in own_export] == [staff_client.id]

        staff_membership.permissions = {
            "clients.export": True,
            "clients.view_own": False,
            "clients.view_all": True,
        }
        await session.commit()
        all_export = await list_exportable_clients(session, staff_tg.id)
        assert {client.id for client in all_export} == {owner_client.id, staff_client.id}
        assert all(client.organization_id == team.id for client in all_export)
        assert staff_user.id == staff_client.owner_user_id

    await engine.dispose()


@pytest.mark.asyncio
async def test_dashboard_analytics_respects_client_deal_and_task_visibility():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    owner_tg = SimpleNamespace(id=880051, username="owner_analytics", first_name="Owner")
    staff_tg = SimpleNamespace(id=880052, username="staff_analytics", first_name="Staff")

    async with factory() as session:
        await get_or_create_user(session, owner_tg)
        await create_organization(session, owner_tg.id, "Аналитика и доступ")
        invitation = await create_invitation(session, owner_tg.id, "manager")
        await accept_invitation(session, staff_tg, invitation.token)
        staff_context = await get_active_membership(session, staff_tg.id)
        staff_client = await add_client(session, staff_tg.id, "Скрытый клиент")
        await create_deal(session, staff_tg.id, staff_client.id, "Скрытая сделка", 10000)
        await create_task(session, staff_tg.id, "Скрытая задача")
        staff_context[1].permissions = {
            "analytics.view_own": True,
            "clients.view_own": False,
            "clients.view_all": False,
            "deals.view_own": False,
            "deals.view_all": False,
            "tasks.view_own": False,
            "tasks.view_all": False,
        }
        await session.commit()

        stats = await get_dashboard_stats(session, staff_tg.id)
        assert stats is not None
        assert stats["clients"] == 0
        assert stats["deals"] == 0
        assert stats["open_tasks"] == 0
        assert stats["won"] == 0
        assert all(item["count"] == 0 and item["amount"] == 0 for item in stats["funnel"])

        staff_context[1].permissions = {
            "analytics.view_own": True,
            "clients.view_own": True,
            "deals.view_own": True,
            "tasks.view_own": True,
        }
        await session.commit()
        visible_stats = await get_dashboard_stats(session, staff_tg.id)
        assert visible_stats["clients"] == 1
        assert visible_stats["deals"] == 1
        assert visible_stats["open_tasks"] == 1

    await engine.dispose()



@pytest.mark.asyncio
async def test_owner_can_assign_and_view_team_sales_targets():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    owner_tg = SimpleNamespace(id=880061, username="owner_targets", first_name="Owner")
    staff_tg = SimpleNamespace(id=880062, username="staff_targets", first_name="Staff")

    async with factory() as session:
        await get_or_create_user(session, owner_tg)
        await create_organization(session, owner_tg.id, "Планы команды")
        invitation = await create_invitation(session, owner_tg.id, "manager")
        await accept_invitation(session, staff_tg, invitation.token)

        staff_client = await add_client(session, staff_tg.id, "Клиент менеджера")
        deal = await create_deal(session, staff_tg.id, staff_client.id, "Сделка менеджера", 100_000)
        assert await update_deal_stage(session, staff_tg.id, deal.id, "won") is True

        target = await set_sales_target(session, owner_tg.id, 200_000, staff_tg.id)
        assert target.amount_target_minor == 200_000
        target_audit = await list_audit_events(session, owner_tg.id)
        target_event = next(
            event for event, _actor in target_audit
            if event.action == "sales_target.set"
        )
        assert "200000" not in (target_event.details or "")
        assert str(staff_tg.id) not in (target_event.details or "")

        # A manager with audit access but only own-target visibility must not
        # learn that the owner changed a separate target.
        await set_sales_target(session, owner_tg.id, 100_000)
        staff_context = await get_active_membership(session, staff_tg.id)
        staff_context[1].permissions = {
            "audit.view": True,
            "targets.view_own": True,
            "targets.view_all": False,
        }
        await session.commit()
        staff_history = await list_audit_events(session, staff_tg.id)
        assert any(
            event.action == "sales_target.set" and event.target_user_id == staff_context[0].id
            for event, _actor in staff_history
        )
        assert not any(
            event.action == "sales_target.set" and event.target_user_id != staff_context[0].id
            for event, _actor in staff_history
        )

        owner_progress = await get_sales_target_progress(session, owner_tg.id, staff_tg.id)
        assert owner_progress["target_minor"] == 200_000
        assert owner_progress["sold_minor"] == 100_000
        assert owner_progress["progress"] == 50

        staff_progress = await get_sales_target_progress(session, staff_tg.id)
        assert staff_progress["target_minor"] == 200_000
        with pytest.raises(PermissionError, match="просматривать план другого"):
            await get_sales_target_progress(session, staff_tg.id, owner_tg.id)
        with pytest.raises(PermissionError, match="задавать план другому"):
            await set_sales_target(session, staff_tg.id, 100_000, owner_tg.id)

    await engine.dispose()

