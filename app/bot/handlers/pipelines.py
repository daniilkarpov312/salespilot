from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import Message

from app.database.session import SessionFactory
from app.services.pipelines import add_pipeline_stage, list_pipeline_stages, remove_pipeline_stage

router = Router(name="pipelines")


@router.message(Command("stages"))
@router.message(F.text == "🧭 Воронка продаж")
async def stages_handler(message: Message) -> None:
    if message.from_user is None:
        return
    async with SessionFactory() as session:
        stages = await list_pipeline_stages(session, message.from_user.id)
    if not stages:
        await message.answer("Этапы недоступны или у тебя нет доступа.")
        return
    lines = ["📊 Этапы воронки:"]
    lines.extend(f"• {item['key']} — {item['label']}" for item in stages)
    lines.append("\nДобавить этап: /addstage key | Название")
    lines.append("Удалить этап: /removestage key")
    await message.answer("\n".join(lines))


@router.message(Command("addstage"))
async def add_stage_handler(message: Message) -> None:
    if message.from_user is None:
        return
    parts = [part.strip() for part in (message.text or "").partition(" ")[2].split("|", 1)]
    if len(parts) != 2:
        await message.answer("Формат: /addstage key | Название этапа")
        return
    try:
        async with SessionFactory() as session:
            stages = await add_pipeline_stage(session, message.from_user.id, parts[0], parts[1])
    except (ValueError, PermissionError) as exc:
        await message.answer(str(exc))
        return
    await message.answer(f"✅ Этап добавлен. Всего этапов: {len(stages)}.")


@router.message(Command("removestage"))
async def remove_stage_handler(message: Message) -> None:
    if message.from_user is None:
        return
    key = (message.text or "").partition(" ")[2].strip()
    if not key:
        await message.answer("Формат: /removestage key")
        return
    try:
        async with SessionFactory() as session:
            removed = await remove_pipeline_stage(session, message.from_user.id, key)
    except (ValueError, PermissionError) as exc:
        await message.answer(str(exc))
        return
    await message.answer("Этап удалён." if removed else "Этап не найден.")
