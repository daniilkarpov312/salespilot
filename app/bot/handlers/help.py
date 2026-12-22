from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import Message

from app.bot.ui import send_screen

router = Router(name="help")


@router.message(Command("help"))
@router.message(F.text == "❓ Помощь")
async def help_handler(message: Message) -> None:
    await send_screen(message, 
        "🚀 SalesPilot — быстрые команды\n\n"
        "КЛИЕНТЫ\n"
        "/addclient — физлицо\n"
        "/addcompany Название | Телефон | Контакт | ИНН | Email | Адрес | Сфера\n"
        "/clients — список\n"
        "/client ID — карточка клиента\n"
        "/editclient ID | поле | значение — изменить\n"
        "/search запрос — поиск\n"
        "/filter type|status|source|city|industry значение\n"
        "/note ID | Текст — добавить заметку\n"
        "/notes ID — история заметок\n"
        "/archive ID и /restore ID — архив\n"
        "/transfer CLIENT_ID TELEGRAM_ID — передача\n"
        "/import — загрузить CSV/XLSX\n"
        "/export — экспорт CSV\n"
        "/export_xlsx — экспорт XLSX\n\n"
        "ПРОДАЖИ\n"
        "/adddeal ID | Название | Сумма\n"
        "/deals — сделки\n"
        "/stages — этапы воронки\n"
        "/addstage key | Название — добавить этап\n"
        "/removestage key — удалить этап\n"
        "/stage ID | этап | причина — изменить сделку\n"
        "/stats — статистика\n"
        "/settarget СУММА — план на месяц\n"
        "/target — выполнение плана\n"
        "/templates — шаблоны\n"
        "/template_add Название | Текст — создать шаблон\n"
        "/template ID — открыть шаблон\n"
        "/template_delete ID — удалить шаблон\n\n"
        "ЗАДАЧИ\n"
        "/addtask Название\n"
        "/addrecurring weekly YYYY-MM-DD HH:MM | Название | YYYY-MM-DD — повтор\n"
        "/edittask ID | Название | YYYY-MM-DD HH:MM — изменить задачу\n"
        "/addtask YYYY-MM-DD HH:MM | Название — задача со сроком\n"
        "/tasks — список\n"
        "/done ID — завершить\n"
        "/timezone Europe/Moscow — часовой пояс\n"
        "/digest on|off — ежедневная сводка\n"
        "/digesttime 09:00 — время сводки\n\n"
        "КОМАНДА\n"
        "/orgs — пространства\n"
        "/orgcreate Название — создать компанию\n"
        "/switch ID — переключить пространство\n"
        "/invite manager — приглашение\n"
        "/members — сотрудники\n"
        "/grant ID permission true|false — права\n"
        "/audit — журнал действий (владелец/администратор)\n"
        "/playbook — библиотека возражений\n"
        "/objection текст — подсказка по возражению"
    )
