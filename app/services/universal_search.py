from __future__ import annotations

import difflib
import re

from app.services.dental_knowledge import (
    ALL_SERVICES, COMPARE, GLOSSARY, GLOSSARY_PATIENT, MESSAGE_TEMPLATES,
    PROBLEMS, QUESTIONS, QUIZ, SALES, SALES_FLOW, SCRIPTS,
    TRAINING_SCENARIOS, dental_item_text, search_dental_knowledge,
)
from app.services.sales_playbook import DETAILS, OBJECTIONS, INDUSTRY_SCENARIOS


QUERY_ALIASES = {
    "клиент думает": "я подумаю сомневаюсь нужно время обдумать",
    "не отвечает": "молчит пропал не выходит на связь повторный контакт",
    "клиент пропал": "не отвечает молчит реактивация повторный контакт",
    "боюсь боли": "страх боли анестезия тревога",
    "дорого": "цена стоимость бюджет дорого",
}


def _normalize(value: str) -> str:
    return re.sub(r"\s+", " ", str(value).lower().replace("ё", "е")).strip()


STOP_WORDS = {
    "и", "а", "но", "в", "во", "на", "по", "с", "со", "у", "за", "для",
    "что", "как", "это", "мне", "ли", "же", "бы", "к", "из", "от", "до",
    "про", "под", "над", "при", "или", "чем", "где", "когда", "почему",
    "объяснить", "расскажи", "покажи", "найди", "нужно", "хочу",
}


def _tokens(value: str) -> list[str]:
    return [
        word for word in re.findall(r"[а-яa-z0-9]+", _normalize(value))
        if len(word) > 2 and word not in STOP_WORDS
    ]


def _similarity(left: str, right: str) -> float:
    return difflib.SequenceMatcher(None, left, right).ratio()


def rank_text(query: str, title: str, content: str = "") -> int:
    """Return a typo-tolerant relevance score for one searchable record."""
    q = _normalize(query)
    title_n = _normalize(title)
    haystack = _normalize(title + " " + content)
    q_tokens = _tokens(q)
    h_tokens = set(_tokens(haystack))
    title_tokens = set(_tokens(title_n))
    if not q_tokens:
        return 0
    score = 20 if q in haystack else 0
    for word in q_tokens:
        if word in title_tokens:
            score += 12
            continue
        if word in h_tokens:
            score += 6
            continue
        title_match = max(
            (_similarity(word, item) for item in title_tokens if abs(len(item) - len(word)) <= 2),
            default=0,
        )
        best = max((_similarity(word, item) for item in h_tokens if abs(len(item) - len(word)) <= 2), default=0)
        if title_match >= 0.78:
            score += 14
        elif best >= 0.78:
            score += 5
        elif any(item.startswith(word[:4]) or word.startswith(item[:4]) for item in h_tokens if len(item) >= 4):
            score += 3
    return score


def _flatten(value) -> str:
    if isinstance(value, dict):
        return " ".join(f"{_flatten(k)} {_flatten(v)}" for k, v in value.items())
    if isinstance(value, (tuple, list, set)):
        return " ".join(_flatten(item) for item in value)
    return str(value)


def _documents() -> list[dict[str, str]]:
    docs: list[dict[str, str]] = []
    dental_groups = (
        ("service", ALL_SERVICES), ("problem", PROBLEMS), ("glossary", GLOSSARY),
        ("script", SCRIPTS), ("compare", COMPARE), ("sale", SALES),
        ("salesflow", SALES_FLOW), ("template", MESSAGE_TEMPLATES),
    )
    for kind, catalog in dental_groups:
        for name, value in catalog.items():
            if kind == "glossary":
                patient_text = GLOSSARY_PATIENT.get(name, str(value))
                body = f"📖 {name}\n\nТочное значение: {value}\n\nПростыми словами: {patient_text}"
                searchable = f"{value} {patient_text}"
            else:
                body = dental_item_text(kind, name) if kind != "template" else str(value)
                searchable = _flatten(value)
            docs.append({
                "kind": "dental",
                "title": name,
                "body": body,
                "search": searchable,
                "category": kind,
            })
    for key, item in OBJECTIONS.items():
        details = DETAILS.get(key, {})
        body = (
            f"🛡 {item.get('title', key)}\n\n"
            f"Как понять причину: {details.get('diagnosis', '')}\n\n"
            f"Ответ: {item.get('response', '')}\n\n"
            f"Пример фразы: {details.get('script', '')}\n\n"
            f"Уточняющий вопрос: {item.get('question', '')}\n\n"
            f"Следующий шаг: {item.get('next_step', '')}\n\n"
            f"Что зафиксировать в CRM: {details.get('crm_action', '')}\n\n"
            f"Чего избегать: {item.get('avoid', '')}"
        )
        docs.append({"kind": "sales", "title": item.get("title", key), "body": body,
                     "search": _flatten(item) + " " + _flatten(details), "category": "objection"})
    for industry, pack in INDUSTRY_SCENARIOS.items():
        for scenario in pack["items"]:
            body = (
                f"🏭 {pack['title']} · {scenario['title']}\n\n"
                f"Как понять ситуацию: {scenario['diagnosis']}\n\n"
                f"Ответ: {scenario['response']}\n\n"
                f"Уточняющий вопрос: {scenario['question']}\n\n"
                f"Следующий шаг: {scenario['next_step']}\n\n"
                f"Что записать в CRM: {scenario['crm_action']}\n\n"
                f"Чего избегать: {scenario['avoid']}"
            )
            docs.append({
                "kind": "sales",
                "title": f"{pack['title']}: {scenario['title']}",
                "body": body,
                "search": _flatten((industry, pack["title"], scenario)),
                "category": "industry_scenario",
            })
    for title, scenario in TRAINING_SCENARIOS.items():
        body = (
            f"🎓 Тренировка менеджера · {title}\n\n"
            f"Ситуация: {scenario['prompt']}\n\n"
            f"Ключевые элементы ответа: {', '.join(scenario['keywords'])}\n\n"
            f"Подсказка: {scenario['tip']}"
        )
        docs.append({"kind": "dental", "title": f"Тренировка · {title}", "body": body,
                     "search": _flatten(scenario), "category": "training"})
    for index, (question, options, correct, explanation) in enumerate(QUIZ, start=1):
        body = (
            f"📝 Самопроверка · вопрос {index}\n\n{question}\n\n"
            f"Варианты: {', '.join(options)}\n\n"
            f"Правильный ответ: {options[correct]}\n\n{explanation}"
        )
        docs.append({"kind": "dental", "title": question, "body": body,
                     "search": _flatten((question, options, explanation)), "category": "quiz"})
    docs.append({
        "kind": "dental",
        "title": "Вопросы для выявления потребности",
        "body": "❓ Вопросы, которые менеджер может задать пациенту\n\n" + "\n".join(QUESTIONS),
        "search": _flatten(QUESTIONS),
        "category": "questions",
    })
    docs.append({
        "kind": "sales",
        "title": "Клиент не отвечает",
        "body": (
            "📞 Повторный контакт с клиентом\n\n"
            "Не отправляй серию одинаковых сообщений и не дави. Проверь историю контактов и договорённости. "
            "Напиши коротко, напомни контекст обращения и задай один простой вопрос. "
            "Если клиент не отвечает повторно, согласуй разумный интервал следующего контакта "
            "или корректно закрой коммуникацию, если он попросил больше не писать.\n\n"
            "Пример: «Здравствуйте! Возвращаюсь к нашему разговору о [тема]. "
            "Подскажите, вопрос ещё актуален или лучше связаться позже?»\n\n"
            "В CRM зафиксируй дату, канал, результат и следующий шаг."
        ),
        "search": "не отвечает молчит пропал не выходит на связь повторный звонок сообщение реактивация",
        "category": "followup",
    })
    # Import lazily to keep the service layer independent during application startup.
    from app.bot.handlers.menus import TECHNIQUES
    for title, (description, steps, example, caution) in TECHNIQUES.items():
        body = "\n".join([description, *[f"{a}: {b}" for a, b in steps], example, caution])
        docs.append({"kind": "sales", "title": title, "body": body,
                     "search": body, "category": "technique"})
    return docs


def search_knowledge(query: str, limit: int = 8) -> list[dict[str, str | int]]:
    """Offline typo-tolerant search across built-in reference material."""
    query = _normalize(query)
    if len(query) < 2:
        return []
    ranked = []
    variants = [query]
    for phrase, aliases in QUERY_ALIASES.items():
        if phrase in query:
            variants.append(aliases)
    # Dental-specific aliases expand short, symptom-based and colloquial queries.
    dental_matches = search_dental_knowledge(query, limit=30)
    dental_rank = {(kind, name): score for kind, name, score in dental_matches}
    for doc in _documents():
        score = max(rank_text(variant, doc["title"], doc["search"]) for variant in variants)
        if doc.get("category") == "industry_scenario":
            title_matches = set(_tokens(query)) & set(_tokens(doc["title"]))
            score += 8 * len(title_matches)
        if doc["kind"] == "dental":
            score = max(score, dental_rank.get((doc["category"], doc["title"]), 0) * 2)
        if score:
            ranked.append((score, doc))
    ranked.sort(key=lambda pair: (-pair[0], pair[1]["kind"], pair[1]["title"]))
    return [{**doc, "score": score} for score, doc in ranked[:limit]]
