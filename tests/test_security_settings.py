from types import SimpleNamespace

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.database.base import Base
from app.database import models  # noqa: F401
from app.database.models import Activity, User
from app.services.accounts import (
    accept_invitation,
    create_invitation,
    create_organization,
    get_or_create_user,
    get_organization_security_settings,
    update_organization_security_setting,
)
from app.services.clients import add_client
from app.services.import_export import list_exportable_clients


@pytest.mark.asyncio
async def test_owner_security_settings_control_admin_invites_and_member_exports():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)

    owner_tg = SimpleNamespace(id=992001, username="security_owner", first_name="Owner")
    admin_tg = SimpleNamespace(id=992002, username="security_admin", first_name="Admin")
    invited_tg = SimpleNamespace(id=992003, username="security_invited", first_name="Invited")

    async with factory() as session:
        await get_or_create_user(session, owner_tg)
        organization = await create_organization(session, owner_tg.id, "Безопасная команда")
        admin_invitation = await create_invitation(session, owner_tg.id, "admin")
        await accept_invitation(session, admin_tg, admin_invitation.token)

        settings = await get_organization_security_settings(session, owner_tg.id)
        assert settings == {"admin_invites": True, "member_exports": True}

        # An admin can invite staff while the owner allows it.
        pending = await create_invitation(session, admin_tg.id, "manager")
        assert pending.is_active is True

        settings = await update_organization_security_setting(
            session, owner_tg.id, "admin_invites", False
        )
        assert settings["admin_invites"] is False
        with pytest.raises(PermissionError, match="отключил"):
            await create_invitation(session, admin_tg.id, "observer")
        owner_invitation = await create_invitation(session, owner_tg.id, "manager")
        assert owner_invitation.is_active is True

        # Existing admin invitations are revalidated when the invite is accepted.
        with pytest.raises(ValueError, match="владелец отключил"):
            await accept_invitation(session, invited_tg, pending.token)
        await session.refresh(pending)
        assert pending.is_active is False

        client = await add_client(session, owner_tg.id, "Клиент для экспорта", "+79990002211")
        settings = await update_organization_security_setting(
            session, owner_tg.id, "member_exports", False
        )
        assert settings["member_exports"] is False
        with pytest.raises(PermissionError, match="отключил экспорт"):
            await list_exportable_clients(session, admin_tg.id)
        assert [item.id for item in await list_exportable_clients(session, owner_tg.id)] == [client.id]

        with pytest.raises(PermissionError, match="только владелец"):
            await get_organization_security_settings(session, admin_tg.id)
        with pytest.raises(PermissionError, match="только владелец"):
            await update_organization_security_setting(
                session, admin_tg.id, "member_exports", True
            )

        events = (await session.execute(
            select(Activity).where(
                Activity.organization_id == organization.id,
                Activity.action == "organization.security_setting_changed",
            )
        )).scalars().all()
        owner_user = (await session.execute(
            select(User).where(User.telegram_id == owner_tg.id)
        )).scalar_one()
        assert len(events) == 2
        assert {event.actor_user_id for event in events} == {owner_user.id}

    await engine.dispose()


def test_organization_security_controls_are_owner_menu_only_and_button_driven():
    from app.bot.keyboards.main import organization_menu_keyboard, organization_security_keyboard

    owner_menu = [button.text for row in organization_menu_keyboard(is_owner=True).keyboard for button in row]
    member_menu = [button.text for row in organization_menu_keyboard(is_owner=False).keyboard for button in row]
    security_menu = [button.text for row in organization_security_keyboard().keyboard for button in row]

    assert "🔐 Безопасность" in owner_menu
    assert "🔐 Безопасность" not in member_menu
    assert "🔁 Приглашения администраторам" in security_menu
    assert "🔁 Экспорт клиентской базы" in security_menu
    assert "⬅️ В организацию" in security_menu
