from aiogram import F, Router

from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from app.bot.keyboards.main import analytics_menu_keyboard, analytics_pipeline_keyboard, main_menu_keyboard
from app.database.session import SessionFactory
from app.services.analytics import get_dashboard_stats, get_conversion_trend, get_team_sales_report
from app.services.accounts import get_active_membership
from app.services.permissions import has_permission
from app.services.pipelines import list_pipelines
from app.services.productivity import get_my_day_items
from app.services.tasks import complete_task
from app.services.clients import get_client

from app.bot.ui import send_screen

router = Router(name="dashboard")


@router.message(F.text.in_({"📊 Аналитика", "📊 Общая аналитика"}))
async def stats_handler(message: Message) -> None:
    if message.from_user is None:
        return
    async with SessionFactory() as session:
        stats = await get_dashboard_stats(session, message.from_user.id)
    if stats is None:
        await send_screen(message, "Сначала открой главное меню.")
        return
    funnel_lines = ["", "🧭 Воронка продаж:"]
    funnel_lines.extend(
        f"• {item['label']}: {item['count']} · {item['amount']:,.2f} ₽"
        for item in stats.get("funnel", [])
    )
    await send_screen(message, 
        f"📊 Статистика · {stats['organization']}\n\n"
        f"👥 Клиенты: {stats['clients']}\n"
        f"💼 Сделки: {stats['deals']}\n"
        f"🏆 Успешные: {stats['won']}\n"
        f"💰 Продажи: {stats['won_amount']:,.2f} ₽\n"
        f"📈 Конверсия: {stats['conversion']}%\n\n"
        f"✅ Открытые задачи: {stats['open_tasks']}\n"
        f"📅 На сегодня: {stats['due_today']}\n"
        f"⚠️ Просроченные: {stats['overdue']}\n"
        f"Часовой пояс: {stats['timezone']}".replace(",", " ") + "\n" + "\n".join(funnel_lines),
        reply_markup=analytics_menu_keyboard(),
    )



@router.message(F.text == "📊 По воронкам")
async def pipeline_analytics_list(message: Message) -> None:
    if message.from_user is None:
        return
    async with SessionFactory() as session:
        pipelines = await list_pipelines(session, message.from_user.id)
    if not pipelines:
        await send_screen(message, "Нет доступных воронок.", reply_markup=analytics_menu_keyboard())
        return
    await send_screen(
        message, "Выбери воронку для отдельной аналитики:",
        reply_markup=analytics_pipeline_keyboard([(item.id, item.name) for item in pipelines]),
    )


@router.message(F.text.startswith("📊 Воронка · #"))
async def pipeline_analytics_handler(message: Message) -> None:
    if message.from_user is None:
        return
    tail = (message.text or "").partition("#")[2].split(" · ", 1)[0].strip()
    if not tail.isdigit():
        await send_screen(message, "Не удалось определить воронку.", reply_markup=analytics_menu_keyboard())
        return
    async with SessionFactory() as session:
        stats = await get_dashboard_stats(session, message.from_user.id, pipeline_id=int(tail))
    if stats is None:
        await send_screen(message, "Воронка не найдена или нет доступа.", reply_markup=analytics_menu_keyboard())
        return
    funnel_lines = ["", "🧭 Этапы:"]
    funnel_lines.extend(
        f"• {item['label']}: {item['count']} · {item['amount']:,.2f} ₽"
        for item in stats.get("funnel", [])
    )
    await send_screen(
        message,
        f"📊 {stats['pipeline']} · {stats['organization']}\n\n"
        f"💼 Сделки: {stats['deals']}\n"
        f"🏆 Успешные: {stats['won']}\n"
        f"💰 Продажи: {stats['won_amount']:,.2f} ₽\n"
        f"📈 Конверсия: {stats['conversion']}%\n" + "\n".join(funnel_lines),
        reply_markup=analytics_menu_keyboard(),
    )



@router.message(F.text == "⬅️ К аналитике")
async def back_to_analytics(message: Message) -> None:
    await send_screen(message, "📊 Аналитика", reply_markup=analytics_menu_keyboard())


@router.message(F.text == "📈 Конверсия по месяцам")
async def conversion_trend_handler(message: Message) -> None:
    if message.from_user is None:
        return
    async with SessionFactory() as session:
        trend = await get_conversion_trend(session, message.from_user.id, months=6)
    if trend is None:
        await send_screen(message, "У твоей роли нет доступа к аналитике.", reply_markup=analytics_menu_keyboard())
        return
    lines = ["📈 Конверсия по закрытым сделкам · последние 6 месяцев", ""]
    for item in trend:
        if item["closed"]:
            lines.append(
                f"• {item['month']}: {item['won']} выиграно / {item['lost']} проиграно · "
                f"{item['conversion']}% · {item['won_amount']:,.0f} ₽".replace(",", " ")
            )
        else:
            lines.append(f"• {item['month']}: закрытых сделок нет")
    lines.extend(["", "Конверсия = выигранные сделки ÷ все закрытые сделки за месяц."])
    await send_screen(message, "\n".join(lines), reply_markup=analytics_menu_keyboard())


@router.message(F.text == "👥 Отчёт по команде")
async def team_sales_report_handler(message: Message) -> None:
    if message.from_user is None:
        return
    async with SessionFactory() as session:
        report = await get_team_sales_report(session, message.from_user.id, months=6)
        context = await get_active_membership(session, message.from_user.id)
    if report is None:
        await send_screen(message, "У твоей роли нет доступа к аналитике.", reply_markup=analytics_menu_keyboard())
        return
    can_view_team = bool(context and has_permission(context[1], "deals.view_all"))
    title = "👥 Результаты команды" if can_view_team else "📊 Мои результаты"
    lines = [f"{title} · последние 6 месяцев", ""]
    if not report:
        lines.append("За этот период закрытых сделок пока нет.")
    else:
        for item in report:
            lines.append(
                f"• {item['name']}: {item['won']} выиграно / {item['lost']} проиграно · "
                f"{item['conversion']}% · {item['won_amount']:,.0f} ₽".replace(",", " ")
            )
    lines.extend(["", "Учитываются закрытые сделки: успешные и проигранные."])
    await send_screen(message, "\n".join(lines), reply_markup=analytics_menu_keyboard())


def _local_datetime(value: datetime, zone: ZoneInfo) -> datetime:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(zone)


async def _render_my_day(message: Message, telegram_id: int) -> None:
    async with SessionFactory() as session:
        data = await get_my_day_items(session, telegram_id)
    if data is None:
        await send_screen(message, "Сначала открой главное меню.", reply_markup=main_menu_keyboard())
        return

    try:
        zone = ZoneInfo(data["timezone"])
    except ZoneInfoNotFoundError:
        zone = ZoneInfo("UTC")

    tasks = data["tasks"]
    followups = data["followups"]
    deals_without_next_step = data.get("deals_without_next_step", [])
    deals_due_followup = data.get("deals_due_followup", [])
    lines = [
        f"☀️ Мой день · {data['local_date'].strftime('%d.%m.%Y')}",
        f"Часовой пояс: {data['timezone']}",
        "",
    ]

    local_date = data["local_date"]
    overdue_tasks = [item for item in tasks if item.due_at and _local_datetime(item.due_at, zone).date() < local_date]
    today_tasks = [item for item in tasks if item.due_at and _local_datetime(item.due_at, zone).date() == local_date]
    overdue_followups = [item for item in followups if item.next_contact_at and _local_datetime(item.next_contact_at, zone).date() < local_date]
    today_followups = [item for item in followups if item.next_contact_at and _local_datetime(item.next_contact_at, zone).date() == local_date]

    def add_task_section(title: str, items: list) -> None:
        lines.extend([title])
        if not items:
            lines.append("— нет")
            return
        for item in items[:8]:
            due = _local_datetime(item.due_at, zone).strftime("%H:%M %d.%m")
            linked_client = ""
            if item.client_id is not None:
                linked_client = (
                    f" · клиент #{item.client_id}"
                    if data["can_view_clients"] else " · есть связанный клиент"
                )
            lines.append(f"• #{item.id} · {item.title} · {due}{linked_client}")
        if len(items) > 8:
            lines.append(f"Ещё {len(items) - 8} задач — смотри в разделе «Задачи».")

    def add_followup_section(title: str, items: list) -> None:
        lines.extend([title])
        if not items:
            lines.append("— нет")
            return
        for item in items[:8]:
            due = _local_datetime(item.next_contact_at, zone).strftime("%H:%M %d.%m")
            lines.append(f"• #{item.id} · {item.name} · {due}")
        if len(items) > 8:
            lines.append(f"Ещё {len(items) - 8} контактов — смотри в разделе «Клиенты».")

    add_task_section(f"⚠️ Просроченные задачи · {len(overdue_tasks)}", overdue_tasks)
    lines.append("")
    add_task_section(f"📅 Задачи на сегодня · {len(today_tasks)}", today_tasks)
    lines.append("")
    overdue_deal_followups = [
        item for item in deals_due_followup
        if _local_datetime(item.next_contact_at, zone).date() < local_date
    ]
    today_deal_followups = [
        item for item in deals_due_followup
        if _local_datetime(item.next_contact_at, zone).date() == local_date
    ]
    lines.append(f"⚠️ Просроченные контакты по сделкам · {len(overdue_deal_followups)}")
    if not overdue_deal_followups:
        lines.append("— нет")
    else:
        for item in overdue_deal_followups[:8]:
            due = _local_datetime(item.next_contact_at, zone).strftime("%H:%M %d.%m")
            lines.append(f"• #{item.id} · {item.title} · {due}")
    lines.append("")
    lines.append(f"📞 Контакты по сделкам на сегодня · {len(today_deal_followups)}")
    if not today_deal_followups:
        lines.append("— нет")
    else:
        for item in today_deal_followups[:8]:
            due = _local_datetime(item.next_contact_at, zone).strftime("%H:%M %d.%m")
            lines.append(f"• #{item.id} · {item.title} · {due}")
    lines.append("")
    add_followup_section(f"☎️ Просроченные контакты · {len(overdue_followups)}", overdue_followups)
    lines.append("")
    add_followup_section(f"🤝 Контакты на сегодня · {len(today_followups)}", today_followups)
    lines.append("")
    lines.append(f"🧭 Сделки без следующего шага · {len(deals_without_next_step)}")
    if not deals_without_next_step:
        lines.append("— нет")
    else:
        for item in deals_without_next_step[:8]:
            lines.append(f"• #{item.id} · {item.title}")
        if len(deals_without_next_step) > 8:
            lines.append(f"Ещё {len(deals_without_next_step) - 8} сделок — смотри в разделе «Сделки».")

    buttons = []
    if data["can_complete_tasks"]:
        for item in (overdue_tasks + today_tasks)[:8]:
            buttons.append([InlineKeyboardButton(
                text=f"✅ Выполнить · {item.title[:24]}",
                callback_data=f"myday:task_done:{item.id}",
            )])
    if data.get("can_view_deals", False):
        for item in (overdue_deal_followups + today_deal_followups)[:8]:
            buttons.append([InlineKeyboardButton(
                text=f"📞 Сделка · #{item.id}",
                callback_data=f"deal:open:{item.id}",
            )])
        for item in deals_without_next_step[:8]:
            buttons.append([InlineKeyboardButton(
                text=f"💼 Открыть сделку · #{item.id}",
                callback_data=f"deal:open:{item.id}",
            )])
    for item in (overdue_followups + today_followups)[:8]:
        buttons.append([InlineKeyboardButton(
            text=f"👤 Открыть · {item.name[:24]}",
            callback_data=f"myday:client:{item.id}",
        )])
    buttons.extend([
        [InlineKeyboardButton(text="🔄 Обновить", callback_data="myday:refresh")],
        [InlineKeyboardButton(text="🏠 Главное меню", callback_data="myday:home")],
    ])
    await send_screen(
        message,
        "\n".join(lines),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
    )


@router.message(F.text == "☀️ Мой день")
async def my_day_handler(message: Message) -> None:
    if message.from_user is None:
        return
    await _render_my_day(message, message.from_user.id)


@router.callback_query(F.data == "myday:refresh")
async def my_day_refresh(callback: CallbackQuery) -> None:
    if callback.message is not None and callback.from_user is not None:
        await _render_my_day(callback.message, callback.from_user.id)
    await callback.answer("Обновлено")


@router.callback_query(F.data.startswith("myday:task_done:"))
async def my_day_complete_task(callback: CallbackQuery) -> None:
    if callback.from_user is None or callback.message is None:
        await callback.answer()
        return
    raw_id = callback.data.rsplit(":", 1)[-1]
    if not raw_id.isdigit():
        await callback.answer("Задача не распознана.", show_alert=True)
        return
    async with SessionFactory() as session:
        completed = await complete_task(session, callback.from_user.id, int(raw_id))
    if not completed:
        await callback.answer("Задача уже выполнена или нет доступа.", show_alert=True)
        return
    await callback.answer("Задача выполнена")
    await _render_my_day(callback.message, callback.from_user.id)


@router.callback_query(F.data.startswith("myday:client:"))
async def my_day_open_client(callback: CallbackQuery) -> None:
    if callback.from_user is None or callback.message is None:
        await callback.answer()
        return
    raw_id = callback.data.rsplit(":", 1)[-1]
    if not raw_id.isdigit():
        await callback.answer("Клиент не распознан.", show_alert=True)
        return
    async with SessionFactory() as session:
        client = await get_client(session, callback.from_user.id, int(raw_id))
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


@router.callback_query(F.data == "myday:home")
async def my_day_home(callback: CallbackQuery) -> None:
    if callback.message is not None:
        await send_screen(
            callback.message,
            "Главное меню SalesPilot",
            reply_markup=main_menu_keyboard(),
        )
    await callback.answer()
