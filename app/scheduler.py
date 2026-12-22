import logging
from datetime import datetime, timezone

from aiogram import Bot
from aiogram.exceptions import TelegramForbiddenError
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy import select

from app.database.models import Task, User
from app.database.session import SessionFactory

logger = logging.getLogger(__name__)


async def send_due_task_reminders(bot: Bot) -> None:
    async with SessionFactory() as session:
        result = await session.execute(
            select(Task, User)
            .join(User, User.id == Task.owner_user_id)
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
                logger.info("User %s has blocked the bot; reminder skipped", user.telegram_id)
            except Exception:
                logger.exception("Could not send reminder for task %s", task.id)
                continue
            task.reminded_at = datetime.now(timezone.utc)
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
    return scheduler
