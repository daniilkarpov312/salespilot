from aiogram import F, Router

from aiogram.types import Message

from app.bot.keyboards.main import analytics_menu_keyboard, analytics_pipeline_keyboard
from app.database.session import SessionFactory
from app.services.analytics import get_dashboard_stats
from app.services.pipelines import list_pipelines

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
