from types import SimpleNamespace

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.database.base import Base
from app.database import models  # noqa: F401
from app.database.models import Activity, Deal, Membership, Task, User
from app.services.clients import add_client, list_clients, transfer_client
from app.services.audit import list_audit_events
from app.services.pipelines import add_pipeline_stage
from app.services.accounts import (
    accept_invitation,
    change_member_role,
    create_invitation,
    create_organization,
    get_active_membership,
    get_or_create_user,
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
        assert await change_member_role(session, owner_tg.id, staff_tg.id, "observer") is True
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
        open_task = Task(organization_id=team.id, client_id=client.id, owner_user_id=owner_user.id, title="Открытая", status="open")
        completed_task = Task(organization_id=team.id, client_id=client.id, owner_user_id=owner_user.id, title="Завершённая", status="done")
        session.add_all([deal, open_task, completed_task])
        await session.commit()
        assert await transfer_client(session, owner_tg.id, client.id, staff_tg.id) is True
        staff_user = (await session.execute(select(User).where(User.telegram_id == staff_tg.id))).scalar_one()
        await session.refresh(deal)
        await session.refresh(open_task)
        await session.refresh(completed_task)
        assert deal.owner_user_id == staff_user.id
        assert open_task.owner_user_id == staff_user.id
        assert completed_task.owner_user_id == owner_user.id
        assert (await session.execute(select(Activity).where(Activity.client_id == client.id, Activity.action == "client.transferred"))).scalar_one_or_none() is not None
        owner_user = (await session.execute(select(User).where(User.telegram_id == owner_tg.id))).scalar_one()
        staff_user = (await session.execute(select(User).where(User.telegram_id == staff_tg.id))).scalar_one()
        open_task = Task(
            organization_id=team.id, owner_user_id=owner_user.id, client_id=client.id,
            title="Открытая задача", status="open",
        )
        completed_task = Task(
            organization_id=team.id, owner_user_id=owner_user.id, client_id=client.id,
            title="Завершённая задача", status="done",
        )
        deal = Deal(
            organization_id=team.id, owner_user_id=owner_user.id, client_id=client.id,
            title="Сделка по клиенту",
        )
        session.add_all([open_task, completed_task, deal])
        await session.commit()
        # A second transfer must move linked work as well as the client.
        assert await transfer_client(session, owner_tg.id, client.id, staff_tg.id) is False
        assert open_task.owner_user_id == owner_user.id
        staff_clients = await list_clients(session, staff_tg.id)
        assert [item.id for item in staff_clients] == [client.id]

        assert await switch_organization(session, owner_tg.id, personal.id) is True
        assert [item.id for item in await list_clients(session, owner_tg.id)] == [personal_client.id]
        assert await switch_organization(session, owner_tg.id, team.id) is True

        owner = (await session.execute(select(User).where(User.telegram_id == owner_tg.id))).scalar_one()
        memberships = (await session.execute(
            select(Membership).where(Membership.user_id == owner.id)
        )).scalars().all()
        assert len(memberships) == 2

    await engine.dispose()
