from aiogram import F, Router

from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from app.bot.keyboards.main import sales_menu_keyboard
from app.bot.ui import send_screen
from app.services.sales_playbook import (
    find_objection, list_objections, list_industry_packs,
    list_industry_scenarios, get_industry_scenario,
)

router = Router(name="playbook")


class ObjectionForm(StatesGroup):
    query = State()


def _objections_keyboard() -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(
            text=item["title"],
            callback_data=f"objection:item:{item['key']}",
        )]
        for item in list_objections()
    ]
    rows.append([
        InlineKeyboardButton(text="⬅️ К продажам", callback_data="objection:sales")
    ])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _objection_detail_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="⬅️ Ко всем возражениям", callback_data="objection:list")
    ]])


def _objection_text(item: dict[str, object]) -> str:
    return (
        f"🎯 {item['title']}\n\n"
        f"**1. Как понять причину**\n{item['diagnosis']}\n\n"
        f"**2. Базовый ответ**\n{item['response']}\n\n"
        f"**3. Пример фразы**\n{item['script']}\n\n"
        f"**4. Уточняющий вопрос**\n{item['question']}\n\n"
        f"**5. Следующий шаг**\n{item['next_step']}\n\n"
        f"**Что зафиксировать в CRM**\n{item['crm_action']}\n\n"
        f"**Чего избегать**\n{item['avoid']}"
    )


@router.message(F.text.in_({"🛡 Возражения", "🎯 Библиотека возражений"}))
async def playbook_handler(message: Message, state: FSMContext | None = None) -> None:
    lines = ["📚 Библиотека работы с возражениями:", ""]
    lines.append("Нажми на возражение, чтобы открыть готовую отработку.")
    lines.append("Или опиши ситуацию клиента обычным сообщением — подберу подходящий вариант.")
    if state is not None:
        await state.set_state(ObjectionForm.query)
    await send_screen(
        message,
        "\n".join(lines),
        reply_markup=_objections_keyboard(),
    )


@router.callback_query(F.data == "objection:sales")
async def objection_sales_callback(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    if callback.message is not None:
        await send_screen(
            callback.message,
            "🎯 Инструменты продаж\\nТехники, возражения и готовые сообщения.",
            reply_markup=sales_menu_keyboard(),
        )
    await callback.answer()


@router.callback_query(F.data == "objection:list")
async def objection_list_callback(callback: CallbackQuery, state: FSMContext) -> None:
    if state is not None:
        await state.set_state(ObjectionForm.query)
    if callback.message is not None:
        await send_screen(
            callback.message,
            "📚 Библиотека работы с возражениями:\n\n"
            "Нажми на возражение, чтобы открыть готовую отработку. "
            "Или опиши ситуацию клиента обычным сообщением.",
            reply_markup=_objections_keyboard(),
        )
    await callback.answer()


@router.callback_query(F.data.startswith("objection:item:"))
async def objection_detail_callback(callback: CallbackQuery, state: FSMContext) -> None:
    key = callback.data.rsplit(":", 1)[-1]
    item = next((entry for entry in list_objections() if entry["key"] == key), None)
    if state is not None:
        await state.clear()
    if item is None:
        await callback.answer("Не удалось найти это возражение. Открой библиотеку заново.", show_alert=True)
        return
    if callback.message is not None:
        await send_screen(
            callback.message,
            _objection_text(item),
            parse_mode="Markdown",
            reply_markup=_objection_detail_keyboard(),
        )
    await callback.answer()


@router.message(ObjectionForm.query)
async def objection_text_handler(message: Message, state: FSMContext) -> None:
    query = (message.text or "").strip()
    if not query:
        await send_screen(message, "Напиши возражение текстом, например: «дорого» или «нужно подумать».", reply_markup=sales_menu_keyboard())
        return
    item = find_objection(query)
    if item is None:
        await send_screen(message, "Не нашёл точное совпадение. Попробуй описать возражение другими словами.", reply_markup=sales_menu_keyboard())
        return
    await state.clear()
    await send_screen(
        message,
        _objection_text(item),
        parse_mode="Markdown",
        reply_markup=_objection_detail_keyboard(),
    )


async def objection_handler(message: Message) -> None:
    query = (message.text or "").partition(" ")[2].strip()
    item = find_objection(query) if query else None
    if item is None:
        await send_screen(message, "Не нашёл подходящее возражение. Открой раздел «Возражения» и опиши ситуацию своими словами.")
        return
    await send_screen(
        message,
        _objection_text(item),
        parse_mode="Markdown",
        reply_markup=_objection_detail_keyboard(),
    )


def _industry_packs_keyboard() -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(
            text=f"{item['title']} · {item['count']} сценария",
            callback_data=f"industry:pack:{item['key']}",
        )]
        for item in list_industry_packs()
    ]
    rows.append([InlineKeyboardButton(text="⬅️ К продажам", callback_data="industry:sales")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _industry_scenarios_keyboard(industry: str) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(
            text=item["title"],
            callback_data=f"industry:item:{industry}:{item['key']}",
        )]
        for item in list_industry_scenarios(industry)
    ]
    rows.append([InlineKeyboardButton(text="⬅️ К отраслям", callback_data="industry:list")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _industry_detail_keyboard(industry: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⬅️ К сценариям отрасли", callback_data=f"industry:pack:{industry}")],
        [InlineKeyboardButton(text="⬅️ Ко всем отраслям", callback_data="industry:list")],
    ])


def _industry_scenario_text(item: dict[str, object]) -> str:
    return (
        f"🏭 **{item['industry_title']} · {item['title']}**\n\n"
        f"**1. Как понять ситуацию**\n{item['diagnosis']}\n\n"
        f"**2. Пример ответа**\n{item['response']}\n\n"
        f"**3. Уточняющий вопрос**\n{item['question']}\n\n"
        f"**4. Следующий шаг**\n{item['next_step']}\n\n"
        f"**5. Что записать в CRM**\n{item['crm_action']}\n\n"
        f"**Чего избегать**\n{item['avoid']}"
    )


@router.message(F.text == "🏭 Отраслевые сценарии")
async def industry_playbook_handler(message: Message, state: FSMContext) -> None:
    await state.clear()
    await send_screen(
        message,
        "🏭 Отраслевые сценарии продаж\\nВыбери сферу, чтобы открыть типовые ситуации и готовые фразы.",
        reply_markup=_industry_packs_keyboard(),
    )


@router.callback_query(F.data == "industry:list")
async def industry_list_callback(callback: CallbackQuery) -> None:
    if callback.message is not None:
        await send_screen(
            callback.message,
            "🏭 Выбери сферу продаж:",
            reply_markup=_industry_packs_keyboard(),
        )
    await callback.answer()


@router.callback_query(F.data.startswith("industry:pack:"))
async def industry_pack_callback(callback: CallbackQuery) -> None:
    industry = callback.data.rsplit(":", 1)[-1]
    pack = next((item for item in list_industry_packs() if item["key"] == industry), None)
    if pack is None:
        await callback.answer("Не удалось найти отрасль.", show_alert=True)
        return
    if callback.message is not None:
        await send_screen(
            callback.message,
            f"🏭 {pack['title']}\\nВыбери ситуацию клиента:",
            reply_markup=_industry_scenarios_keyboard(industry),
        )
    await callback.answer()


@router.callback_query(F.data.startswith("industry:item:"))
async def industry_scenario_callback(callback: CallbackQuery) -> None:
    parts = (callback.data or "").split(":")
    if len(parts) != 4:
        await callback.answer("Не удалось определить сценарий.", show_alert=True)
        return
    item = get_industry_scenario(parts[2], parts[3])
    if item is None:
        await callback.answer("Сценарий не найден.", show_alert=True)
        return
    if callback.message is not None:
        await send_screen(
            callback.message,
            _industry_scenario_text(item),
            parse_mode="Markdown",
            reply_markup=_industry_detail_keyboard(parts[2]),
        )
    await callback.answer()


@router.callback_query(F.data == "industry:sales")
async def industry_sales_callback(callback: CallbackQuery) -> None:
    if callback.message is not None:
        await send_screen(
            callback.message,
            "🎯 Инструменты продаж",
            reply_markup=sales_menu_keyboard(),
        )
    await callback.answer()
