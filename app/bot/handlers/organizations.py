from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import Message
from aiogram.fsm.state import State, StatesGroup

from app.bot.keyboards.main import organization_menu_keyboard, organization_switch_keyboard

from app.bot.keyboards.main import more_menu_keyboard
from app.database.session import SessionFactory
from app.services.accounts import create_organization, list_user_organizations, switch_organization

from app.bot.ui import send_screen

router = Router(name="organizations")


class OrganizationForm(StatesGroup):
    create_name = State()
    switch_choice = State()


@router.message(F.text == "➕ Создать пространство")
async def create_org_handler(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    name = (message.text or "").partition(" ")[2].strip()
    if not name:
        await state.set_state(OrganizationForm.create_name)
        await send_screen(message, "Напиши название нового рабочего пространства.", reply_markup=organization_menu_keyboard())
        return
    try:
        async with SessionFactory() as session:
            organization = await create_organization(session, message.from_user.id, name)
    except ValueError as exc:
        await send_screen(message, str(exc))
        return
    await state.clear()
    await send_screen(message, f"🏢 Организация «{organization.name}» создана и выбрана активной.", reply_markup=organization_menu_keyboard())


@router.message(Command("orgs"))
@router.message(F.text.in_({"🏢 Организация", "📋 Мои пространства"}))
async def list_orgs_handler(message: Message) -> None:
    if message.from_user is None:
        return
    async with SessionFactory() as session:
        organizations = await list_user_organizations(session, message.from_user.id)
    if not organizations:
        await send_screen(message, "Рабочие пространства не найдены. Сначала открой главное меню.", reply_markup=more_menu_keyboard())
        return
    lines = ["🏢 Твои рабочие пространства:"]
    for organization, membership, active_id in organizations:
        marker = " ✓" if organization.id == active_id else ""
        lines.append(f"#{organization.id} · {organization.name} · {membership.role}{marker}")
    lines.append("")
    await send_screen(message, "\n".join(lines), reply_markup=more_menu_keyboard())


@router.message(F.text == "🔄 Сменить пространство")
async def switch_org_handler(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    async with SessionFactory() as session:
        organizations = await list_user_organizations(session, message.from_user.id)
    if not organizations:
        await send_screen(message, "Нет доступных рабочих пространств.", reply_markup=organization_menu_keyboard())
        return
    items = [(organization.id, organization.name) for organization, _, _ in organizations]
    await state.set_state(OrganizationForm.switch_choice)
    await send_screen(message, "Выбери рабочее пространство:", reply_markup=organization_switch_keyboard(items))



@router.message(OrganizationForm.create_name)
async def create_org_name(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    name = (message.text or "").strip()
    try:
        async with SessionFactory() as session:
            organization = await create_organization(session, message.from_user.id, name)
    except ValueError as exc:
        await send_screen(message, str(exc), reply_markup=organization_menu_keyboard())
        return
    await state.clear()
    await send_screen(message, f"🏢 Пространство «{organization.name}» создано и выбрано активным.", reply_markup=organization_menu_keyboard())


@router.message(OrganizationForm.switch_choice, F.text.startswith("🏢 "))
async def choose_org(message: Message, state: FSMContext) -> None:
    import re
    match = re.search(r"#(\d+)$", message.text or "")
    if not match or message.from_user is None:
        await send_screen(message, "Не удалось определить пространство. Выбери его из списка.")
        return
    async with SessionFactory() as session:
        changed = await switch_organization(session, message.from_user.id, int(match.group(1)))
    await state.clear()
    await send_screen(message, "Рабочее пространство переключено." if changed else "Организация не найдена или нет доступа.", reply_markup=organization_menu_keyboard())


@router.message(OrganizationForm.switch_choice, F.text == "⬅️ В организацию")
async def cancel_org_switch(message: Message, state: FSMContext) -> None:
    await state.clear()
    await send_screen(message, "Рабочие пространства.", reply_markup=organization_menu_keyboard())
