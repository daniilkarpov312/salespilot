import logging
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from aiogram import Bot
from aiogram.exceptions import TelegramForbiddenError
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy import func, select

from app.database.models import Client, Deal, Membership, Task, User
from app.database.session import SessionFactory
from app.services.accounts import get_active_membership

logger = logging.getLogger(__name__)


async def send_due_task_reminders(bot: Bot) -> None:
    async with SessionFactory() as session:
        result = await session.execute(
            select(Task, User)
            .join(User, User.id == Task.owner_user_id)
            .join(
                Membership,
                (Membership.user_id == User.id)
                & (Membership.organization_id == Task.organization_id)
                & Membership.is_active.is_(True),
            )
            .where(
                Task.status == "open",
                Task.due_at.is_not(None),
                Task.due_at <= datetime.now(timezone.utc),
                Task.reminded_at.is_(None),
            )
            .order_by(Task.due_at)
            .limit(100)
        )
        due_items = result.all()
        for task, user in due_items:
            try:
                await bot.send_message(
                    user.telegram_id,
                    f"⏰ Напоминание о задаче #{task.id}\n{task.title}",
                )
            except TelegramForbiddenError:
                task.reminded_at = datetime.now(timezone.utc)
                logger.info("User %s has blocked the bot; reminder skipped", user.telegram_id)
            except Exception:
                logger.exception("Could not send reminder for task %s", task.id)
                continue
            task.reminded_at = datetime.now(timezone.utc)
        await session.commit()


async def send_daily_digests(bot: Bot) -> None:
    async with SessionFactory() as session:
        users = (await session.execute(
            select(User).where(User.daily_digest_enabled.is_(True))
        )).scalars().all()
        for user in users:
            try:
                zone = ZoneInfo(user.timezone or "UTC")
            except Exception:
                logger.exception("Invalid timezone for user %s", user.telegram_id)
                continue
            local_now = datetime.now(zone)
            if local_now.strftime("%H:%M") < user.daily_digest_time:
                continue
            if user.last_digest_date == local_now.date():
                continue
            context = await get_active_membership(session, user.telegram_id)
            if context is None:
                continue
            active_user, _, organization = context
            day_start = datetime.combine(local_now.date(), time.min, tzinfo=zone).astimezone(timezone.utc)
            next_day = datetime.combine(local_now.date() + timedelta(days=1), time.min, tzinfo=zone).astimezone(timezone.utc)
            tasks_due = await session.scalar(
                select(func.count()).select_from(Task).where(
                    Task.organization_id == organization.id,
                    Task.owner_user_id == active_user.id,
                    Task.status == "open",
                    Task.due_at >= day_start,
                    Task.due_at < next_day,
                )
            )
            overdue = await session.scalar(
                select(func.count()).select_from(Task).where(
                    Task.organization_id == organization.id,
                    Task.owner_user_id == active_user.id,
                    Task.status == "open",
                    Task.due_at.is_not(None),
                    Task.due_at < datetime.now(timezone.utc),
                )
            )
            active_deals = await session.scalar(
                select(func.count()).select_from(Deal).where(
                    Deal.organization_id == organization.id,
                    Deal.owner_user_id == active_user.id,
                    Deal.stage.not_in({"won", "lost"}),
                )
            )
            client_count = await session.scalar(
                select(func.count()).select_from(Client).where(
                    Client.organization_id == organization.id,
                    Client.owner_user_id == active_user.id,
                    Client.is_archived.is_(False),
                )
            )
            text = (
                f"☀️ Твой день · {organization.name}\n\n"
                f"📅 Задач сегодня: {tasks_due or 0}\n"
                f"⚠️ Просрочено: {overdue or 0}\n"
                f"💼 Активных сделок: {active_deals or 0}\n"
                f"👥 Твоих клиентов: {client_count or 0}\n\n"
                "Открой раздел «Задачи» в меню SalesPilot, чтобы продолжить."
            )
            try:
                await bot.send_message(user.telegram_id, text)
            except TelegramForbiddenError:
                user.daily_digest_enabled = False
                logger.info("Disabled daily digest for blocked user %s", user.telegram_id)
            except Exception:
                logger.exception("Could not send daily digest to %s", user.telegram_id)
                continue
            else:
                user.last_digest_date = local_now.date()
        await session.commit()



async def send_client_followup_reminders(bot: Bot) -> None:
    async with SessionFactory() as session:
        result = await session.execute(
            select(Client, User)
            .join(User, User.id == Client.owner_user_id)
            .join(
                Membership,
                (Membership.user_id == User.id)
                & (Membership.organization_id == Client.organization_id)
                & Membership.is_active.is_(True),
            )
            .where(
                Client.is_archived.is_(False),
                Client.next_contact_at.is_not(None),
                Client.next_contact_at <= datetime.now(timezone.utc),
                Client.contact_reminded_at.is_(None),
            )
            .order_by(Client.next_contact_at)
            .limit(100)
        )
        for client, user in result.all():
            try:
                await bot.send_message(
                    user.telegram_id,
                    f"📞 Пора связаться с клиентом #{client.id}: {client.name}"
                    + (f"\nТелефон: {client.phone}" if client.phone else "")
                    + f"\nОткрой раздел «Клиенты» в меню SalesPilot и найди карточку #{client.id}.",
                )
            except TelegramForbiddenError:
                client.contact_reminded_at = datetime.now(timezone.utc)
                logger.info("User %s has blocked the bot; client reminder skipped", user.telegram_id)
            except Exception:
                logger.exception("Could not send client follow-up reminder for %s", client.id)
                continue
            else:
                client.contact_reminded_at = datetime.now(timezone.utc)
        await session.commit()


def create_scheduler(bot: Bot) -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler(timezone="UTC")
    scheduler.add_job(
        send_due_task_reminders,
        "interval",
        seconds=30,
        args=[bot],
        id="salespilot_task_reminders",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    scheduler.add_job(
        send_client_followup_reminders,
        "interval",
        seconds=30,
        args=[bot],
        id="salespilot_client_followup_reminders",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    scheduler.add_job(
        send_daily_digests,
        "interval",
        seconds=30,
        args=[bot],
        id="salespilot_daily_digests",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    return scheduler
