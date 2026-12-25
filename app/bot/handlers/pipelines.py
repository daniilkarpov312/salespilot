from aiogram import F, Router

from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message

from app.bot.keyboards.main import (
    deals_menu_keyboard, pipeline_menu_keyboard, pipeline_items_keyboard,
    pipeline_reorder_keyboard, pipeline_list_keyboard,
)
from app.database.session import SessionFactory
from app.services.accounts import get_active_membership
from app.services.permissions import has_permission
from app.services.pipelines import (
    add_pipeline_stage, create_pipeline, list_pipelines, list_pipeline_stages,
    move_pipeline_stage, remove_pipeline_stage,
)
from app.bot.ui import send_screen

router = Router(name="pipelines")


class PipelineForm(StatesGroup):
    pipeline_choice = State()
    pipeline_name = State()
    stage_key = State()
    stage_label = State()
    remove_choice = State()
    reorder_choice = State()


async def _selected_pipeline_id(state: FSMContext) -> int | None:
    data = await state.get_data()
    value = data.get("selected_pipeline_id")
    return int(value) if value is not None else None


async def _show_selected_pipeline(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    pipeline_id = await _selected_pipeline_id(state)
    async with SessionFactory() as session:
        pipelines = await list_pipelines(session, message.from_user.id)
        context = await get_active_membership(session, message.from_user.id)
        pipeline = next((item for item in pipelines if item.id == pipeline_id), None)
        if pipeline is None:
            pipeline = next((item for item in pipelines if item.is_default), None)
            if pipeline is not None:
                await state.update_data(selected_pipeline_id=pipeline.id)
        stages = await list_pipeline_stages(
            session, message.from_user.id, pipeline.id if pipeline else None
        )
    if pipeline is None:
        await send_screen(message, "Воронки недоступны или нет прав доступа.", reply_markup=deals_menu_keyboard())
        return
    can_manage = bool(context and has_permission(context[1], "pipelines.manage"))
    lines = [f"📊 Воронка: {pipeline.name}"]
    lines.extend(f"• {item['label']} · {item['key']}" for item in stages)
    await send_screen(message, "\n".join(lines), reply_markup=pipeline_menu_keyboard(can_manage=can_manage))


@router.message(F.text == "🗂 Мои воронки")
async def pipeline_list_handler(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    async with SessionFactory() as session:
        pipelines = await list_pipelines(session, message.from_user.id)
        context = await get_active_membership(session, message.from_user.id)
    can_manage = bool(context and has_permission(context[1], "pipelines.manage"))
    if not pipelines:
        await send_screen(message, "Воронки недоступны или нет прав доступа.", reply_markup=deals_menu_keyboard())
        return
    await state.set_state(PipelineForm.pipeline_choice)
    await send_screen(
        message, "Выбери воронку для настройки или создай новую:",
        reply_markup=pipeline_list_keyboard([(item.id, item.name) for item in pipelines], can_manage=can_manage),
    )


@router.message(PipelineForm.pipeline_choice, F.text.startswith("🧭 "))
async def choose_pipeline_handler(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    tail = (message.text or "").rsplit("#", 1)
    if len(tail) != 2 or not tail[1].isdigit():
        await send_screen(message, "Выбери воронку из списка.")
        return
    pipeline_id = int(tail[1])
    async with SessionFactory() as session:
        pipelines = await list_pipelines(session, message.from_user.id)
    if pipeline_id not in {item.id for item in pipelines}:
        await state.clear()
        await send_screen(message, "Воронка не найдена в твоём рабочем пространстве.", reply_markup=deals_menu_keyboard())
        return
    await state.update_data(selected_pipeline_id=pipeline_id)
    await state.set_state(None)
    await _show_selected_pipeline(message, state)


@router.message(F.text == "➕ Создать воронку")
async def start_create_pipeline(message: Message, state: FSMContext) -> None:
    await state.set_state(PipelineForm.pipeline_name)
    await send_screen(message, "Введи название новой воронки (от 2 до 100 символов).")


@router.message(PipelineForm.pipeline_name)
async def create_pipeline_handler(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    try:
        async with SessionFactory() as session:
            pipeline = await create_pipeline(session, message.from_user.id, (message.text or "").strip())
    except (ValueError, PermissionError) as exc:
        await state.set_state(None)
        await send_screen(message, str(exc), reply_markup=deals_menu_keyboard())
        return
    await state.update_data(selected_pipeline_id=pipeline.id)
    await state.set_state(None)
    await _show_selected_pipeline(message, state)


@router.message(F.text.in_({"🧭 Воронка продаж", "📋 Этапы воронки"}))
async def stages_handler(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    if await _selected_pipeline_id(state) is None:
        async with SessionFactory() as session:
            pipelines = await list_pipelines(session, message.from_user.id)
        default_pipeline = next((item for item in pipelines if item.is_default), None)
        if default_pipeline is not None:
            await state.update_data(selected_pipeline_id=default_pipeline.id)
    await _show_selected_pipeline(message, state)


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
    async with SessionFactory() as session:
        context = await get_active_membership(session, message.from_user.id)
    can_manage = bool(context and has_permission(context[1], "pipelines.manage"))
    try:
        async with SessionFactory() as session:
            stages = await add_pipeline_stage(
                session, message.from_user.id, data.get("stage_key", ""),
                (message.text or "").strip(), pipeline_id=data.get("selected_pipeline_id"),
            )
    except (ValueError, PermissionError) as exc:
        await state.set_state(None)
        await send_screen(message, str(exc), reply_markup=pipeline_menu_keyboard(can_manage=can_manage))
        return
    await state.set_state(None)
    await send_screen(message, f"✅ Этап добавлен. Всего этапов: {len(stages)}.", reply_markup=pipeline_menu_keyboard())


@router.message(F.text == "↕️ Порядок этапов")
async def start_reorder_stages(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    pipeline_id = await _selected_pipeline_id(state)
    async with SessionFactory() as session:
        stages = await list_pipeline_stages(session, message.from_user.id, pipeline_id)
    movable = [(item["key"], item["label"]) for item in stages if item["key"] not in {"new", "won", "lost"}]
    if len(movable) < 2:
        await send_screen(message, "Для изменения порядка нужно минимум два обычных этапа.", reply_markup=pipeline_menu_keyboard())
        return
    await state.set_state(PipelineForm.reorder_choice)
    await send_screen(
        message,
        "Нажми ⬆️ или ⬇️ рядом с этапом, чтобы изменить его положение. Системные этапы остаются на своих местах.",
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
            stages = await move_pipeline_stage(
                session, message.from_user.id, raw[1].strip(), direction,
                pipeline_id=await _selected_pipeline_id(state),
            )
    except (ValueError, PermissionError) as exc:
        await state.set_state(None)
        await send_screen(message, str(exc), reply_markup=pipeline_menu_keyboard())
        return
    movable = [(item["key"], item["label"]) for item in stages if item["key"] not in {"new", "won", "lost"}]
    await send_screen(message, "Порядок этапов обновлён. Можешь продолжить перемещение.", reply_markup=pipeline_reorder_keyboard(movable))


@router.message(F.text == "➖ Удалить этап")
async def start_remove_stage(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    async with SessionFactory() as session:
        stages = await list_pipeline_stages(
            session, message.from_user.id, await _selected_pipeline_id(state)
        )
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
            removed = await remove_pipeline_stage(
                session, message.from_user.id, raw[1].strip(),
                pipeline_id=await _selected_pipeline_id(state),
            )
    except (ValueError, PermissionError) as exc:
        await state.set_state(None)
        await send_screen(message, str(exc), reply_markup=pipeline_menu_keyboard())
        return
    await state.set_state(None)
    await send_screen(message, "Этап удалён." if removed else "Этап не найден.", reply_markup=pipeline_menu_keyboard())


@router.message(F.text == "⬅️ К воронке")
async def back_to_pipeline(message: Message, state: FSMContext) -> None:
    await state.set_state(None)
    await _show_selected_pipeline(message, state)


@router.message(F.text == "⬅️ К списку воронок")
async def back_to_pipeline_list(message: Message, state: FSMContext) -> None:
    await state.set_state(None)
    await pipeline_list_handler(message, state)



@router.message(PipelineForm.pipeline_choice, F.text == "⬅️ К сделкам")
async def cancel_pipeline_selection(message: Message, state: FSMContext) -> None:
    await state.set_state(None)
    await send_screen(message, "💼 Сделки", reply_markup=deals_menu_keyboard())
