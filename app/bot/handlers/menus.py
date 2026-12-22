from aiogram import F, Router
from aiogram.types import Message

from app.bot.keyboards.main import (
    clients_menu_keyboard, deals_menu_keyboard, main_menu_keyboard,
    more_menu_keyboard, sales_menu_keyboard, tasks_menu_keyboard,
)

router = Router(name="menus")


@router.message(F.text == "💼 Сделки")
async def deals_menu(message: Message) -> None:
    await message.answer("💼 Сделки\nВыбери действие.", reply_markup=deals_menu_keyboard())


@router.message(F.text == "📅 Задачи")
async def tasks_menu(message: Message) -> None:
    await message.answer("📅 Задачи и напоминания\nВыбери действие.", reply_markup=tasks_menu_keyboard())


@router.message(F.text == "🎯 Продажи")
async def sales_menu(message: Message) -> None:
    await message.answer("🎯 Инструменты продаж\nТехники, возражения и готовые сообщения.", reply_markup=sales_menu_keyboard())


@router.message(F.text == "📊 Аналитика")
async def analytics_menu(message: Message) -> None:
    await message.answer("📊 Аналитика\nОткрой статистику и план продаж: /stats · /target")


@router.message(F.text == "👥 Команда")
async def team_menu(message: Message) -> None:
    await message.answer("👥 Команда\nУчастники: /members · Пригласить сотрудника: /invite")


@router.message(F.text == "⚙️ Ещё")
async def more_menu(message: Message) -> None:
    await message.answer("⚙️ Дополнительные функции", reply_markup=more_menu_keyboard())


@router.message(F.text == "⬅️ Главное меню")
async def back_to_main(message: Message) -> None:
    await message.answer("Главное меню SalesPilot", reply_markup=main_menu_keyboard())


@router.message(F.text == "🧭 Воронка продаж")
async def pipeline_hint(message: Message) -> None:
    await message.answer("🧭 Воронка: /stages · Создать этап: /addstage key | Название")


@router.message(F.text == "🧠 Техники продаж")
async def techniques_hint(message: Message) -> None:
    await message.answer(
        "🧠 База техник продаж\n\n"
        "SPIN: ситуация → проблема → последствия → ценность решения.\n"
        "Работа с потребностью: выясни цель, критерии выбора, сроки и бюджет.\n"
        "Закрытие: согласуй конкретный следующий шаг.\n\n"
        "Библиотека возражений — кнопка «🛡 Возражения»."
    )
