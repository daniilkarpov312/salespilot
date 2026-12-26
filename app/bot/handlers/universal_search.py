from __future__ import annotations

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.filters import StateFilter
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from app.bot.keyboards.main import main_menu_keyboard
from app.bot.ui import send_screen
from app.database.session import SessionFactory
from app.services.clients import list_clients
from app.services.deals import list_deals
from app.services.tasks import list_tasks
from app.services.templates import list_templates
from app.services.universal_search import rank_text, search_knowledge

router = Router(name="universal_search")


class UniversalSearchForm(StatesGroup):
    query = State()
    results = State()


def _kind_icon(kind: str) -> str:
    return {
        "dental": "🦷", "sales": "🎯", "template": "✉️",
        "client": "👤", "deal": "💼", "task": "📅",
    }.get(kind, "🔎")


def _category_label(item: dict) -> str:
    category = item.get("category", "")
    kind = item.get("kind", "")
    if kind == "client":
        return "👤 КЛИЕНТЫ"
    if kind == "deal":
        return "💼 СДЕЛКИ"
    if kind == "task":
        return "📅 ЗАДАЧИ"
    if kind == "template":
        return "✉️ ШАБЛОНЫ"
    return {
        "service": "🦷 УСЛУГИ И ЛЕЧЕНИЕ",
        "problem": "🔎 ОПИСАНИЯ И ЖАЛОБЫ",
        "glossary": "📖 ТЕРМИНЫ",
        "compare": "⚖️ СРАВНЕНИЕ МЕТОДОВ",
        "script": "💬 ОБЪЯСНЕНИЯ ПАЦИЕНТУ",
        "sale": "🛡 ВОЗРАЖЕНИЯ",
        "salesflow": "🧭 ЭТАПЫ ОБЩЕНИЯ",
        "template": "✉️ ШАБЛОНЫ",
        "objection": "🛡 ВОЗРАЖЕНИЯ",
        "training": "🎓 ОБУЧЕНИЕ",
        "quiz": "📝 САМОПРОВЕРКА",
        "questions": "❓ ВОПРОСЫ ПАЦИЕНТУ",
        "followup": "📞 ПОВТОРНЫЙ КОНТАКТ",
        "technique": "🎯 ТЕХНИКИ ПРОДАЖ",
    }.get(category, "📚 ДРУГИЕ МАТЕРИАЛЫ")


def _results_text(query: str, items: list[dict]) -> str:
    groups: dict[str, list[str]] = {}
    for item in items:
        label = _category_label(item)
        groups.setdefault(label, []).append(str(item["title"]))
    lines = [f"🔎 РЕЗУЛЬТАТЫ ПО ЗАПРОСУ «{query[:80]}»", "",
             "Разложил найденное по темам:"]
    for label, titles in groups.items():
        lines.extend(["", label])
        lines.extend(f"• {title}" for title in titles[:5])
    lines.extend(["", "Нажми кнопку нужного материала ниже."])
    return "\\n".join(lines)


def _results_keyboard(items: list[dict]) -> InlineKeyboardMarkup:
    rows = []
    previous_group = None
    for index, item in enumerate(items):
        group = _category_label(item)
        if group != previous_group:
            rows.append([InlineKeyboardButton(text=group, callback_data="universal_search:noop")])
            previous_group = group
        rows.append([InlineKeyboardButton(
            text=f"{_kind_icon(item['kind'])} {item['title']}"[:60],
            callback_data=f"universal_search:item:{index}",
        )])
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
@router.message(UniversalSearchForm.results)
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
        clients = await list_clients(session, message.from_user.id, limit=100)
        deals = await list_deals(session, message.from_user.id, limit=100)
        tasks = await list_tasks(session, message.from_user.id, limit=100)

    for template in templates:
        score = rank_text(query, template.title, template.body)
        if score:
            results.append({
                "kind": "template", "category": "template",
                "title": template.title,
                "body": template.body,
                "score": score,
                "template_id": str(template.id),
            })

    # These service functions enforce the active workspace and own/all visibility
    # permissions before any CRM record is considered by the global search.
    for client in clients:
        searchable = " ".join(str(value or "") for value in (
            client.name, client.phone, client.email, client.company_name,
            getattr(client, "contact_name", None), getattr(client, "tax_id", None),
            getattr(client, "industry", None), getattr(client, "source", None),
            getattr(client, "city", None), getattr(client, "comment", None),
            getattr(client, "status", None),
        ))
        score = rank_text(query, client.name, searchable)
        if score:
            details = [
                f"Тип: {'Компания' if client.client_type == 'company' else 'Частное лицо'}",
                f"Статус: {client.status}",
            ]
            if client.company_name:
                details.append(f"Компания: {client.company_name}")
            if client.contact_name:
                details.append(f"Контактное лицо: {client.contact_name}")
            if client.phone:
                details.append(f"Телефон: {client.phone}")
            if client.email:
                details.append(f"Email: {client.email}")
            if client.city:
                details.append(f"Город: {client.city}")
            if client.comment:
                details.append(f"Комментарий: {client.comment}")
            results.append({
                "kind": "client", "category": "client", "title": client.name,
                "body": f"👤 Карточка клиента · #{client.id}\n\n" + "\n".join(details),
                "score": score,
            })

    for deal in deals:
        searchable = f"{deal.title} {deal.stage} {deal.lost_reason or ''} {deal.client_id}"
        score = rank_text(query, deal.title, searchable)
        if score:
            results.append({
                "kind": "deal", "category": "deal", "title": deal.title,
                "body": (
                    f"💼 Сделка · #{deal.id}\n\nЭтап: {deal.stage}\n"
                    f"Сумма: {deal.amount_minor / 100:.2f} {deal.currency}\n"
                    f"ID клиента: #{deal.client_id}"
                    + (f"\nПричина проигрыша: {deal.lost_reason}" if deal.lost_reason else "")
                ),
                "score": score,
            })

    for task in tasks:
        searchable = f"{task.title} {task.status} {task.client_id or ''} {task.due_at or ''}"
        score = rank_text(query, task.title, searchable)
        if score:
            results.append({
                "kind": "task", "category": "task", "title": task.title,
                "body": (
                    f"📅 Задача · #{task.id}\n\nСтатус: {task.status}\n"
                    f"Срок: {task.due_at or 'не установлен'}"
                    + (f"\nID клиента: #{task.client_id}" if task.client_id else "")
                ),
                "score": score,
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
        text = _results_text(str(query), items)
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


@router.callback_query(F.data == "universal_search:noop")
async def universal_search_noop(callback: CallbackQuery) -> None:
    await callback.answer()


@router.message(StateFilter(None), F.text, ~F.text.startswith("/"))
async def universal_search_any_text(message: Message, state: FSMContext) -> None:
    text = (message.text or "").strip()
    if len(text) >= 2:
        await universal_search_query(message, state)
