from __future__ import annotations

import logging

from aiogram.exceptions import TelegramAPIError
from aiogram.types import Message

logger = logging.getLogger(__name__)

# One replaceable screen per private chat/user for the lifetime of the bot process.
_screen_messages: dict[int, int] = {}


async def send_screen(message: Message, text: str, **kwargs):
    """Replace the previous bot screen, then send the new one."""
    if not hasattr(message, "chat"):
        return await message.answer(text, **kwargs)
    key = message.chat.id
    previous_id = _screen_messages.get(key)
    if previous_id is not None:
        try:
            await message.bot.delete_message(chat_id=message.chat.id, message_id=previous_id)
        except TelegramAPIError:
            logger.debug("Could not remove previous screen %s", previous_id, exc_info=True)
    sent = await message.answer(text, **kwargs)
    _screen_messages[key] = sent.message_id
    return sent


async def delete_incoming_message(message: Message) -> None:
    """Best-effort cleanup of user input after its handler has processed it."""
    try:
        await message.delete()
    except TelegramAPIError:
        logger.debug("Could not delete incoming message %s", message.message_id, exc_info=True)


class DeleteIncomingMessageMiddleware:
    async def __call__(self, handler, event: Message, data: dict):
        try:
            return await handler(event, data)
        finally:
            await delete_incoming_message(event)
