from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message

router = Router(name="help")


@router.message(Command("help"))
async def help_handler(message: Message) -> None:
    await message.answer(
        "🚀 SalesPilot — быстрые команды\n\n"
        "КЛИЕНТЫ\n"
        "/addclient — физлицо\n"
        "/addcompany Название | Телефон — компания\n"
        "/clients — список\n"
        "/search запрос — поиск\n"
        "/archive ID и /restore ID — архив\n\n"
        "ПРОДАЖИ\n"
        "/adddeal ID | Название | Сумма\n"
        "/deals — сделки\n"
        "/stage ID | этап | причина — изменить этап\n\n"
        "ЗАДАЧИ\n"
        "/addtask Название\n"
        "/tasks — список\n"
        "/done ID — завершить\n\n"
        "КОМАНДА\n"
        "/orgs — пространства\n"
        "/orgcreate Название — создать компанию\n"
        "/switch ID — переключить пространство\n"
        "/invite manager — приглашение\n"
        "/members — сотрудники\n"
        "/grant ID permission true|false — права"
    )
