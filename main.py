import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.fsm.storage.memory import MemoryStorage

from app.bot.commands import BOT_COMMANDS
from app.bot.handlers.router import root_router
from app.config import get_settings
from app.database.session import close_database, init_database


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
    dispatcher.include_router(root_router)
    try:
        await bot.set_my_commands(BOT_COMMANDS)
        logging.info("SalesPilot is starting")
        await dispatcher.start_polling(bot)
    finally:
        await bot.session.close()
        await close_database()


if __name__ == "__main__":
    asyncio.run(main())
