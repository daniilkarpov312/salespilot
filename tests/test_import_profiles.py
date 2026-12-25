import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.database.base import Base
from app.database import models  # noqa: F401
from app.services.accounts import accept_invitation, create_invitation, create_organization, get_active_membership, get_or_create_user
from app.services.import_export import (
    delete_import_mapping_profile, find_matching_import_mapping_profile,
    list_import_mapping_profiles, save_import_mapping_profile,
)


@pytest.mark.asyncio
async def test_import_mapping_profiles_are_shared_with_import_enabled_members():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    owner = type("TelegramUser", (), {"id": 991001, "username": "owner", "first_name": "Owner"})()
    manager = type("TelegramUser", (), {"id": 991002, "username": "manager", "first_name": "Manager"})()
    mapping = {"name": "ФИО клиента", "phone": "Мобильный", "email": "Почта"}

    async with factory() as session:
        await get_or_create_user(session, owner)
        await create_organization(session, owner.id, "Профили команды")
        invitation = await create_invitation(session, owner.id, "manager")
        await accept_invitation(session, manager, invitation.token)
        manager_context = await get_active_membership(session, manager.id)
        manager_context[1].permissions = {"clients.import": True}
        await session.commit()
        profile = await save_import_mapping_profile(session, owner.id, "Основная база", mapping)
        assert [p.id for p in await list_import_mapping_profiles(session, manager.id)] == [profile.id]
        matched = await find_matching_import_mapping_profile(
            session, manager.id, ["ФИО клиента", "Мобильный", "Почта", "Город"]
        )
        assert matched is not None and matched.mapping == mapping
        assert await find_matching_import_mapping_profile(session, manager.id, ["ФИО", "Телефон"]) is None
        with pytest.raises(PermissionError, match="только владелец или администратор"):
            await save_import_mapping_profile(session, manager.id, "Другой профиль", mapping)
        with pytest.raises(PermissionError, match="только владелец или администратор"):
            await delete_import_mapping_profile(session, manager.id, profile.id)
        await delete_import_mapping_profile(session, owner.id, profile.id)
        assert await list_import_mapping_profiles(session, owner.id) == []
    await engine.dispose()


@pytest.mark.asyncio
async def test_import_profile_name_and_mapping_validation():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    owner = type("TelegramUser", (), {"id": 991101, "username": "owner", "first_name": "Owner"})()
    async with factory() as session:
        await get_or_create_user(session, owner)
        with pytest.raises(ValueError, match="от 2 до 80"):
            await save_import_mapping_profile(session, owner.id, "X", {"name": "ФИО"})
        with pytest.raises(ValueError, match="имени или названия компании"):
            await save_import_mapping_profile(session, owner.id, "Без имени", {"phone": "Телефон"})
        await save_import_mapping_profile(session, owner.id, "Дубликат", {"name": "Имя"})
        with pytest.raises(ValueError, match="уже существует"):
            await save_import_mapping_profile(session, owner.id, "Дубликат", {"name": "ФИО"})
    await engine.dispose()
