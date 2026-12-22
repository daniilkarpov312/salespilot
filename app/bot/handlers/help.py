from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message

router = Router(name="help")


@router.message(Command("help"))
async def help_handler(message: Message) -> None:
    await message.answer(
        "🚀 <b>SalesPilot — быстрые команды</b>\n\n"
        "<b>Клиенты</b>\n"
        "/addclient — физлицо\n"
        "/addcompany Название | Телефон — компания\n"
        "/clients — список\n"
        "/search запрос — поиск\n"
        "/archive ID и /restore ID — архив\n\n"
        "<b>Продажи</b>\n"
        "/adddeal ID | Название | Сумма\n"
        "/deals — сделки\n"
        "/stage ID | этап | причина — изменить этап\n\n"
        "<b>Задачи</b>\n"
        "/addtask Название\n"
        "/tasks — список\n"
        "/done ID — завершить\n\n"
        "<b>Команда</b>\n"
        "/orgs — пространства\n"
        "/orgcreate Название — создать компанию\n"
        "/switch ID — переключить пространство\n"
        "/invite manager — приглашение\n"
        "/members — сотрудники\n"
        "/grant ID permission true|false — права"
    )
