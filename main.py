import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.fsm.storage.memory import MemoryStorage

from app.bot.handlers.router import root_router
from app.bot.ui import DeleteIncomingMessageMiddleware, PrivateCallbackMiddleware
from app.config import get_settings
from app.database.session import close_database, init_database
from app.scheduler import create_scheduler


async def main() -> None:
    settings = get_settings()
    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    await init_database()
    bot = Bot(
        token=settings.bot_token.get_secret_value(),
        default=DefaultBotProperties(),
    )
    dispatcher = Dispatcher(storage=MemoryStorage())
    dispatcher.message.outer_middleware(DeleteIncomingMessageMiddleware())
    dispatcher.callback_query.outer_middleware(PrivateCallbackMiddleware())
    dispatcher.include_router(root_router)
    scheduler = create_scheduler(bot)
    try:
        await bot.set_my_commands([])
        scheduler.start()
        logging.info("SalesPilot is starting")
        await dispatcher.start_polling(bot)
    finally:
        if scheduler.running:
            scheduler.shutdown(wait=False)
        await bot.session.close()
        await close_database()


if __name__ == "__main__":
    asyncio.run(main())
