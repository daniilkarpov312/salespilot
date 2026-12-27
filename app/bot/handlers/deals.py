from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from aiogram.types import CallbackQuery, Message
from app.bot.keyboards.main import (
    deal_select_keyboard, deal_stage_keyboard, pipeline_select_keyboard,
    deal_client_select_keyboard, deal_details_fields_keyboard,
    deal_list_keyboard, deal_card_keyboard, deal_task_input_keyboard, deal_task_due_keyboard, deal_lost_reason_keyboard,
    deals_menu_keyboard, clients_menu_keyboard, deal_next_contact_keyboard,
)
from app.database.session import SessionFactory
from app.services.deals import create_deal, get_deal, list_deals, update_deal_details, update_deal_stage, list_deal_history
from app.services.tasks import create_task
from app.services.clients import get_client, list_clients
from app.services.accounts import get_active_membership
from app.services.permissions import has_permission
from app.services.pipelines import list_pipelines, list_pipeline_stages

from app.bot.ui import send_screen

router = Router(name="deals")


class NewDealForm(StatesGroup):
    pipeline = State()
    client_id = State()
    title = State()
    amount = State()


class DealStageForm(StatesGroup):
    deal = State()
    stage = State()
    reason = State()


class DealDetailsForm(StatesGroup):
    deal = State()
    field = State()
    value = State()


class DealTaskForm(StatesGroup):
    title = State()
    due = State()


@router.message(F.text == "➕ Новая сделка")
async def add_deal_handler(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    if (message.text or "").strip() == "➕ Новая сделка":
        async with SessionFactory() as session:
            pipelines = await list_pipelines(session, message.from_user.id)
        if not pipelines:
            await send_screen(message, "Нет доступных воронок. Проверь права доступа.", reply_markup=deals_menu_keyboard())
            return
        await state.set_state(NewDealForm.pipeline)
        await send_screen(message, "Выбери воронку для новой сделки:", reply_markup=pipeline_select_keyboard([(item.id, item.name) for item in pipelines]))
        return
    raw = (message.text or "").partition(" ")[2]
    parts = [part.strip() for part in raw.split("|")]
    if len(parts) != 3 or not parts[0].isdigit() or not parts[2].isdigit():
        await send_screen(message, 
            "Укажи номер клиента, название сделки и сумму через |.\n"
            "Например: 1 | Поставка оборудования | 150000"
        )
        return
    client_id, title, amount = int(parts[0]), parts[1], int(parts[2])
    if not title or amount < 0 or amount > 2_000_000_000:
        await send_screen(message, "Проверь название и сумму сделки.")
        return
    try:
        async with SessionFactory() as session:
            deal = await create_deal(session, message.from_user.id, client_id, title, amount * 100)
    except (ValueError, PermissionError) as exc:
        await send_screen(message, str(exc))
        return
    await send_screen(message, f"💼 Сделка #{deal.id} создана: {deal.title} · {amount:,} ₽".replace(",", " "))


@router.message(NewDealForm.pipeline, F.text.startswith("🧭 "))
async def choose_pipeline_for_new_deal(message: Message, state: FSMContext) -> None:
    tail = (message.text or "").rsplit("#", 1)
    if len(tail) != 2 or not tail[1].isdigit() or message.from_user is None:
        await send_screen(message, "Выбери воронку из списка.")
        return
    pipeline_id = int(tail[1])
    async with SessionFactory() as session:
        pipelines = await list_pipelines(session, message.from_user.id)
    if pipeline_id not in {item.id for item in pipelines}:
        await state.clear()
        await send_screen(message, "Воронка не найдена в твоём рабочем пространстве.", reply_markup=deals_menu_keyboard())
        return
    async with SessionFactory() as session:
        clients = await list_clients(session, message.from_user.id, limit=100)
    if not clients:
        await state.clear()
        await send_screen(
            message,
            "Пока нет доступных клиентов. Сначала добавь клиента, затем вернись к созданию сделки.",
            reply_markup=clients_menu_keyboard(),
        )
        return
    await state.update_data(pipeline_id=pipeline_id)
    await state.set_state(NewDealForm.client_id)
    await send_screen(
        message,
        "Выбери клиента для новой сделки:",
        reply_markup=deal_client_select_keyboard([(item.id, item.name) for item in clients]),
    )


@router.message(NewDealForm.client_id, F.text.startswith("👤 "))
async def new_deal_client_handler(message: Message, state: FSMContext) -> None:
    import re
    match = re.search(r"#(\d+)$", message.text or "")
    if not match or message.from_user is None:
        await send_screen(message, "Выбери клиента из списка кнопками.")
        return
    client_id = int(match.group(1))
    async with SessionFactory() as session:
        clients = await list_clients(session, message.from_user.id, limit=100)
    selected = next((item for item in clients if item.id == client_id), None)
    if selected is None:
        await state.clear()
        await send_screen(message, "Клиент больше недоступен. Начни создание сделки заново.", reply_markup=deals_menu_keyboard())
        return
    await state.update_data(client_id=client_id, client_name=selected.name)
    await state.set_state(NewDealForm.title)
    await send_screen(message, f"Клиент: {selected.name}\nТеперь введи название сделки.")


@router.message(NewDealForm.client_id, F.text == "⬅️ К сделкам")
async def cancel_new_deal_client(message: Message, state: FSMContext) -> None:
    await state.clear()
    await send_screen(message, "💼 Сделки", reply_markup=deals_menu_keyboard())


@router.message(NewDealForm.title, F.text != "/cancel")
async def new_deal_title_handler(message: Message, state: FSMContext) -> None:
    title = (message.text or "").strip()
    if not 2 <= len(title) <= 200:
        await send_screen(message, "Название должно содержать от 2 до 200 символов.")
        return
    await state.update_data(title=title)
    await state.set_state(NewDealForm.amount)
    await send_screen(message, "Укажи сумму сделки в рублях целым числом.")


@router.message(NewDealForm.amount, F.text != "/cancel")
async def new_deal_amount_handler(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    raw = (message.text or "").strip().replace(" ", "")
    if not raw.isdigit() or int(raw) > 2_000_000_000:
        await send_screen(message, "Укажи сумму целым числом от 0 до 2 000 000 000 рублей.")
        return
    data = await state.get_data()
    try:
        async with SessionFactory() as session:
            deal = await create_deal(
                session, message.from_user.id, int(data["client_id"]),
                data["title"], int(raw) * 100, pipeline_id=int(data["pipeline_id"]),
            )
    except (ValueError, PermissionError) as exc:
        await state.clear()
        await send_screen(message, str(exc))
        return
    await state.clear()
    await send_screen(message, f"✅ Сделка #{deal.id} создана: {deal.title} · {int(raw):,} ₽".replace(",", " "))




@router.message(F.text == "✏️ Данные сделки")
async def start_deal_details(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    async with SessionFactory() as session:
        deals = await list_deals(session, message.from_user.id)
    if not deals:
        await send_screen(message, "Сделок пока нет.", reply_markup=deals_menu_keyboard())
        return
    await state.set_state(DealDetailsForm.deal)
    await send_screen(
        message,
        "Выбери сделку, данные которой нужно заполнить:",
        reply_markup=deal_select_keyboard([(deal.id, deal.title) for deal in deals]),
    )


@router.message(DealDetailsForm.deal, F.text.startswith("💼 "))
async def choose_deal_for_details(message: Message, state: FSMContext) -> None:
    import re
    match = re.search(r"#(\d+)$", message.text or "")
    if not match or message.from_user is None:
        await send_screen(message, "Выбери сделку из списка.")
        return
    deal_id = int(match.group(1))
    async with SessionFactory() as session:
        deals = await list_deals(session, message.from_user.id)
    selected = next((item for item in deals if item.id == deal_id), None)
    if selected is None:
        await state.clear()
        await send_screen(message, "Сделка не найдена или нет доступа.", reply_markup=deals_menu_keyboard())
        return
    await state.update_data(details_deal_id=deal_id)
    await state.set_state(DealDetailsForm.field)
    await send_screen(
        message,
        f"Сделка: {selected.title}\nВыбери, какие данные заполнить. Они пригодятся для контроля этапов.",
        reply_markup=deal_details_fields_keyboard(),
    )


@router.message(DealDetailsForm.field, F.text.in_({
    "💰 Сумма сделки", "👤 Контактное лицо", "🧭 Следующий шаг", "📅 Дата предложения", "📞 Следующий контакт"
}))
async def choose_deal_detail_field(message: Message, state: FSMContext) -> None:
    prompts = {
        "💰 Сумма сделки": ("amount", "Укажи сумму в рублях целым числом, например 150000."),
        "👤 Контактное лицо": ("contact_person", "Введи имя контактного лица."),
        "🧭 Следующий шаг": ("next_step", "Напиши следующий шаг, например: «Позвонить и согласовать условия»."),
        "📅 Дата предложения": ("proposal_sent_at", "Укажи дату отправки предложения в формате ДД.ММ.ГГГГ, например 26.12.2026."),
        "📞 Следующий контакт": ("next_contact_at", "Укажи дату и время следующего контакта в формате ДД.ММ.ГГГГ ЧЧ:ММ. Можно убрать ранее назначенную дату кнопкой ниже."),
    }
    key, prompt = prompts[message.text]
    await state.update_data(details_field=key)
    await state.set_state(DealDetailsForm.value)
    await send_screen(
        message,
        prompt,
        reply_markup=deal_next_contact_keyboard() if key == "next_contact_at" else None,
    )


@router.message(DealDetailsForm.value, F.text != "⬅️ К сделкам")
async def save_deal_detail_field(message: Message, state: FSMContext) -> None:
    from datetime import datetime
    if message.from_user is None:
        return
    raw = (message.text or "").strip()
    data = await state.get_data()
    field = data.get("details_field")
    kwargs = {}
    if field == "amount":
        normalized = "".join(raw.split())
        if not normalized.isdigit() or int(normalized) > 2_000_000_000:
            await send_screen(message, "Укажи сумму целым числом от 0 до 2 000 000 000 рублей.")
            return
        kwargs["amount_minor"] = int(normalized) * 100
    elif field == "contact_person":
        if not 1 <= len(raw) <= 160:
            await send_screen(message, "Имя контактного лица должно содержать от 1 до 160 символов.")
            return
        kwargs["contact_person"] = raw
    elif field == "next_step":
        if not 1 <= len(raw) <= 1000:
            await send_screen(message, "Следующий шаг должен содержать от 1 до 1000 символов.")
            return
        kwargs["next_step"] = raw
    elif field == "next_contact_at":
        if raw == "🚫 Убрать дату":
            kwargs["clear_next_contact_at"] = True
        else:
            try:
                async with SessionFactory() as session:
                    context = await get_active_membership(session, message.from_user.id)
                if context is None:
                    raise ValueError("Рабочее пространство не найдено.")
                zone = ZoneInfo(context[0].timezone or "UTC")
                local_contact = datetime.strptime(raw, "%d.%m.%Y %H:%M").replace(tzinfo=zone)
                contact_at = local_contact.astimezone(timezone.utc)
                if contact_at <= datetime.now(timezone.utc):
                    await send_screen(
                        message,
                        "Дата следующего контакта должна быть в будущем. Укажи дату и время ещё раз.",
                        reply_markup=deal_next_contact_keyboard(),
                    )
                    return
                kwargs["next_contact_at"] = contact_at
            except (ValueError, ZoneInfoNotFoundError):
                await send_screen(
                    message,
                    "Не удалось распознать дату. Используй формат ДД.ММ.ГГГГ ЧЧ:ММ, например 28.12.2026 14:30.",
                    reply_markup=deal_next_contact_keyboard(),
                )
                return
    elif field == "proposal_sent_at":
        try:
            kwargs["proposal_sent_at"] = datetime.strptime(raw, "%d.%m.%Y").date()
        except ValueError:
            await send_screen(message, "Не удалось распознать дату. Используй формат ДД.ММ.ГГГГ, например 26.12.2026.")
            return
    else:
        await state.clear()
        await send_screen(message, "Не удалось определить поле. Начни изменение данных заново.", reply_markup=deals_menu_keyboard())
        return
    try:
        async with SessionFactory() as session:
            updated = await update_deal_details(
                session, message.from_user.id, int(data["details_deal_id"]), **kwargs
            )
    except (ValueError, PermissionError) as exc:
        await send_screen(message, str(exc), reply_markup=deal_details_fields_keyboard())
        await state.set_state(DealDetailsForm.field)
        return
    if updated is None:
        await state.clear()
        await send_screen(message, "Сделка не найдена или нет доступа.", reply_markup=deals_menu_keyboard())
        return
    await state.set_state(DealDetailsForm.field)
    await send_screen(
        message,
        "✅ Данные сделки обновлены. Можешь заполнить ещё одно поле или нажать «Готово».",
        reply_markup=deal_details_fields_keyboard(),
    )


@router.message(DealDetailsForm.field, F.text == "✅ Готово")
async def finish_deal_details(message: Message, state: FSMContext) -> None:
    await state.clear()
    await send_screen(message, "💼 Сделки", reply_markup=deals_menu_keyboard())


@router.message(DealDetailsForm.deal, F.text == "⬅️ К сделкам")
async def cancel_deal_details(message: Message, state: FSMContext) -> None:
    await state.clear()
    await send_screen(message, "💼 Сделки", reply_markup=deals_menu_keyboard())


@router.message(DealDetailsForm.field, F.text == "⬅️ К сделкам")
async def back_from_deal_detail_fields(message: Message, state: FSMContext) -> None:
    await state.clear()
    await send_screen(message, "💼 Сделки", reply_markup=deals_menu_keyboard())


@router.message(DealDetailsForm.value, F.text == "⬅️ К сделкам")
async def cancel_deal_detail_input(message: Message, state: FSMContext) -> None:
    await state.set_state(DealDetailsForm.field)
    await send_screen(
        message,
        "Изменение данных сделки отменено. Можешь выбрать другое поле или завершить.",
        reply_markup=deal_details_fields_keyboard(),
    )


@router.message(F.text == "📋 Список сделок")
async def deals_handler(message: Message) -> None:
    if message.from_user is None:
        return
    async with SessionFactory() as session:
        deals = await list_deals(session, message.from_user.id)
    if not deals:
        await send_screen(message, "Сделок пока нет. Нажми «Новая сделка», чтобы создать первую.", reply_markup=deals_menu_keyboard())
        return
    await send_screen(
        message,
        f"💼 Сделки · {len(deals)}\nВыбери сделку, чтобы открыть подробную карточку и быстрые действия.",
        reply_markup=deal_list_keyboard([(deal.id, deal.title) for deal in deals]),
    )


async def _send_deal_list(target: Message, telegram_id: int) -> None:
    async with SessionFactory() as session:
        deals = await list_deals(session, telegram_id)
    if not deals:
        await send_screen(target, "Сделок пока нет.", reply_markup=deals_menu_keyboard())
        return
    await send_screen(
        target,
        f"💼 Сделки · {len(deals)}\nВыбери сделку, чтобы открыть подробную карточку и быстрые действия.",
        reply_markup=deal_list_keyboard([(deal.id, deal.title) for deal in deals]),
    )


async def _send_deal_card(
    target: Message, telegram_id: int, deal_id: int, notice: str | None = None
) -> bool:
    async with SessionFactory() as session:
        deal = await get_deal(session, telegram_id, deal_id)
        if deal is None:
            return False
        pipelines = await list_pipelines(session, telegram_id)
        client = await get_client(session, telegram_id, deal.client_id)
        context = await get_active_membership(session, telegram_id)

    pipeline = next((item for item in pipelines if item.id == deal.pipeline_id), None)
    stage_label = deal.stage
    if pipeline:
        stage_label = next(
            (item["label"] for item in (pipeline.stages or []) if item["key"] == deal.stage),
            deal.stage,
        )
    lines = [
        f"💼 Сделка #{deal.id} · {deal.title}",
        "",
        f"💰 Сумма: {deal.amount_minor / 100:,.2f} {deal.currency}".replace(",", " "),
        f"📍 Этап: {stage_label}",
        f"🧭 Воронка: {pipeline.name if pipeline else 'Основная'}",
    ]
    if client:
        lines.append(f"👤 Клиент: {client.name}")
    if deal.contact_person:
        lines.append(f"Контактное лицо: {deal.contact_person}")
    if deal.next_step:
        lines.append(f"🧭 Следующий шаг: {deal.next_step}")
    if deal.next_contact_at:
        try:
            display_zone = ZoneInfo(context[0].timezone or "UTC") if context else ZoneInfo("UTC")
        except ZoneInfoNotFoundError:
            display_zone = ZoneInfo("UTC")
        local_contact = deal.next_contact_at
        if local_contact.tzinfo is None:
            local_contact = local_contact.replace(tzinfo=timezone.utc)
        lines.append(f"📞 Следующий контакт: {local_contact.astimezone(display_zone):%d.%m.%Y %H:%M}")
    if deal.proposal_sent_at:
        lines.append(f"📅 Предложение отправлено: {deal.proposal_sent_at:%d.%m.%Y}")
    if deal.lost_reason:
        lines.append(f"Причина отказа: {deal.lost_reason}")
    if deal.closed_at:
        lines.append(f"Закрыта: {deal.closed_at:%d.%m.%Y}")
    if notice:
        lines.extend(["", notice])

    membership = context[1] if context else None
    can_edit = bool(
        membership and (
            has_permission(membership, "deals.edit_all")
            or (
                deal.owner_user_id == context[0].id
                and has_permission(membership, "deals.edit_own")
            )
        )
    )
    can_create_task = bool(
        membership
        and client
        and has_permission(membership, "tasks.create")
        and (
            has_permission(membership, "clients.view_own")
            or has_permission(membership, "clients.view_all")
        )
        and (
            client.owner_user_id == context[0].id
            or has_permission(membership, "clients.view_all")
        )
    )
    await send_screen(
        target,
        "\n".join(lines),
        reply_markup=deal_card_keyboard(
            deal.id,
            can_edit=can_edit,
            can_change_stage=can_edit,
            client_id=deal.client_id if client else None,
            can_create_task=can_create_task,
            is_closed=deal.stage in {"won", "lost"},
        ),
    )
    return True


@router.callback_query(F.data.startswith("deal:"))
async def deal_card_actions(callback: CallbackQuery, state: FSMContext) -> None:
    if callback.from_user is None or callback.message is None or callback.data is None:
        await callback.answer()
        return
    parts = callback.data.split(":")
    if len(parts) < 2:
        await callback.answer("Некорректное действие.", show_alert=True)
        return
    action = parts[1]
    if action in {"history", "client"}:
        await state.clear()
    if action in {"list", "menu"}:
        await state.clear()
        if action == "list":
            await _send_deal_list(callback.message, callback.from_user.id)
        else:
            await send_screen(callback.message, "💼 Сделки", reply_markup=deals_menu_keyboard())
        await callback.answer()
        return
    if len(parts) != 3 or not parts[2].isdigit():
        await callback.answer("Некорректный номер сделки.", show_alert=True)
        return
    deal_id = int(parts[2])
    if action == "open":
        await state.clear()
        if not await _send_deal_card(callback.message, callback.from_user.id, deal_id):
            await callback.answer("Сделка не найдена или нет доступа.", show_alert=True)
            return
        await callback.answer()
        return
    if action == "history":
        async with SessionFactory() as session:
            deal = await get_deal(session, callback.from_user.id, deal_id)
            events = await list_deal_history(session, callback.from_user.id, deal_id) if deal else []
        if deal is None:
            await callback.answer("Сделка не найдена или нет доступа.", show_alert=True)
            return
        lines = [f"🕘 История сделки #{deal.id} · {deal.title}", ""]
        if not events:
            lines.append("История пока пуста.")
        else:
            for event in events:
                stamp = event.created_at.strftime("%d.%m.%Y %H:%M") if event.created_at else "дата неизвестна"
                action_labels = {
                    "deal.created": "Сделка создана",
                    "deal.stage_changed": "Изменён этап сделки",
                    "deal.details_updated": "Обновлены данные сделки",
                    "deal.followup_scheduled": "Назначен следующий контакт",
                    "deal.followup_cleared": "Удалена дата следующего контакта",
                }
                label = action_labels.get(event.action, event.action.replace(".", " "))
                lines.append(f"• {stamp} · {label}")
                if event.details:
                    lines.append(f"  {event.details[:500]}")
                lines.append(f"  Сотрудник ID: {event.actor_user_id}")
        from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
        keyboard = InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="⬅️ К карточке сделки", callback_data=f"deal:open:{deal_id}")
        ]])
        await send_screen(callback.message, "\n".join(lines), reply_markup=keyboard)
        await callback.answer()
        return
    if action == "task":
        async with SessionFactory() as session:
            deal = await get_deal(session, callback.from_user.id, deal_id)
            client = await get_client(session, callback.from_user.id, deal.client_id) if deal else None
            context = await get_active_membership(session, callback.from_user.id)
        if deal is None or client is None or context is None:
            await callback.answer("Сделка или клиент не найдены либо нет доступа.", show_alert=True)
            return
        membership = context[1]
        can_create_task = (
            has_permission(membership, "tasks.create")
            and (
                has_permission(membership, "clients.view_own")
                or has_permission(membership, "clients.view_all")
            )
            and (
                client.owner_user_id == context[0].id
                or has_permission(membership, "clients.view_all")
            )
        )
        if not can_create_task:
            await callback.answer("Нет права создавать задачу по этому клиенту.", show_alert=True)
            return
        await state.clear()
        await state.update_data(client_id=client.id, deal_id=deal.id)
        await state.set_state(DealTaskForm.title)
        await send_screen(
            callback.message,
            f"Создать задачу для клиента «{client.name}» из сделки «{deal.title}». Напиши, что нужно сделать.",
            reply_markup=deal_task_input_keyboard(),
        )
        await callback.answer()
        return
    if action == "client":
        async with SessionFactory() as session:
            deal = await get_deal(session, callback.from_user.id, deal_id)
            client = await get_client(session, callback.from_user.id, deal.client_id) if deal else None
        if client is None:
            await callback.answer("Клиент не найден или нет доступа.", show_alert=True)
            return
        from app.bot.handlers.crm import _client_card_keyboard_for_user, _client_card_text_for_user

        await send_screen(
            callback.message,
            await _client_card_text_for_user(callback.from_user.id, client),
            reply_markup=await _client_card_keyboard_for_user(callback.from_user.id, client, client.is_archived),
        )
        await callback.answer()
        return
    if action in {"stage", "edit", "won", "lost"}:
        async with SessionFactory() as session:
            deal = await get_deal(session, callback.from_user.id, deal_id)
            context = await get_active_membership(session, callback.from_user.id)
        if deal is None or context is None:
            await callback.answer("Сделка не найдена или нет доступа.", show_alert=True)
            return
        membership = context[1]
        can_edit = (
            has_permission(membership, "deals.edit_all")
            or (
                deal.owner_user_id == context[0].id
                and has_permission(membership, "deals.edit_own")
            )
        )
        if not can_edit:
            await callback.answer("Нет права изменять эту сделку.", show_alert=True)
            return
        await state.clear()
        if action == "won":
            try:
                async with SessionFactory() as session:
                    changed = await update_deal_stage(session, callback.from_user.id, deal.id, "won")
            except (ValueError, PermissionError) as exc:
                await callback.answer(str(exc), show_alert=True)
                return
            if not changed:
                await callback.answer("Сделка не найдена или нет доступа.", show_alert=True)
                return
            await _send_deal_card(callback.message, callback.from_user.id, deal.id, "🏆 Сделка успешно закрыта.")
            await callback.answer("Сделка закрыта успешно.")
            return
        if action == "lost":
            await state.update_data(deal_id=deal.id, stage_key="lost")
            await state.set_state(DealStageForm.reason)
            await send_screen(
                callback.message,
                f"Закрываем сделку «{deal.title}» как отказ. Укажи причину — это поможет понять, почему теряются продажи.",
                reply_markup=deal_lost_reason_keyboard(),
            )
            await callback.answer()
            return
        if action == "stage":
            async with SessionFactory() as session:
                stages = await list_pipeline_stages(session, callback.from_user.id, deal.pipeline_id)
            await state.update_data(deal_id=deal.id)
            await state.set_state(DealStageForm.stage)
            await send_screen(
                callback.message,
                f"Сделка: {deal.title}\nВыбери новый этап:",
                reply_markup=deal_stage_keyboard([(item["key"], item["label"]) for item in stages]),
            )
        else:
            await state.update_data(details_deal_id=deal.id)
            await state.set_state(DealDetailsForm.field)
            await send_screen(
                callback.message,
                f"Сделка: {deal.title}\nВыбери поле для изменения:",
                reply_markup=deal_details_fields_keyboard(),
            )
        await callback.answer()
        return
    await callback.answer("Неизвестное действие.", show_alert=True)


async def update_stage_handler(message: Message) -> None:
    if message.from_user is None:
        return
    parts = [part.strip() for part in (message.text or "").partition(" ")[2].split("|")]
    if len(parts) < 2 or not parts[0].isdigit():
        await send_screen(message, "Укажи номер сделки, этап и причину отказа, если сделка проиграна.")
        return
    reason = parts[2] if len(parts) > 2 else None
    try:
        async with SessionFactory() as session:
            changed = await update_deal_stage(
                session, message.from_user.id, int(parts[0]), parts[1], reason
            )
    except (ValueError, PermissionError) as exc:
        await send_screen(message, str(exc))
        return
    await send_screen(message, "Этап сделки обновлён." if changed else "Сделка не найдена или нет доступа.")


@router.message(F.text == "🔄 Изменить этап сделки")
async def start_stage_change(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    async with SessionFactory() as session:
        deals = await list_deals(session, message.from_user.id)
    if not deals:
        await send_screen(message, "Нет сделок для изменения.", reply_markup=deals_menu_keyboard())
        return
    await state.set_state(DealStageForm.deal)
    await send_screen(
        message,
        "Выбери сделку, для которой нужно изменить этап:",
        reply_markup=deal_select_keyboard([(deal.id, deal.title) for deal in deals]),
    )


@router.message(DealStageForm.deal, F.text.startswith("💼 "))
async def choose_deal_for_stage(message: Message, state: FSMContext) -> None:
    import re
    match = re.search(r"#(\d+)$", message.text or "")
    if not match or message.from_user is None:
        await send_screen(message, "Не удалось определить сделку. Выбери её из списка.")
        return
    deal_id = int(match.group(1))
    async with SessionFactory() as session:
        deals = await list_deals(session, message.from_user.id)
        selected_deal = next((item for item in deals if item.id == deal_id), None)
        stages = await list_pipeline_stages(session, message.from_user.id, selected_deal.pipeline_id if selected_deal else None)
    if selected_deal is None:
        await state.clear()
        await send_screen(message, "Сделка не найдена или нет доступа.", reply_markup=deals_menu_keyboard())
        return
    await state.update_data(deal_id=deal_id)
    await state.set_state(DealStageForm.stage)
    await send_screen(
        message,
        "Выбери новый этап сделки:",
        reply_markup=deal_stage_keyboard([(item["key"], item["label"]) for item in stages]),
    )


@router.message(DealStageForm.stage, F.text.startswith("➡️ "))
async def choose_stage_for_deal(message: Message, state: FSMContext) -> None:
    raw = (message.text or "").rsplit(" · ", 1)
    if len(raw) != 2:
        await send_screen(message, "Не удалось определить этап. Выбери его из списка.")
        return
    stage_key = raw[1].strip()
    await state.update_data(stage_key=stage_key)
    if stage_key == "lost":
        await state.set_state(DealStageForm.reason)
        await send_screen(message, "Укажи причину отказа. Это поможет анализировать потери.")
        return
    await _save_deal_stage(message, state, None)


async def _save_deal_stage(
    message: Message, state: FSMContext, reason: str | None, return_to_card: bool = False
) -> None:
    if message.from_user is None:
        return
    data = await state.get_data()
    try:
        async with SessionFactory() as session:
            changed = await update_deal_stage(
                session,
                message.from_user.id,
                int(data["deal_id"]),
                str(data["stage_key"]),
                reason,
            )
    except (ValueError, PermissionError) as exc:
        await state.clear()
        await send_screen(message, str(exc), reply_markup=deals_menu_keyboard())
        return
    await state.clear()
    if changed and return_to_card and await _send_deal_card(
        message, message.from_user.id, int(data["deal_id"]), "❌ Сделка закрыта как отказ."
    ):
        return
    await send_screen(
        message,
        "Этап сделки обновлён." if changed else "Сделка не найдена или нет доступа.",
        reply_markup=deals_menu_keyboard(),
    )


@router.message(DealStageForm.reason, F.text == "⬅️ К карточке сделки")
async def cancel_quick_lost_reason(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        await state.clear()
        return
    data = await state.get_data()
    deal_id = data.get("deal_id")
    await state.clear()
    if not isinstance(deal_id, int) or not await _send_deal_card(
        message, message.from_user.id, deal_id
    ):
        await send_screen(message, "Сделка не найдена или нет доступа.", reply_markup=deals_menu_keyboard())


@router.message(DealStageForm.reason, F.text != "⬅️ К выбору сделки")
async def deal_lost_reason_input(message: Message, state: FSMContext) -> None:
    reason = (message.text or "").strip()
    if not reason:
        await send_screen(message, "Напиши короткую причину отказа.")
        return
    await _save_deal_stage(message, state, reason, return_to_card=True)


@router.message(DealStageForm.deal, F.text == "⬅️ К сделкам")
async def cancel_stage_change(message: Message, state: FSMContext) -> None:
    await state.clear()
    await send_screen(message, "💼 Сделки", reply_markup=deals_menu_keyboard())


@router.message(DealStageForm.stage, F.text == "⬅️ К выбору сделки")
@router.message(DealStageForm.reason, F.text == "⬅️ К выбору сделки")
async def back_to_deal_selection(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        await state.clear()
        return
    async with SessionFactory() as session:
        deals = await list_deals(session, message.from_user.id)
    if not deals:
        await state.clear()
        await send_screen(message, "Сделок больше нет.", reply_markup=deals_menu_keyboard())
        return
    await state.update_data(stage_key=None)
    await state.set_state(DealStageForm.deal)
    await send_screen(
        message,
        "Выбери сделку:",
        reply_markup=deal_select_keyboard([(deal.id, deal.title) for deal in deals]),
    )



@router.message(NewDealForm.pipeline, F.text == "⬅️ К сделкам")
async def cancel_new_deal_pipeline(message: Message, state: FSMContext) -> None:
    await state.clear()
    await send_screen(message, "💼 Сделки", reply_markup=deals_menu_keyboard())


@router.message(DealTaskForm.title, F.text == "⬅️ К карточке сделки")
async def back_from_deal_task_form(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        await state.clear()
        return
    data = await state.get_data()
    deal_id = data.get("deal_id")
    await state.clear()
    if not isinstance(deal_id, int) or not await _send_deal_card(
        message, message.from_user.id, deal_id
    ):
        await send_screen(message, "Сделка не найдена или нет доступа.", reply_markup=deals_menu_keyboard())


@router.message(DealTaskForm.title, F.text != "/cancel", F.text != "⬅️ К карточке сделки")
async def deal_task_title_handler(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    title = (message.text or "").strip()
    if not 2 <= len(title) <= 200:
        await send_screen(message, "Название задачи должно содержать от 2 до 200 символов. Попробуй ещё раз.")
        return
    data = await state.get_data()
    client_id = data.get("client_id")
    deal_id = data.get("deal_id")
    if not isinstance(client_id, int) or not isinstance(deal_id, int):
        await state.clear()
        await send_screen(message, "Не удалось определить сделку или клиента. Открой карточку сделки и попробуй снова.")
        return
    await state.update_data(task_title=title)
    await state.set_state(DealTaskForm.due)
    await send_screen(
        message,
        "Когда нужно выполнить задачу? Укажи дату и время в формате ДД.ММ.ГГГГ ЧЧ:ММ или выбери «Без срока».",
        reply_markup=deal_task_due_keyboard(),
    )


@router.message(DealTaskForm.due, F.text == "⬅️ К карточке сделки")
async def back_from_deal_task_due(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        await state.clear()
        return
    data = await state.get_data()
    deal_id = data.get("deal_id")
    await state.clear()
    if not isinstance(deal_id, int) or not await _send_deal_card(message, message.from_user.id, deal_id):
        await send_screen(message, "Сделка не найдена или нет доступа.", reply_markup=deals_menu_keyboard())


@router.message(DealTaskForm.due)
async def deal_task_due_handler(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    data = await state.get_data()
    client_id, deal_id = data.get("client_id"), data.get("deal_id")
    title = data.get("task_title")
    if not all(isinstance(value, int) for value in (client_id, deal_id)) or not isinstance(title, str):
        await state.clear()
        await send_screen(message, "Не удалось определить сделку или клиента. Открой карточку сделки и попробуй снова.")
        return
    raw = (message.text or "").strip()
    due_at = None
    if raw != "🚫 Без срока":
        try:
            async with SessionFactory() as session:
                context = await get_active_membership(session, message.from_user.id)
            if context is None:
                raise ValueError("Рабочее пространство не найдено.")
            zone = ZoneInfo(context[0].timezone or "UTC")
            local_due = datetime.strptime(raw, "%d.%m.%Y %H:%M").replace(tzinfo=zone)
            due_at = local_due.astimezone(timezone.utc)
            if due_at <= datetime.now(timezone.utc):
                await send_screen(message, "Срок должен быть в будущем. Укажи дату и время ещё раз или выбери «Без срока».", reply_markup=deal_task_due_keyboard())
                return
        except (ValueError, ZoneInfoNotFoundError):
            await send_screen(message, "Не удалось распознать дату. Используй формат ДД.ММ.ГГГГ ЧЧ:ММ, например 28.12.2026 14:30.", reply_markup=deal_task_due_keyboard())
            return
    try:
        async with SessionFactory() as session:
            task = await create_task(session, message.from_user.id, title, due_at=due_at, client_id=client_id)
    except (ValueError, PermissionError) as exc:
        await state.clear()
        await send_screen(message, str(exc), reply_markup=deals_menu_keyboard())
        return
    await state.clear()
    due_label = ""
    if due_at and context:
        local_due_label = due_at.astimezone(ZoneInfo(context[0].timezone or "UTC"))
        due_label = f" · срок {local_due_label:%d.%m.%Y %H:%M}"
    await _send_deal_card(message, message.from_user.id, deal_id, notice=f"✅ Задача #{task.id} создана и привязана к клиенту: {task.title}{due_label}")
