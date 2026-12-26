from aiogram import F, Router

from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message

from app.bot.keyboards.main import (
    deals_menu_keyboard, pipeline_menu_keyboard, pipeline_items_keyboard,
    pipeline_reorder_keyboard, pipeline_list_keyboard,
    pipeline_requirement_stage_keyboard, pipeline_requirement_fields_keyboard,
)
from app.database.session import SessionFactory
from app.services.accounts import get_active_membership
from app.services.permissions import has_permission
from app.services.pipelines import (
    add_pipeline_stage, create_pipeline, list_pipelines, list_pipeline_stages,
    move_pipeline_stage, remove_pipeline_stage, set_pipeline_stage_requirements,
    STAGE_REQUIREMENT_FIELDS,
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
    requirements_stage = State()
    requirements_fields = State()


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




@router.message(F.text == "📌 Обязательные поля")
async def start_stage_requirements(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    pipeline_id = await _selected_pipeline_id(state)
    async with SessionFactory() as session:
        context = await get_active_membership(session, message.from_user.id)
        pipelines = await list_pipelines(session, message.from_user.id)
        stages = await list_pipeline_stages(session, message.from_user.id, pipeline_id)
    if not context or not has_permission(context[1], "pipelines.manage"):
        await send_screen(message, "Настраивать обязательные поля может только владелец или администратор.", reply_markup=deals_menu_keyboard())
        return
    if not stages:
        await send_screen(message, "Сначала выбери воронку.", reply_markup=pipeline_menu_keyboard())
        return
    await state.set_state(PipelineForm.requirements_stage)
    await send_screen(
        message,
        "Выбери этап. Для каждого этапа можно отдельно задать данные, без которых сделку нельзя будет перевести дальше.",
        reply_markup=pipeline_requirement_stage_keyboard([(item["key"], item["label"]) for item in stages]),
    )


@router.message(PipelineForm.requirements_stage, F.text.startswith("📌 "))
async def choose_requirements_stage(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    raw = (message.text or "").rsplit(" · ", 1)
    if len(raw) != 2:
        await send_screen(message, "Выбери этап из списка.")
        return
    stage_key = raw[1].strip()
    pipeline_id = await _selected_pipeline_id(state)
    async with SessionFactory() as session:
        pipelines = await list_pipelines(session, message.from_user.id)
        pipeline = next((item for item in pipelines if item.id == pipeline_id), None)
    if pipeline is None or stage_key not in {item.get("key") for item in (pipeline.stages or [])}:
        await state.clear()
        await send_screen(message, "Воронка или этап не найдены.", reply_markup=deals_menu_keyboard())
        return
    selected = list((pipeline.stage_requirements or {}).get(stage_key, []))
    await state.update_data(requirements_stage_key=stage_key, requirements_selected=selected)
    await state.set_state(PipelineForm.requirements_fields)
    await send_screen(
        message,
        "Отметь данные, которые менеджер должен заполнить перед переходом на этот этап. Повторное нажатие снимает отметку.",
        reply_markup=pipeline_requirement_fields_keyboard(list(STAGE_REQUIREMENT_FIELDS.items()), selected),
    )


@router.message(PipelineForm.requirements_fields, F.text.startswith(("✅ ", "▫️ ")))
async def toggle_requirement_field(message: Message, state: FSMContext) -> None:
    raw = (message.text or "").rsplit(" · ", 1)
    if len(raw) != 2 or raw[1].strip() not in STAGE_REQUIREMENT_FIELDS:
        await send_screen(message, "Выбери поле из списка.")
        return
    key = raw[1].strip()
    data = await state.get_data()
    selected = list(data.get("requirements_selected", []))
    if key in selected:
        selected.remove(key)
    else:
        selected.append(key)
    await state.update_data(requirements_selected=selected)
    await send_screen(
        message,
        "Отметь обязательные данные. Можно выбрать несколько полей или оставить список пустым.",
        reply_markup=pipeline_requirement_fields_keyboard(list(STAGE_REQUIREMENT_FIELDS.items()), selected),
    )


@router.message(PipelineForm.requirements_fields, F.text == "💾 Сохранить требования")
async def save_stage_requirements(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    data = await state.get_data()
    pipeline_id = await _selected_pipeline_id(state)
    try:
        async with SessionFactory() as session:
            await set_pipeline_stage_requirements(
                session,
                message.from_user.id,
                int(pipeline_id),
                str(data.get("requirements_stage_key", "")),
                list(data.get("requirements_selected", [])),
            )
    except (ValueError, PermissionError) as exc:
        await state.set_state(None)
        await send_screen(message, str(exc), reply_markup=pipeline_menu_keyboard())
        return
    await state.set_state(None)
    await _show_selected_pipeline(message, state)


@router.message(PipelineForm.requirements_fields, F.text == "⬅️ К выбору этапа")
async def back_to_requirement_stages(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    pipeline_id = await _selected_pipeline_id(state)
    async with SessionFactory() as session:
        stages = await list_pipeline_stages(session, message.from_user.id, pipeline_id)
    await state.set_state(PipelineForm.requirements_stage)
    await send_screen(
        message,
        "Выбери этап для настройки обязательных данных:",
        reply_markup=pipeline_requirement_stage_keyboard([(item["key"], item["label"]) for item in stages]),
    )


@router.message(PipelineForm.requirements_stage, F.text == "⬅️ К воронке")
async def cancel_stage_requirements(message: Message, state: FSMContext) -> None:
    await state.set_state(None)
    await _show_selected_pipeline(message, state)
\n\n@router.message(F.text == "⬅️ К воронке")
async def back_to_pipeline(message: Message, state: FSMContext) -> None:
    await state.set_state(None)
    await _show_selected_pipeline(message, state)


@router.message(F.text == "⬅️ К списку воронок")
async def back_to_pipeline_list(message: Message, state: FSMContext) -> None:
    await state.set_state(None)
    await pipeline_list_handler(message, state)



@router.message(F.text == "⬅️ К сделкам")
async def cancel_pipeline_selection(message: Message, state: FSMContext) -> None:
    await state.set_state(None)
    await send_screen(message, "💼 Сделки", reply_markup=deals_menu_keyboard())
