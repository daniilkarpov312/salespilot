import asyncio
import logging
import os
import sys
from pathlib import Path
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from aiogram import Bot
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.exceptions import TelegramForbiddenError
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy import func, select
from sqlalchemy.engine import make_url

from app.database.models import Client, Deal, Membership, Task, User
from app.config import get_settings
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
            now_utc = datetime.now(timezone.utc)
            overdue = await session.scalar(
                select(func.count()).select_from(Task).where(
                    Task.organization_id == organization.id,
                    Task.owner_user_id == active_user.id,
                    Task.status == "open",
                    Task.due_at.is_not(None),
                    Task.due_at < now_utc,
                )
            )
            client_contacts_today = await session.scalar(
                select(func.count()).select_from(Client).where(
                    Client.organization_id == organization.id,
                    Client.owner_user_id == active_user.id,
                    Client.is_archived.is_(False),
                    Client.next_contact_at >= day_start,
                    Client.next_contact_at < next_day,
                )
            )
            client_contacts_overdue = await session.scalar(
                select(func.count()).select_from(Client).where(
                    Client.organization_id == organization.id,
                    Client.owner_user_id == active_user.id,
                    Client.is_archived.is_(False),
                    Client.next_contact_at.is_not(None),
                    Client.next_contact_at < day_start,
                )
            )
            deal_contacts_today = await session.scalar(
                select(func.count()).select_from(Deal).where(
                    Deal.organization_id == organization.id,
                    Deal.owner_user_id == active_user.id,
                    Deal.closed_at.is_(None),
                    Deal.next_contact_at >= day_start,
                    Deal.next_contact_at < next_day,
                )
            )
            deal_contacts_overdue = await session.scalar(
                select(func.count()).select_from(Deal).where(
                    Deal.organization_id == organization.id,
                    Deal.owner_user_id == active_user.id,
                    Deal.closed_at.is_(None),
                    Deal.next_contact_at.is_not(None),
                    Deal.next_contact_at < day_start,
                )
            )
            deals_without_next_step = await session.scalar(
                select(func.count()).select_from(Deal).where(
                    Deal.organization_id == organization.id,
                    Deal.owner_user_id == active_user.id,
                    Deal.closed_at.is_(None),
                    Deal.next_contact_at.is_(None),
                    (Deal.next_step.is_(None) | (Deal.next_step == "")),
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
                f"⚠️ Просроченных задач: {overdue or 0}\n"
                f"📞 Контакты с клиентами: сегодня {client_contacts_today or 0} · просрочено {client_contacts_overdue or 0}\n"
                f"💼 Контакты по сделкам: сегодня {deal_contacts_today or 0} · просрочено {deal_contacts_overdue or 0}\n"
                f"🧭 Сделок без следующего шага: {deals_without_next_step or 0}\n"
                f"📊 Активных сделок: {active_deals or 0}\n"
                f"👥 Твоих клиентов: {client_count or 0}\n\n"
                "Открой «Мой день» в меню SalesPilot, чтобы продолжить."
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




async def send_deal_followup_reminders(bot: Bot) -> None:
    async with SessionFactory() as session:
        result = await session.execute(
            select(Deal, User)
            .join(User, User.id == Deal.owner_user_id)
            .join(
                Membership,
                (Membership.user_id == User.id)
                & (Membership.organization_id == Deal.organization_id)
                & Membership.is_active.is_(True),
            )
            .where(
                Deal.closed_at.is_(None),
                Deal.next_contact_at.is_not(None),
                Deal.next_contact_at <= datetime.now(timezone.utc),
                Deal.next_contact_reminded_at.is_(None),
            )
            .order_by(Deal.next_contact_at, Deal.id)
            .limit(100)
        )
        for deal, user in result.all():
            try:
                await bot.send_message(
                    user.telegram_id,
                    f"📞 Пора связаться по сделке #{deal.id}: {deal.title}"
                    f"\nОткрой карточку сделки одним нажатием.",
                    reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
                        InlineKeyboardButton(
                            text="💼 Открыть сделку",
                            callback_data=f"deal:open:{deal.id}",
                        )
                    ]]),
                )
            except TelegramForbiddenError:
                deal.next_contact_reminded_at = datetime.now(timezone.utc)
                logger.info("User %s has blocked the bot; deal reminder skipped", user.telegram_id)
            except Exception:
                logger.exception("Could not send deal follow-up reminder for %s", deal.id)
                continue
            else:
                deal.next_contact_reminded_at = datetime.now(timezone.utc)
        await session.commit()


async def create_daily_sqlite_backup() -> None:
    settings = get_settings()
    database_url = settings.database_url
    parsed_url = make_url(database_url)
    if parsed_url.get_backend_name() != "sqlite" or parsed_url.database in (None, ":memory:"):
        logger.info("Daily local backup skipped: database is not a file-backed SQLite database")
        return

    env = os.environ.copy()
    env["DATABASE_URL"] = database_url
    if not env.get("BACKUP_DIR"):
        env["BACKUP_DIR"] = str(Path(parsed_url.database).expanduser().parent / "backups")
    env.setdefault("BACKUP_KEEP", "7")
    script = Path(__file__).resolve().parents[1] / "scripts" / "backup_sqlite.py"
    process = await asyncio.create_subprocess_exec(
        sys.executable,
        str(script),
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        env=env,
    )
    stdout, stderr = await process.communicate()
    if process.returncode != 0:
        logger.error(
            "Daily SQLite backup failed (exit %s): %s",
            process.returncode,
            (stderr or stdout).decode(errors="replace").strip(),
        )
        return
    logger.info("Daily SQLite backup completed: %s", stdout.decode(errors="replace").strip())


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
        send_deal_followup_reminders,
        "interval",
        seconds=30,
        args=[bot],
        id="salespilot_deal_followup_reminders",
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
    settings = get_settings()
    database_url = make_url(settings.database_url)
    if settings.app_env.lower() == "production" and (
        database_url.get_backend_name() == "sqlite"
        and database_url.database not in (None, ":memory:")
    ):
        scheduler.add_job(
            create_daily_sqlite_backup,
            "cron",
            hour=3,
            minute=15,
            id="salespilot_sqlite_daily_backup",
            replace_existing=True,
            max_instances=1,
            coalesce=True,
            misfire_grace_time=3600,
        )
        logger.info("Scheduled daily SQLite backup for 03:15 UTC")
    return scheduler
