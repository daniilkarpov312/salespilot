from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import Message

from app.database.session import SessionFactory
from app.services.tasks import complete_task, create_task, list_tasks

router = Router(name="tasks")


@router.message(Command("addtask"))
async def add_task_handler(message: Message) -> None:
    if message.from_user is None:
        return
    title = (message.text or "").partition(" ")[2].strip()
    if len(title) < 2:
        await message.answer("Напиши задачу после команды. Например: /addtask Позвонить Ивану")
        return
    if len(title) > 200:
        await message.answer("Название задачи должно быть не длиннее 200 символов.")
        return
    async with SessionFactory() as session:
        task = await create_task(session, message.from_user.id, title)
    await message.answer(f"✅ Задача #{task.id} создана: {task.title}")


@router.message(Command("tasks"))
@router.message(F.text == "✅ Задачи")
async def tasks_handler(message: Message) -> None:
    if message.from_user is None:
        return
    async with SessionFactory() as session:
        tasks = await list_tasks(session, message.from_user.id)
    if not tasks:
        await message.answer("🎉 Активных задач нет. Добавить: /addtask Название")
        return
    lines = ["✅ Активные задачи:"]
    lines.extend(f"#{task.id} · {task.title} — /done {task.id}" for task in tasks)
    lines.append("\nЧтобы завершить задачу: /done ID (например, /done 3).")
    await message.answer("\n".join(lines))


@router.message(Command("done"))
async def done_task_handler(message: Message) -> None:
    if message.from_user is None:
        return
    raw_id = (message.text or "").partition(" ")[2].strip()
    if not raw_id.isdigit():
        await message.answer("Укажи номер задачи: /done 3")
        return
    async with SessionFactory() as session:
        completed = await complete_task(session, message.from_user.id, int(raw_id))
    await message.answer("✅ Задача выполнена." if completed else "Задача не найдена или у тебя нет доступа.")
