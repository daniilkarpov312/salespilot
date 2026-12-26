from __future__ import annotations

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from app.bot.keyboards.main import dentistry_menu_keyboard, dentistry_tools_keyboard, main_menu_keyboard
from app.bot.ui import send_screen
from app.services.dental_knowledge import (
    ALL_SERVICES, COMPARE, GLOSSARY, MESSAGE_TEMPLATES, PROBLEMS,
    QUESTIONS, QUIZ, SALES, SALES_FLOW, SCRIPTS, TRAINING_SCENARIOS,
    dental_item_text, search_dental_knowledge,
)

router = Router(name="dentistry")


class DentistrySearch(StatesGroup):
    query = State()


class DentistryTraining(StatesGroup):
    answer = State()


CATALOGS = {
    "service": ALL_SERVICES,
    "problem": PROBLEMS,
    "glossary": GLOSSARY,
    "script": SCRIPTS,
    "compare": COMPARE,
    "sale": SALES,
    "salesflow": SALES_FLOW,
    "template": MESSAGE_TEMPLATES,
}


def _catalog_keyboard(kind: str) -> InlineKeyboardMarkup:
    items = list(CATALOGS[kind])
    rows = [
        [InlineKeyboardButton(text=name[:60], callback_data=f"dentistry:item:{kind}:{index}")]
        for index, name in enumerate(items)
    ]
    rows.append([InlineKeyboardButton(text="⬅️ В стоматологию", callback_data="dentistry:menu")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _item_keyboard(kind: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⬅️ К списку", callback_data=f"dentistry:list:{kind}")],
        [InlineKeyboardButton(text="🦷 В меню стоматологии", callback_data="dentistry:menu")],
    ])


def _search_keyboard(items: list[tuple[str, str, int]]) -> InlineKeyboardMarkup:
    rows = []
    for kind, name, _score in items:
        index = list(CATALOGS[kind]).index(name)
        rows.append([InlineKeyboardButton(
            text=f"{_kind_icon(kind)} {name}"[:60],
            callback_data=f"dentistry:item:{kind}:{index}",
        )])
    rows.append([InlineKeyboardButton(text="🦷 В меню стоматологии", callback_data="dentistry:menu")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _kind_icon(kind: str) -> str:
    return {
        "service": "🦷", "problem": "🔎", "glossary": "📖",
        "script": "💬", "compare": "⚖️", "sale": "🛡",
        "salesflow": "🧭", "template": "✉️",
    }.get(kind, "📚")


def _template_text(name: str) -> str:
    return f"✉️ {name}\n\n{MESSAGE_TEMPLATES[name]}\n\nПеред отправкой замени {{name}} на имя пациента и проверь, что текст соответствует реальной ситуации."


@router.message(F.text == "🦷 Стоматология")
async def dentistry_menu(message: Message, state: FSMContext) -> None:
    await state.clear()
    await send_screen(
        message,
        "🦷 СТОМАТОЛОГИЯ\n\n"
        "Здесь можно простыми словами разобраться в стоматологических услугах, "
        "жалобах пациентов и терминах.\n\n"
        "Напиши своими словами, что ищешь: например «болит зуб», «пахнет изо рта», "
        "«хочу ровные зубы» или «чем коронка отличается от винира».\n\n"
        "Справочник помогает разобраться и подготовить объяснение. Диагноз и лечение "
        "определяет стоматолог после осмотра.",
        reply_markup=dentistry_menu_keyboard(),
    )


@router.callback_query(F.data == "dentistry:menu")
async def dentistry_menu_callback(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    if callback.message is not None:
        await send_screen(
            callback.message,
            "🦷 СТОМАТОЛОГИЯ\n\nВыбери раздел справочника.",
            reply_markup=dentistry_menu_keyboard(),
        )
    await callback.answer()


@router.message(F.text.in_({
    "🔎 Поиск по стоматологии", "🔎 Найти по описанию",
    "🦷 Виды лечения", "🦷 Услуги и лечение", "🔍 Симптомы и жалобы", "😟 Жалобы и симптомы",
    "📖 Термины", "📚 Термины", "💬 Объяснить пациенту", "💬 Объяснения пациентам",
    "⚖️ Сравнение методов",
    "🛡 Возражения пациентов", "🧭 Этапы общения", "🎓 Обучение менеджера",
    "✉️ Шаблоны сообщений", "❓ Вопросы пациенту",
}))
async def dentistry_section(message: Message, state: FSMContext) -> None:
    await state.clear()
    text = message.text
    await state.clear()
    if text in {"🔎 Поиск по стоматологии", "🔎 Найти по описанию"}:
        await state.set_state(DentistrySearch.query)
        await send_screen(
            message,
            "🔎 Напиши, что ищешь: например «болит зуб», «поставить зуб», "
            "«коронка», «пульпит», «запах изо рта» или «дорого».",
            reply_markup=dentistry_menu_keyboard(),
        )
        return
    sections = {
        "🦷 Виды лечения": ("service", "🦷 Виды лечения и стоматологические услуги"),
        "🦷 Услуги и лечение": ("service", "🦷 Услуги и лечение"),
        "🔍 Симптомы и жалобы": ("problem", "🔍 Симптомы и жалобы пациентов"),
        "😟 Жалобы и симптомы": ("problem", "😟 Что может беспокоить пациента"),
        "📖 Термины": ("glossary", "📖 Стоматологические термины простыми словами"),
        "📚 Термины": ("glossary", "📚 Стоматологические термины простыми словами"),
        "💬 Объяснить пациенту": ("script", "💬 Готовые объяснения услуг пациенту"),
        "💬 Объяснения пациентам": ("script", "💬 Как объяснить пациенту простыми словами"),
        "⚖️ Сравнение методов": ("compare", "⚖️ Сравнение вариантов лечения"),
        "🛡 Возражения пациентов": ("sale", "🛡 Работа с возражениями пациентов"),
        "🧭 Этапы общения": ("salesflow", "🧭 Этапы общения с пациентом"),
        "✉️ Шаблоны сообщений": ("template", "✉️ Готовые сообщения пациентам"),
    }
    if text == "🎓 Обучение менеджера":
        rows = [[InlineKeyboardButton(text=f"🎭 {name}", callback_data=f"dentistry:scenario:{i}")]
                for i, name in enumerate(TRAINING_SCENARIOS)]
        rows.extend([[InlineKeyboardButton(text=f"📝 Самопроверка · вопрос {i+1}", callback_data=f"dentistry:quiz:{i}")]
                     for i in range(len(QUIZ))])
        rows.append([InlineKeyboardButton(text="⬅️ В стоматологию", callback_data="dentistry:menu")])
        await send_screen(message, "🎓 Обучение менеджера\n\nВыбери ситуацию для тренировки или проверь знания коротким тестом.", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))
        return
    if text == "❓ Вопросы пациенту":
        body = "❓ Вопросы для выявления потребности\n\n" + "\n".join(f"• {question}" for question in QUESTIONS)
        await send_screen(message, body, reply_markup=dentistry_menu_keyboard())
        return
    kind, title = sections[text]
    await send_screen(message, title + "\n\nВыбери материал:", reply_markup=_catalog_keyboard(kind))


@router.callback_query(F.data.startswith("dentistry:list:"))
async def dentistry_list_callback(callback: CallbackQuery, state: FSMContext) -> None:
    kind = callback.data.rsplit(":", 1)[-1]
    if kind not in CATALOGS:
        await callback.answer("Раздел не найден.", show_alert=True)
        return
    await state.clear()
    if callback.message is not None:
        await send_screen(callback.message, f"{_kind_icon(kind)} Выбери материал:", reply_markup=_catalog_keyboard(kind))
    await callback.answer()


@router.callback_query(F.data.startswith("dentistry:item:"))
async def dentistry_item_callback(callback: CallbackQuery, state: FSMContext) -> None:
    parts = callback.data.split(":")
    if len(parts) != 4:
        await callback.answer("Материал не найден.", show_alert=True)
        return
    _, _, kind, raw_index = parts
    if kind not in CATALOGS:
        await callback.answer("Раздел не найден.", show_alert=True)
        return
    names = list(CATALOGS[kind])
    try:
        name = names[int(raw_index)]
    except (ValueError, IndexError):
        await callback.answer("Материал не найден.", show_alert=True)
        return
    await state.clear()
    body = _template_text(name) if kind == "template" else dental_item_text(kind, name)
    if callback.message is not None:
        await send_screen(callback.message, body, reply_markup=_item_keyboard(kind))
    await callback.answer()


@router.message(F.text == "🧑‍💼 Помощь менеджеру")
async def dentistry_manager_tools(message: Message, state: FSMContext) -> None:
    await state.clear()
    await send_screen(
        message,
        "🧑‍💼 ПОМОЩЬ МЕНЕДЖЕРУ\n\n"
        "Здесь собраны подсказки для общения с пациентами: сравнение вариантов, "
        "ответы на сомнения, готовые сообщения и тренировка диалогов.",
        reply_markup=dentistry_tools_keyboard(),
    )


@router.message(F.text == "⬅️ К стоматологии")
async def back_to_dentistry(message: Message, state: FSMContext) -> None:
    await state.clear()
    await send_screen(
        message,
        "🦷 СТОМАТОЛОГИЯ\n\nВыбери, что хочешь узнать, или найди материал обычными словами.",
        reply_markup=dentistry_menu_keyboard(),
    )


@router.message(DentistrySearch.query)
async def dentistry_search_handler(message: Message, state: FSMContext) -> None:
    query = (message.text or "").strip()
    if len(query) < 2:
        await send_screen(message, "Напиши хотя бы два символа, например «имплантация» или «кровоточат дёсны».", reply_markup=dentistry_menu_keyboard())
        return
    results = search_dental_knowledge(query, limit=8)
    await state.clear()
    if not results:
        await send_screen(
            message,
            f"По запросу «{query[:80]}» ничего не нашёл. Попробуй другое описание или открой нужный раздел вручную.",
            reply_markup=dentistry_menu_keyboard(),
        )
        return
    lines = [f"🔎 Результаты поиска: «{query[:80]}»", "", "Нажми на подходящий материал:"]
    await send_screen(message, "\n".join(lines), reply_markup=_search_keyboard(results))


@router.callback_query(F.data.startswith("dentistry:scenario:"))
async def dentistry_scenario_callback(callback: CallbackQuery, state: FSMContext) -> None:
    try:
        index = int(callback.data.rsplit(":", 1)[-1])
        name = list(TRAINING_SCENARIOS)[index]
        scenario = TRAINING_SCENARIOS[name]
    except (ValueError, IndexError):
        await callback.answer("Сценарий не найден.", show_alert=True)
        return
    await state.clear()
    await state.update_data(scenario=name)
    await state.set_state(DentistryTraining.answer)
    if callback.message is not None:
        await send_screen(
            callback.message,
            f"🎭 Тренировка: {name}\n\n{scenario['prompt']}\n\n"
            "Напиши свой вариант ответа пациенту. После этого покажу, что получилось и на что обратить внимание.",
            reply_markup=dentistry_menu_keyboard(),
        )
    await callback.answer()


@router.message(DentistryTraining.answer)
async def dentistry_training_answer(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    name = data.get("scenario")
    scenario = TRAINING_SCENARIOS.get(name)
    answer = (message.text or "").strip().lower().replace("ё", "е")
    if scenario is None:
        await state.clear()
        await send_screen(message, "Тренировка завершилась. Открой обучение заново.", reply_markup=dentistry_menu_keyboard())
        return
    matched = [word for word in scenario["keywords"] if word in answer]
    missing = [word for word in scenario["keywords"] if word not in answer]
    await state.clear()
    score = round(len(matched) / max(len(scenario["keywords"]), 1) * 100)
    await send_screen(
        message,
        f"📝 Разбор ответа: {name}\n\n"
        f"Ориентировочная полнота по ключевым элементам: {score}% "
        f"({len(matched)} из {len(scenario['keywords'])}).\n\n"
        f"Что уже прозвучало: {', '.join(matched) if matched else 'пока не обнаружено'}.\n"
        f"Что можно добавить: {', '.join(missing) if missing else 'ключевые элементы присутствуют'}.\n\n"
        f"💡 Подсказка: {scenario['tip']}\n\n"
        "Оценка автоматическая и приблизительная: она проверяет отдельные слова, а не клиническую правильность или качество общения.",
        reply_markup=dentistry_menu_keyboard(),
    )


@router.callback_query(F.data.startswith("dentistry:quiz:"))
async def dentistry_quiz_callback(callback: CallbackQuery, state: FSMContext) -> None:
    try:
        index = int(callback.data.rsplit(":", 1)[-1])
        question, options, _correct, _explanation = QUIZ[index]
    except (ValueError, IndexError):
        await callback.answer("Вопрос не найден.", show_alert=True)
        return
    rows = [[InlineKeyboardButton(text=option, callback_data=f"dentistry:quizans:{index}:{i}")]
            for i, option in enumerate(options)]
    rows.append([InlineKeyboardButton(text="⬅️ К обучению", callback_data="dentistry:training")])
    if callback.message is not None:
        await send_screen(callback.message, f"📝 {question}", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))
    await callback.answer()


@router.callback_query(F.data == "dentistry:training")
async def dentistry_training_menu_callback(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    rows = [[InlineKeyboardButton(text=f"🎭 {name}", callback_data=f"dentistry:scenario:{i}")]
            for i, name in enumerate(TRAINING_SCENARIOS)]
    rows.extend([[InlineKeyboardButton(text=f"📝 Самопроверка · вопрос {i+1}", callback_data=f"dentistry:quiz:{i}")]
                 for i in range(len(QUIZ))])
    rows.append([InlineKeyboardButton(text="⬅️ В стоматологию", callback_data="dentistry:menu")])
    if callback.message is not None:
        await send_screen(callback.message, "🎓 Обучение менеджера\n\nВыбери ситуацию или вопрос для самопроверки.", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))
    await callback.answer()


@router.callback_query(F.data.startswith("dentistry:quizans:"))
async def dentistry_quiz_answer_callback(callback: CallbackQuery, state: FSMContext) -> None:
    parts = callback.data.split(":")
    try:
        index, answer_index = int(parts[-2]), int(parts[-1])
        _question, options, correct, explanation = QUIZ[index]
    except (ValueError, IndexError):
        await callback.answer("Ответ не найден.", show_alert=True)
        return
    result = "✅ Верно!" if answer_index == correct else f"Не совсем. Правильный ответ: {options[correct]}."
    if callback.message is not None:
        await send_screen(callback.message, f"{result}\n\n{explanation}", reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="⬅️ К обучению", callback_data="dentistry:training")],
            [InlineKeyboardButton(text="🦷 В меню стоматологии", callback_data="dentistry:menu")],
        ]))
    await callback.answer()


@router.message(F.text == "⬅️ Главное меню")
async def dentistry_back_main(message: Message, state: FSMContext) -> None:
    await state.clear()
    await send_screen(message, "Главное меню SalesPilot", reply_markup=main_menu_keyboard())
