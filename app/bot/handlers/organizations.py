from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

from app.bot.keyboards.main import more_menu_keyboard
from app.database.session import SessionFactory
from app.services.accounts import create_invitation, create_organization, list_user_organizations, switch_organization

from app.bot.ui import send_screen

router = Router(name="organizations")


@router.message(Command("orgcreate"))
async def create_org_handler(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    name = (message.text or "").partition(" ")[2].strip()
    try:
        async with SessionFactory() as session:
            organization = await create_organization(session, message.from_user.id, name)
    except ValueError as exc:
        await send_screen(message, str(exc))
        return
    await state.clear()\n    await send_screen(message, f"🏢 Организация «{organization.name}» создана и выбрана активной.", reply_markup=more_menu_keyboard())


@router.message(Command("orgs"))
@router.message(F.text == "🏢 Организация")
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


@router.message(Command("switch"))
async def switch_org_handler(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    raw_id = (message.text or "").partition(" ")[2].strip()
    if not raw_id.isdigit():
        await send_screen(message, "Сначала открой список рабочих пространств и выбери нужную организацию.")
        return
    async with SessionFactory() as session:
        changed = await switch_organization(session, message.from_user.id, int(raw_id))
    if changed:\n        await state.clear()\n    await send_screen(message, "Рабочее пространство переключено." if changed else "Организация не найдена или нет доступа.", reply_markup=more_menu_keyboard())


@router.message(Command("invite"))
async def invite_handler(message: Message) -> None:
    if message.from_user is None:
        return
    role = (message.text or "").partition(" ")[2].strip().lower() or "manager"
    try:
        async with SessionFactory() as session:
            invitation = await create_invitation(session, message.from_user.id, role)
        bot_user = await message.bot.get_me()
    except (ValueError, PermissionError) as exc:
        await send_screen(message, str(exc))
        return
    link = f"https://t.me/{bot_user.username}?start=invite_{invitation.token}"
    await send_screen(message, 
        f"Приглашение создано на 7 дней. Роль: {role}.\n"
        "Отправь эту ссылку сотруднику:\n" + link
    )
