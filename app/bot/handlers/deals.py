from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

from aiogram.types import Message
from app.bot.keyboards.main import (
    deal_select_keyboard, deal_stage_keyboard, pipeline_select_keyboard,
    deal_client_select_keyboard, deal_details_fields_keyboard,
    deals_menu_keyboard, clients_menu_keyboard,
)
from app.database.session import SessionFactory
from app.services.deals import create_deal, list_deals, update_deal_details, update_deal_stage
from app.services.clients import list_clients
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
    "💰 Сумма сделки", "👤 Контактное лицо", "🧭 Следующий шаг", "📅 Дата предложения"
}))
async def choose_deal_detail_field(message: Message, state: FSMContext) -> None:
    prompts = {
        "💰 Сумма сделки": ("amount", "Укажи сумму в рублях целым числом, например 150000."),
        "👤 Контактное лицо": ("contact_person", "Введи имя контактного лица."),
        "🧭 Следующий шаг": ("next_step", "Напиши следующий шаг, например: «Позвонить и согласовать условия»."),
        "📅 Дата предложения": ("proposal_sent_at", "Укажи дату отправки предложения в формате ДД.ММ.ГГГГ, например 26.12.2026."),
    }
    key, prompt = prompts[message.text]
    await state.update_data(details_field=key)
    await state.set_state(DealDetailsForm.value)
    await send_screen(message, prompt)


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
        pipelines = await list_pipelines(session, message.from_user.id)
    if not deals:
        await send_screen(message, "Сделок пока нет. Нажми «Новая сделка», чтобы создать первую.", reply_markup=deals_menu_keyboard())
        return
    pipeline_map = {item.id: item for item in pipelines}
    lines = ["💼 Последние сделки:"]
    for deal in deals:
        pipeline = pipeline_map.get(deal.pipeline_id)
        stage_labels = {item["key"]: item["label"] for item in (pipeline.stages or [])} if pipeline else {}
        pipeline_name = pipeline.name if pipeline else "Основная"
        lines.append(f"#{deal.id} · {deal.title} · {deal.amount_minor / 100:,.2f} {deal.currency} · {stage_labels.get(deal.stage, deal.stage)} · {pipeline_name}")
    lines.append("")
    await send_screen(message, "\n".join(lines), reply_markup=deals_menu_keyboard())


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


async def _save_deal_stage(message: Message, state: FSMContext, reason: str | None) -> None:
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
    await send_screen(
        message,
        "Этап сделки обновлён." if changed else "Сделка не найдена или нет доступа.",
        reply_markup=deals_menu_keyboard(),
    )


@router.message(DealStageForm.reason, F.text != "⬅️ К выбору сделки")
async def deal_lost_reason_input(message: Message, state: FSMContext) -> None:
    reason = (message.text or "").strip()
    if not reason:
        await send_screen(message, "Напиши короткую причину отказа.")
        return
    await _save_deal_stage(message, state, reason)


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
