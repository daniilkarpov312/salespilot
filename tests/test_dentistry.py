from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.services.dental_knowledge import (
    COMPARE, CONDITION_GUIDE, GLOSSARY, MESSAGE_TEMPLATES, PROBLEMS,
    SALES, SALES_FLOW, SCRIPTS, SERVICES, TRAINING_SCENARIOS,
    dental_item_text, search_dental_knowledge,
)


def test_dental_knowledge_migration_contains_full_core_catalogs():
    assert len(SERVICES) >= 20
    assert len(PROBLEMS) >= 15
    assert len(GLOSSARY) >= 10
    assert len(COMPARE) >= 4
    assert len(SALES) >= 5
    assert len(SALES_FLOW) >= 5
    assert len(SCRIPTS) >= 5
    assert len(MESSAGE_TEMPLATES) >= 5
    assert len(TRAINING_SCENARIOS) >= 4
    assert len(CONDITION_GUIDE) >= 8


def test_dental_service_card_is_detailed_and_has_clinical_boundary():
    text = dental_item_text("service", "Имплантация")
    assert "Что это" in text
    assert "Как проходит" in text
    assert "Частые опасения" in text
    assert "Как объяснить пациенту простыми словами" in text
    assert "Что спросить" in text
    assert "план лечения определяет врач" in text
    assert "цены в справочнике не приводятся" in text.lower()


def test_dental_symptom_card_explains_patient_language_without_diagnosing():
    text = dental_item_text("problem", "Болит зуб")
    assert "Возможные причины" in text
    assert "Что уточнить у пациента" in text
    assert "Как объяснить простыми словами" in text
    assert "нельзя надёжно поставить диагноз" in text


def test_dental_glossary_and_comparisons_are_searchable():
    glossary = dental_item_text("glossary", "Абатмент")
    compare = dental_item_text("compare", "Имплант или мост")
    assert "Соединительный элемент" in glossary
    assert "Простыми словами:" in glossary
    assert "Решение принимает врач" in compare
    assert search_dental_knowledge("абатмент")[0][0:2] == ("glossary", "Абатмент")


@pytest.mark.parametrize(
    ("query", "expected_kind", "expected_name"),
    [
        ("болит зуб", "problem", "Болит зуб"),
        ("хочу поставить зуб", "service", "Имплантация"),
        ("запах изо рта", "problem", "Неприятный запах изо рта"),
        ("кровоточат десны", "problem", "Кровоточат дёсны"),
        ("дорого в другой клинике дешевле", "sale", "Дорого"),
    ],
)
def test_dental_search_understands_patient_phrases(query, expected_kind, expected_name):
    results = search_dental_knowledge(query)
    assert results
    assert (expected_kind, expected_name) in [(kind, name) for kind, name, _ in results]


@pytest.mark.asyncio
async def test_dentistry_main_button_opens_dedicated_section(monkeypatch):
    from app.bot.handlers import dentistry

    message = SimpleNamespace(text="🦷 Стоматология")
    state = SimpleNamespace(clear=AsyncMock())
    send = AsyncMock()
    monkeypatch.setattr(dentistry, "send_photo_screen", send)

    await dentistry.dentistry_menu(message, state)

    state.clear.assert_awaited_once()
    send.assert_awaited_once()
    assert "СТОМАТОЛОГИЯ" in send.await_args.args[1]
    assert "commons.wikimedia.org" in send.await_args.kwargs["photo"]
    assert "Лицензия:" in send.await_args.kwargs["caption"]
    labels = [
        button.text
        for row in send.await_args.kwargs["reply_markup"].keyboard
        for button in row
    ]
    assert "🔎 Найти по описанию" in labels
    assert "😟 Жалобы и симптомы" in labels
    assert "🦷 Услуги и лечение" in labels
    assert "💬 Объяснения пациентам" in labels
    assert "📚 Термины" in labels
    assert "🧑‍💼 Помощь менеджеру" in labels


@pytest.mark.asyncio
async def test_dentistry_search_handler_returns_relevant_clickable_results(monkeypatch):
    from app.bot.handlers import dentistry

    message = SimpleNamespace(text="болит зуб")
    state = SimpleNamespace(clear=AsyncMock())
    send = AsyncMock()
    monkeypatch.setattr(dentistry, "send_screen", send)

    await dentistry.dentistry_search_handler(message, state)

    state.clear.assert_awaited_once()
    markup = send.await_args.kwargs["reply_markup"]
    callbacks = [
        button.callback_data
        for row in markup.inline_keyboard
        for button in row
    ]
    assert any(value.startswith("dentistry:item:problem:") for value in callbacks)



@pytest.mark.asyncio
async def test_everyday_symptom_button_opens_symptom_catalog(monkeypatch):
    from app.bot.handlers import dentistry

    message = SimpleNamespace(text="😟 Жалобы и симптомы")
    state = SimpleNamespace(clear=AsyncMock())
    send = AsyncMock()
    monkeypatch.setattr(dentistry, "send_screen", send)

    await dentistry.dentistry_section(message, state)

    state.clear.assert_awaited_once()
    assert "Что может беспокоить пациента" in send.await_args.args[1]
    callbacks = [
        button.callback_data
        for row in send.await_args.kwargs["reply_markup"].inline_keyboard
        for button in row
    ]
    assert callbacks
    assert all(value.startswith("dentistry:item:problem:") or value == "dentistry:menu" for value in callbacks)


@pytest.mark.asyncio
async def test_manager_tools_have_clear_return_to_dentistry(monkeypatch):
    from app.bot.handlers import dentistry

    message = SimpleNamespace(text="🧑‍💼 Помощь менеджеру")
    state = SimpleNamespace(clear=AsyncMock())
    send = AsyncMock()
    monkeypatch.setattr(dentistry, "send_screen", send)

    await dentistry.dentistry_manager_tools(message, state)

    state.clear.assert_awaited_once()
    labels = [
        button.text
        for row in send.await_args.kwargs["reply_markup"].keyboard
        for button in row
    ]
    assert "⚖️ Сравнение методов" in labels
    assert "🎓 Обучение менеджера" in labels
    assert "⬅️ К стоматологии" in labels
    assert "photo" not in send.await_args.kwargs


def test_dental_visuals_choose_relevant_illustrations_and_include_credits():
    from app.bot.handlers.dentistry import _dental_visual

    implant_url, implant_caption = _dental_visual("service", "Имплантация")
    caries_url, caries_caption = _dental_visual("service", "Лечение кариеса")
    term_url, term_caption = _dental_visual("glossary", "Эмаль")

    assert "Single%20tooth%20replacement.jpg" in implant_url
    assert "Dental%20Caries%20.jpg" in caries_url
    assert "Tooth%20Smile.jpg" in term_url
    assert "Coronation Dental Specialty Group" in implant_caption
    assert "Ickyvickywiki" in caries_caption
    assert "Источник:" in term_caption


@pytest.mark.asyncio
async def test_dentistry_item_sends_image_with_full_knowledge_card(monkeypatch):
    from app.bot.handlers import dentistry

    callback = SimpleNamespace(
        data=f"dentistry:item:service:{list(dentistry.CATALOGS['service']).index('Имплантация')}",
        message=SimpleNamespace(),
        answer=AsyncMock(),
    )
    state = SimpleNamespace(clear=AsyncMock())
    send = AsyncMock()
    monkeypatch.setattr(dentistry, "send_photo_screen", send)

    await dentistry.dentistry_item_callback(callback, state)

    state.clear.assert_awaited_once()
    send.assert_awaited_once()
    assert "Что это" in send.await_args.args[1]
    assert "Single%20tooth%20replacement.jpg" in send.await_args.kwargs["photo"]
    assert "Назад" in str(send.await_args.kwargs["reply_markup"])
    callback.answer.assert_awaited_once()


def test_service_detail_sections_are_separated_for_inline_buttons():
    from app.bot.handlers.dentistry import _service_detail_text, _item_keyboard

    name = "Имплантация"
    assert "Как проходит" in _service_detail_text(name, "how")
    assert "Как объяснить пациенту" in _service_detail_text(name, "patient")
    assert "показания" in _service_detail_text(name, "indications").lower()
    assert "Противопоказания и ограничения" in _service_detail_text(name, "contra")
    labels = [
        button.text
        for row in _item_keyboard("service", list(__import__(
            "app.bot.handlers.dentistry", fromlist=["ALL_SERVICES"]
        ).ALL_SERVICES).index(name)).inline_keyboard
        for button in row
    ]
    assert "🧭 Как проходит" in labels
    assert "💬 Объяснить пациенту" in labels
    assert "✅ Показания" in labels
    assert "⚠️ Противопоказания и ограничения" in labels


def test_complex_dental_services_have_ordered_educational_stage_images():
    from app.bot.handlers.dentistry import _service_stage_visuals

    stages = _service_stage_visuals("Имплантация")
    assert len(stages) == 3
    assert "Этап 1" in stages[0][1]
    assert "Этап 2" in stages[1][1]
    assert "Этап 3" in stages[2][1]
    assert all("commons.wikimedia.org" in photo for photo, _caption in stages)


def test_implant_sinus_lift_and_bone_graft_use_distinct_visual_assets():
    from app.bot.handlers.dentistry import _dental_visual, _service_stage_visuals

    implant, _ = _dental_visual("service", "Имплантация")
    sinus, _ = _dental_visual("service", "Синус-лифтинг")
    bone, _ = _dental_visual("service", "Костная пластика / НКР")

    assert len({implant, sinus, bone}) == 3
    assert "Single%20tooth%20replacement.jpg" in implant
    assert "Sinus%20lift.jpg" in sinus
    assert "Blausen%200096%20BoneGraft.png" in bone

    sinus_stages = _service_stage_visuals("Синус-лифтинг")
    assert len(sinus_stages) == 3
    assert len({photo for photo, _caption in sinus_stages}) == 3


def test_all_clinical_catalog_items_have_topic_specific_images():
    from app.bot.handlers.dentistry import CATALOGS, DENTAL_IMAGE_BY_ITEM

    for kind in ("service", "problem", "glossary", "compare", "script"):
        missing = [name for name in CATALOGS[kind] if name not in DENTAL_IMAGE_BY_ITEM]
        assert not missing, f"Missing topic-specific images for {kind}: {missing}"


def test_sales_and_training_screens_do_not_attach_unrelated_clinical_photos():
    from app.bot.handlers import dentistry

    assert "sale" not in dentistry.DENTAL_IMAGE_BY_KIND
    assert "salesflow" not in dentistry.DENTAL_IMAGE_BY_KIND
    assert "template" not in dentistry.DENTAL_IMAGE_BY_KIND



def test_every_service_stage_key_exists_in_visual_library():
    from app.bot.handlers.dentistry import DENTAL_VISUALS, _service_stage_visuals

    for service in (
        "Имплантация",
        "All-on-4 / All-on-6",
        "Костная пластика / НКР",
        "Синус-лифтинг",
        "Лечение корневых каналов",
        "Лечение пульпита",
    ):
        stages = _service_stage_visuals(service)
        assert stages
        assert all(photo.startswith("https://commons.wikimedia.org/wiki/Special:FilePath/") for photo, _ in stages)
        assert all(caption for _, caption in stages)
    assert "dental_model" not in DENTAL_VISUALS

def test_all_complex_service_stage_galleries_reference_existing_distinct_assets():
    from app.bot.handlers.dentistry import DENTAL_VISUALS, _service_stage_visuals

    for service in (
        "Имплантация",
        "All-on-4 / All-on-6",
        "Костная пластика / НКР",
        "Синус-лифтинг",
        "Лечение корневых каналов",
        "Лечение пульпита",
    ):
        stages = _service_stage_visuals(service)
        assert stages, f"No stage illustrations configured for {service}"
        assert all("commons.wikimedia.org" in photo for photo, _caption in stages)
        assert all("Источник:" in caption and "Лицензия:" in caption for _photo, caption in stages)


def test_comparison_cards_show_both_compared_treatment_options():
    from app.bot.handlers.dentistry import _compare_stage_visuals

    for topic in (
        "Имплант или мост",
        "Брекеты или элайнеры",
        "Коронка или винир",
        "Съёмный протез или импланты",
    ):
        visuals = _compare_stage_visuals(topic)
        assert len(visuals) == 2
        assert visuals[0][0] != visuals[1][0]
        assert all("commons.wikimedia.org" in photo for photo, _caption in visuals)


def test_all_telegram_photo_assets_use_supported_raster_formats():
    from app.bot.handlers.dentistry import DENTAL_VISUALS

    for filename, _credit, _license in DENTAL_VISUALS.values():
        assert filename.lower().endswith((".jpg", ".jpeg", ".png"))

def test_restoration_whitening_and_discoloration_use_matching_visuals():
    from app.bot.handlers.dentistry import _dental_visual

    restoration, _ = _dental_visual("service", "Реставрация зуба")
    whitening, _ = _dental_visual("service", "Отбеливание зубов")
    discoloration, _ = _dental_visual("problem", "Потемнел зуб")

    assert "Dental%20Restoration.jpg" in restoration
    assert "Office%20Teeth%20Whitening.jpg" in whitening
    assert "Examples%20of%20tooth%20staining.jpg" in discoloration


def test_halitosis_problem_uses_halitosis_specific_illustration():
    from app.bot.handlers.dentistry import _dental_visual

    photo, caption = _dental_visual("problem", "Неприятный запах изо рта")
    assert "Halitosis-classification.jpg" in photo
    assert "Aydinmur" in caption

