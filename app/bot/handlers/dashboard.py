from aiogram import F, Router

from aiogram.types import Message

from app.bot.keyboards.main import analytics_menu_keyboard
from app.database.session import SessionFactory
from app.services.analytics import get_dashboard_stats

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
