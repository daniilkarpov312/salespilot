from aiogram import F, Router

from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message

from app.bot.keyboards.main import deals_menu_keyboard, pipeline_menu_keyboard, pipeline_items_keyboard, pipeline_reorder_keyboard
from app.database.session import SessionFactory
from app.services.pipelines import add_pipeline_stage, list_pipeline_stages, move_pipeline_stage, remove_pipeline_stage

from app.bot.ui import send_screen

router = Router(name="pipelines")


class PipelineForm(StatesGroup):
    stage_key = State()
    stage_label = State()
    remove_choice = State()
    reorder_choice = State()


@router.message(F.text.in_({"🧭 Воронка продаж", "📋 Этапы воронки"}))
async def stages_handler(message: Message) -> None:
    if message.from_user is None:
        return
    async with SessionFactory() as session:
        stages = await list_pipeline_stages(session, message.from_user.id)
    if not stages:
        await send_screen(message, "Этапы недоступны или у тебя нет доступа.", reply_markup=pipeline_menu_keyboard())
        return
    lines = ["📊 Этапы воронки:"]
    lines.extend(f"• {item['key']} — {item['label']}" for item in stages)
    lines.append("")
    lines.append("")
    await send_screen(message, "\n".join(lines), reply_markup=pipeline_menu_keyboard())


async def add_stage_handler(message: Message) -> None:
    if message.from_user is None:
        return
    parts = [part.strip() for part in (message.text or "").partition(" ")[2].split("|", 1)]
    if len(parts) != 2:
        await send_screen(message, "Укажи ключ и название этапа через |.")
        return
    try:
        async with SessionFactory() as session:
            stages = await add_pipeline_stage(session, message.from_user.id, parts[0], parts[1])
    except (ValueError, PermissionError) as exc:
        await send_screen(message, str(exc))
        return
    await send_screen(message, f"✅ Этап добавлен. Всего этапов: {len(stages)}.")


async def remove_stage_handler(message: Message) -> None:
    if message.from_user is None:
        return
    key = (message.text or "").partition(" ")[2].strip()
    if not key:
        await send_screen(message, "Укажи ключ этапа, который нужно удалить.")
        return
    try:
        async with SessionFactory() as session:
            removed = await remove_pipeline_stage(session, message.from_user.id, key)
    except (ValueError, PermissionError) as exc:
        await send_screen(message, str(exc))
        return
    await send_screen(message, "Этап удалён." if removed else "Этап не найден.")


@router.message(F.text == "➕ Добавить этап")
async def start_add_stage(message: Message, state: FSMContext) -> None:
    await state.set_state(PipelineForm.stage_key)
    await send_screen(message, "Введи короткий ключ этапа латиницей, например negotiation.")


@router.message(PipelineForm.stage_key)
async def stage_key_input(message: Message, state: FSMContext) -> None:
    key = (message.text or "").strip().lower()
    if not key or " " in key or "|" in key:
        await send_screen(message, "Ключ должен быть одним словом без пробелов. Попробуй ещё раз.")
        return
    await state.update_data(stage_key=key)
    await state.set_state(PipelineForm.stage_label)
    await send_screen(message, "Теперь введи название этапа, которое увидит команда.")


@router.message(PipelineForm.stage_label)
async def stage_label_input(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    data = await state.get_data()
    try:
        async with SessionFactory() as session:
            stages = await add_pipeline_stage(session, message.from_user.id, data.get("stage_key", ""), (message.text or "").strip())
    except (ValueError, PermissionError) as exc:
        await state.clear()
        await send_screen(message, str(exc), reply_markup=pipeline_menu_keyboard())
        return
    await state.clear()
    await send_screen(message, f"✅ Этап добавлен. Всего этапов: {len(stages)}.", reply_markup=pipeline_menu_keyboard())


@router.message(F.text == "↕️ Порядок этапов")
async def start_reorder_stages(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    async with SessionFactory() as session:
        stages = await list_pipeline_stages(session, message.from_user.id)
    movable = [(item["key"], item["label"]) for item in stages if item["key"] not in {"new", "won", "lost"}]
    if len(movable) < 2:
        await send_screen(message, "Для изменения порядка нужно минимум два обычных этапа.", reply_markup=pipeline_menu_keyboard())
        return
    await state.set_state(PipelineForm.reorder_choice)
    await send_screen(
        message,
        "Нажми ⬆️ или ⬇️ рядом с этапом, чтобы изменить его положение. Системные этапы «Успешно» и «Проиграно» остаются в конце.",
        reply_markup=pipeline_reorder_keyboard(movable),
    )


@router.message(PipelineForm.reorder_choice, F.text.startswith(("⬆️ ", "⬇️ ")))
async def reorder_stage_button(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    raw = (message.text or "").rsplit(" · ", 1)
    if len(raw) != 2:
        await send_screen(message, "Не удалось определить этап. Выбери его из списка.")
        return
    direction = "up" if (message.text or "").startswith("⬆️ ") else "down"
    try:
        async with SessionFactory() as session:
            stages = await move_pipeline_stage(session, message.from_user.id, raw[1].strip(), direction)
    except (ValueError, PermissionError) as exc:
        await send_screen(message, str(exc), reply_markup=pipeline_menu_keyboard())
        await state.clear()
        return
    movable = [(item["key"], item["label"]) for item in stages if item["key"] not in {"new", "won", "lost"}]
    await send_screen(message, "Порядок этапов обновлён. Можешь продолжить перемещение.", reply_markup=pipeline_reorder_keyboard(movable))


@router.message(F.text == "➖ Удалить этап")
async def start_remove_stage(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    async with SessionFactory() as session:
        stages = await list_pipeline_stages(session, message.from_user.id)
    items = [(item["key"], item["label"]) for item in stages]
    if not items:
        await send_screen(message, "Нет этапов для удаления.", reply_markup=pipeline_menu_keyboard())
        return
    await state.set_state(PipelineForm.remove_choice)
    await send_screen(message, "Выбери этап, который нужно удалить:", reply_markup=pipeline_items_keyboard(items))


@router.message(PipelineForm.remove_choice, F.text.startswith("➖ "))
async def remove_stage_button(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    raw = (message.text or "").rsplit(" · ", 1)
    if len(raw) != 2:
        await send_screen(message, "Не удалось определить этап. Выбери его из списка.")
        return
    try:
        async with SessionFactory() as session:
            removed = await remove_pipeline_stage(session, message.from_user.id, raw[1].strip())
    except (ValueError, PermissionError) as exc:
        await state.clear()
        await send_screen(message, str(exc), reply_markup=pipeline_menu_keyboard())
        return
    await state.clear()
    await send_screen(message, "Этап удалён." if removed else "Этап не найден.", reply_markup=pipeline_menu_keyboard())


@router.message(F.text == "⬅️ К воронке")
async def back_to_pipeline(message: Message, state: FSMContext) -> None:
    await state.clear()
    await send_screen(message, "📊 Настройка воронки продаж.", reply_markup=pipeline_menu_keyboard())
