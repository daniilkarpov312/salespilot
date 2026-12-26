from __future__ import annotations

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from app.bot.keyboards.main import main_menu_keyboard
from app.bot.ui import send_screen
from app.database.session import SessionFactory
from app.services.templates import list_templates
from app.services.universal_search import search_knowledge

router = Router(name="universal_search")


class UniversalSearchForm(StatesGroup):
    query = State()
    results = State()


def _results_keyboard(items: list[dict]) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(
            text=f"{'🦷' if item['kind'] == 'dental' else '🎯'} {item['title']}"[:60],
            callback_data=f"universal_search:item:{index}",
        )]
        for index, item in enumerate(items)
    ]
    rows.append([InlineKeyboardButton(text="🔎 Новый поиск", callback_data="universal_search:new")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _detail_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⬅️ К результатам", callback_data="universal_search:results")],
        [InlineKeyboardButton(text="🔎 Новый поиск", callback_data="universal_search:new")],
    ])


@router.message(F.text == "🔎 Умный поиск")
async def universal_search_start(message: Message, state: FSMContext) -> None:
    await state.set_state(UniversalSearchForm.query)
    await send_screen(
        message,
        "🔎 УМНЫЙ ПОИСК\n\n"
        "Напиши вопрос или тему обычными словами. Поиск понимает опечатки, синонимы и формулировки.\n\n"
        "Например: «имплантацыя», «болит зуб», «клиент думает», «дорого», «как объяснить коронку».",
        reply_markup=main_menu_keyboard(),
    )


@router.message(UniversalSearchForm.query)
async def universal_search_query(message: Message, state: FSMContext) -> None:
    if message.from_user is None:
        return
    query = (message.text or "").strip()
    if len(query) < 2:
        await send_screen(message, "Напиши хотя бы два символа. Например: «имплантация» или «дорого».", reply_markup=main_menu_keyboard())
        return
    results = search_knowledge(query, limit=8)
    # Include organization templates only through the existing permission-scoped service.
    async with SessionFactory() as session:
        templates = await list_templates(session, message.from_user.id)
    import difflib
    normalized = query.lower().replace("ё", "е")
    for template in templates:
        haystack = f"{template.title} {template.body}".lower().replace("ё", "е")
        words = [word for word in normalized.split() if len(word) > 2]
        score = 20 if normalized in haystack else 0
        for word in words:
            if word in haystack:
                score += 8
            elif any(difflib.SequenceMatcher(None, word, candidate).ratio() >= 0.8
                     for candidate in haystack.split() if abs(len(candidate) - len(word)) <= 2):
                score += 5
        if score:
            results.append({
                "kind": "template",
                "title": template.title,
                "body": template.body,
                "score": score,
                "template_id": str(template.id),
            })
    results.sort(key=lambda item: int(item.get("score", 0)), reverse=True)
    results = results[:8]
    await state.update_data(search_query=query, search_results=results)
    await state.set_state(UniversalSearchForm.results)
    if not results:
        await send_screen(
            message,
            f"По запросу «{query[:80]}» ничего подходящего не нашёл. Попробуй другую формулировку или короче.",
            reply_markup=main_menu_keyboard(),
        )
        return
    await send_screen(
        message,
        f"🔎 Результаты по запросу «{query[:80]}»\n\n"
        "Нашёл подходящие материалы. Выбери нужный:",
        reply_markup=_results_keyboard(results),
    )


@router.callback_query(F.data.startswith("universal_search:item:"))
async def universal_search_item(callback: CallbackQuery, state: FSMContext) -> None:
    try:
        index = int(callback.data.rsplit(":", 1)[-1])
        data = await state.get_data()
        items = data.get("search_results", [])
        item = items[index]
    except (ValueError, IndexError, TypeError):
        await callback.answer("Результат устарел. Выполни поиск ещё раз.", show_alert=True)
        return
    body = str(item.get("body", "Материал не найден."))
    if callback.message is not None:
        await send_screen(callback.message, body[:3900], reply_markup=_detail_keyboard())
    await callback.answer()


@router.callback_query(F.data == "universal_search:results")
async def universal_search_back_results(callback: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    items = data.get("search_results", [])
    query = data.get("search_query", "")
    if not items:
        await state.set_state(UniversalSearchForm.query)
        text = "🔎 Напиши запрос для поиска."
        markup = main_menu_keyboard()
    else:
        await state.set_state(UniversalSearchForm.results)
        text = f"🔎 Результаты по запросу «{str(query)[:80]}»"
        markup = _results_keyboard(items)
    if callback.message is not None:
        await send_screen(callback.message, text, reply_markup=markup)
    await callback.answer()


@router.callback_query(F.data == "universal_search:new")
async def universal_search_new(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(UniversalSearchForm.query)
    if callback.message is not None:
        await send_screen(
            callback.message,
            "🔎 Напиши новый запрос обычными словами. Опечатки допускаются.",
            reply_markup=main_menu_keyboard(),
        )
    await callback.answer()
