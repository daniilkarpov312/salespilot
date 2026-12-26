from __future__ import annotations

from urllib.parse import quote

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from app.bot.keyboards.main import dentistry_menu_keyboard, dentistry_tools_keyboard, main_menu_keyboard
from app.bot.ui import send_photo_screen, send_screen
from app.services.dental_knowledge import (
    ALL_SERVICES, COMPARE, GLOSSARY, MESSAGE_TEMPLATES, PROBLEMS, SERVICE_EXTRA, SERVICE_DEEP,
    QUESTIONS, QUIZ, SALES, SALES_FLOW, SCRIPTS, TRAINING_SCENARIOS,
    dental_item_text, search_dental_knowledge,
)

router = Router(name="dentistry")

# Curated Wikimedia Commons illustrations and clinical reference photos.
# Each caption includes the creator/source and the applicable reuse license.
DENTAL_VISUALS = {
    "anatomy": ("Tooth Anatomy Part 1.png", "Анатомическая схема зуба · BruceBlaus", "https://creativecommons.org/licenses/by-sa/4.0/"),
    "implant": ("Single tooth replacement.jpg", "Фотография импланта перед ортопедическим восстановлением · Coronation Dental Specialty Group", "https://creativecommons.org/licenses/by-sa/3.0/"),
    "implant_parts": ("Implant parts.jpg", "Фотография компонентов импланта и абатмента · Michele Gardini", "https://creativecommons.org/licenses/by-sa/3.0/"),
    "all_on_4": ("X Rays All on 4 and All on 6 Dental Implants Case.jpg", "Рентгеновский пример реабилитации All-on-4 и All-on-6 · Danjhon", "https://creativecommons.org/licenses/by-sa/4.0/"),
    "full_arch": ("Types of Full Arch Dental Implants.png", "Схемы вариантов полной имплантационной реабилитации · MakaroniRoni", "https://creativecommons.org/licenses/by-sa/4.0/"),
    "implant_overdenture": ("Implant supported overdenture.jpg", "Фотография протеза с опорой на импланты · Ian Furst", "https://creativecommons.org/licenses/by-sa/4.0/"),
    "implant_placement": ("Basicimplant implantplacement.jpg", "Схема установки импланта · Coronation Dental Specialty Group", "https://creativecommons.org/licenses/by-sa/3.0/"),
    "sinus_lift": ("Sinus lift.jpg", "3D-иллюстрация синус-лифтинга · Alex Mit", "https://creativecommons.org/licenses/by-sa/4.0/"),
    "sinus_graft": ("Robert Gougaloff Sinus Augmentation 3.JPG", "Иллюстрация внесения костного материала при синус-лифтинге · Robert Gougaloff · Public domain", "https://creativecommons.org/publicdomain/zero/1.0/"),
    "bone_graft": ("Blausen 0096 BoneGraft.png", "Иллюстрация костной пластики · BruceBlaus", "https://creativecommons.org/licenses/by/3.0/"),
    "bone_graft_material": ("Alloplastic particulate graft.jpg", "Фотография костного материала для аугментации · Coronation Dental Specialty Group", "https://creativecommons.org/licenses/by-sa/3.0/"),
    "sinus_lift_lateral": ("Lateral window sinus lift.jpg", "Схема латерального доступа при синус-лифтинге · DRosenbach", "https://creativecommons.org/licenses/by-sa/3.0/"),
    "root_canal": ("Root canal treatment.jpg", "Фотография лечения корневого канала · Coronation Dental Specialty Group", "https://creativecommons.org/licenses/by-sa/3.0/"),
    "caries": ("Dental Caries .jpg", "Клиническая фотография кариозной полости · Ickyvickywiki", "https://creativecommons.org/licenses/by-sa/4.0/"),
    "gingivitis": ("Line diagram of Gingivitis.png", "Схема воспаления дёсен · Ian Furst", "https://creativecommons.org/licenses/by-sa/3.0/"),
    "calculus": ("Dental Calculus.jpg", "Клиническая фотография зубного камня · JonathanPulse", "https://creativecommons.org/publicdomain/zero/1.0/"),
    "braces": ("Dental braces.jpg", "Фотография брекет-системы · Sputnikcccp", "https://creativecommons.org/licenses/by-sa/3.0/"),
    "aligners": ("Aligner on Table v2 (2).jpg", "Фотография прозрачного элайнера · ClearCorrect", "https://creativecommons.org/licenses/by-sa/3.0/"),
    "pediatric": ("Child during dental checkup in clinic with dentist examining teeth.jpg", "Фотография детского стоматологического осмотра · Shixart1985", "https://creativecommons.org/licenses/by/2.0/"),
    "crown": ("Coronas dentales 2.jpg", "Фотография зубной коронки · Peflasco", "https://creativecommons.org/licenses/by-sa/3.0/"),
    "cracked": ("Cracked tooth.png", "Клиническая фотография трещины зуба · Coronation Dental Specialty Group", "https://creativecommons.org/licenses/by-sa/3.0/"),
    "restoration": ("Dental Restoration.jpg", "Фотография композитной реставрации зуба · Jeffrey Dorfman", "https://creativecommons.org/licenses/by-sa/3.0/"),
    "whitening": ("Office Teeth Whitening.jpg", "Фотография кабинетного отбеливания зубов · Cory Doctorow", "https://creativecommons.org/licenses/by-sa/2.0/"),
    "staining": ("Examples of tooth staining.jpg", "Иллюстрация разных видов окрашивания зубов · Clifton M. Carey", "https://creativecommons.org/licenses/by-sa/4.0/"),
    "halitosis": ("Halitosis-classification.jpg", "Схема возможных источников неприятного запаха изо рта · Aydinmur", "https://creativecommons.org/licenses/by-sa/4.0/"),
    "veneer": ("Dental veneer.jpg", "Фотография керамического винира · Clausgast", "https://creativecommons.org/licenses/by-sa/3.0/"),
    "denture": ("Denture Example 1.jpg", "Фотография частичного съёмного протеза · DRosenbach · Public domain", "https://creativecommons.org/publicdomain/zero/1.0/"),
    "bridge": ("Zahnbrücke3.jpg", "Фотография мостовидного протеза · RosarioVanTulpe · Public domain", "https://creativecommons.org/publicdomain/zero/1.0/"),
    "inlay": ("Inlay dental modification.png", "Иллюстрация зубной вкладки · Emmashavrick", "https://creativecommons.org/licenses/by-sa/3.0/"),
    "wisdom_xray": ("Dental X-rays.JPG", "Рентгеновский снимок ретинированных зубов мудрости · Dmitry G · Public domain", "https://creativecommons.org/publicdomain/zero/1.0/"),
    "extraction": ("DentalSurgicalExtraction.jpg", "Фотография хирургического удаления зуба · National Institute of Dental and Craniofacial Research · Public domain", "https://creativecommons.org/publicdomain/zero/1.0/"),
    "periodontitis": ("Depiction of a Periodontitis patient.png", "Иллюстрация поражения дёсен и костной ткани при периодонтите · MyUpchar", "https://creativecommons.org/licenses/by-sa/4.0/"),
    "stomatitis": ("Aphthous Stomatitis in the mouth.jpg", "Клиническая фотография афтозного стоматита · RaydenAG", "https://creativecommons.org/licenses/by-sa/4.0/"),
    "bruxism": ("Deviated midline 2.JPG", "Фотография стираемости зубов при бруксизме · DRosenbach · Public domain", "https://creativecommons.org/publicdomain/zero/1.0/"),
    "recession": ("Periodontal terms diagram gingival recession.png", "Схема рецессии десны и потери прикрепления · Lesion", "https://creativecommons.org/licenses/by-sa/3.0/"),
    "facial_swelling": ("Abscess cheek.jpg", "Фотография отёка щеки при одонтогенном воспалении · Klaus D. Peter", "https://creativecommons.org/licenses/by/3.0/de/"),
    "enamel": ("Tooth Smile.jpg", "Изображение эмали зуба под микроскопом · Pathologist without beard", "https://creativecommons.org/licenses/by/4.0/"),
    "whitening": ("Office Teeth Whitening.jpg", "Фотография кабинетного отбеливания зубов · Cory Doctorow", "https://creativecommons.org/licenses/by-sa/2.0/"),
    "consultation": ("Visita odontoiatrica.jpg", "Фотография стоматологического осмотра · Conor Lawless", "https://creativecommons.org/licenses/by/2.0/"),
    "frenectomy": ("Lingual Frenectomy - Before and After.jpg", "Фото пластики уздечки языка до и после · Seattlegg", "https://creativecommons.org/licenses/by-sa/4.0/"),
    "sealant": ("MandibularLeftFirstMolar08-15-06.jpg", "Фотография герметизации фиссур моляра · Wikimedia Commons", "https://creativecommons.org/licenses/by-sa/3.0/"),
}

DENTAL_IMAGE_BY_ITEM = {
    "Профессиональная гигиена": "calculus",
    "Герметизация фиссур": "sealant",
    "Пластика уздечки": "frenectomy",
    "Лечение повышенной чувствительности": "enamel",
    "Профилактический осмотр": "consultation",
    "Лечение кариеса": "caries",
    "Лечение корневых каналов": "root_canal",
    "Лечение пульпита": "root_canal",
    "Лечение периодонтита": "periodontitis",
    "Реставрация зуба": "restoration",
    "Лечение скола зуба": "cracked",
    "Коронка": "crown",
    "Коронка из диоксида циркония": "crown",
    "Виниры": "veneer",
    "Вкладка E-max": "inlay",
    "Имплантация": "implant",
    "Костная пластика / НКР": "bone_graft",
    "Синус-лифтинг": "sinus_lift",
    "All-on-4 / All-on-6": "all_on_4",
    "Мостовидный протез": "bridge",
    "Частичный съёмный протез": "denture",
    "Полный съёмный протез": "denture",
    "Бюгельный протез": "denture",
    "Съёмный протез": "denture",
    "Лечение заболеваний дёсен": "gingivitis",
    "Кровоточат дёсны": "gingivitis",
    "Неприятный запах изо рта": "halitosis",
    "Брекет-система": "braces",
    "Элайнеры": "aligners",
    "Детская стоматология": "pediatric",
    "Лечение молочных зубов": "pediatric",
    "Удаление зуба у ребёнка": "pediatric",
    "Зуб мудрости беспокоит": "wisdom_xray",
    "Удаление зуба мудрости": "wisdom_xray",
    "Отбеливание зубов": "whitening",
    "Кариес": "caries",
    "Пульпит": "root_canal",
    "Периодонтит": "periodontitis",
    "Пульпа": "anatomy",
    "Периодонт": "periodontitis",
    "Ортопед": "consultation",
    "Эмаль": "enamel",
    "Дентин": "anatomy",
    "Имплант": "implant",
    "Абатмент": "implant_parts",
    "Ортодонт": "consultation",
    "КТ": "wisdom_xray",
    "Болит зуб": "anatomy",
    "Реакция на холодное или горячее": "enamel",
    "Больно при накусывании": "cracked",
    "Скололся или сломался зуб": "cracked",
    "Потемнел зуб": "staining",
    "Нет одного или нескольких зубов": "bridge",
    "Шатается зуб": "periodontitis",
    "Гингивит": "gingivitis",
    "Пародонтит": "periodontitis",
    "Стоматит и язвочки слизистой": "stomatitis",
    "Бруксизм": "bruxism",
    "Рецессия десны": "recession",
    "Травма зуба": "cracked",
    "Отёк лица или десны": "facial_swelling",
    "Имплант или мост": "implant",
    "Брекеты или элайнеры": "braces",
    "Коронка или винир": "crown",
    "Съёмный протез или импланты": "denture",
    "Лечение каналов": "root_canal",
    "Удаление зуба": "extraction",
}

# Sections about communication, sales and templates are text-first. They intentionally
# do not receive a random clinical photo unrelated to their content.
DENTAL_IMAGE_BY_KIND = {
    "service": "anatomy",
    "problem": "anatomy",
    "glossary": "anatomy",
    "compare": "anatomy",
    "script": "consultation",
}


def _dental_visual(kind: str, name: str | None = None) -> tuple[str, str]:
    visual_key = DENTAL_IMAGE_BY_ITEM.get(name or "", DENTAL_IMAGE_BY_KIND.get(kind, "consultation"))
    filename, credit, license_url = DENTAL_VISUALS[visual_key]
    photo_url = "https://commons.wikimedia.org/wiki/Special:FilePath/" + quote(filename) + "?width=1100"
    file_page = "https://commons.wikimedia.org/wiki/File:" + quote(filename.replace(" ", "_"))
    return photo_url, f"Иллюстрация к справочнику. {credit}. Лицензия: {license_url}. Источник: {file_page}. Учебный материал."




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


def _item_keyboard(kind: str, index: int | None = None) -> InlineKeyboardMarkup:
    rows = []
    if kind == "service" and index is not None:
        rows.extend([
            [InlineKeyboardButton(text="🧭 Как проходит", callback_data=f"dentistry:detail:{kind}:{index}:how")],
            [InlineKeyboardButton(text="💬 Объяснить пациенту", callback_data=f"dentistry:detail:{kind}:{index}:patient")],
            [InlineKeyboardButton(text="✅ Показания", callback_data=f"dentistry:detail:{kind}:{index}:indications")],
            [InlineKeyboardButton(text="⚠️ Противопоказания и ограничения", callback_data=f"dentistry:detail:{kind}:{index}:contra")],
        ])
    rows.extend([
        [InlineKeyboardButton(text="⬅️ Назад", callback_data=f"dentistry:list:{kind}")],
        [InlineKeyboardButton(text="🦷 В меню стоматологии", callback_data="dentistry:menu")],
    ])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _service_stage_visuals(name: str) -> list[tuple[str, str]]:
    stages = {
        "Имплантация": [
            ("implant_parts", "Этап 1. Из чего состоит имплантационная система"),
            ("implant_placement", "Этап 2. Установка импланта — схема"),
            ("implant", "Этап 3. Имплант и восстановленная коронковая часть — 3D-иллюстрация"),
        ],
        "All-on-4 / All-on-6": [
            ("full_arch", "Этап 1. Схема вариантов восстановления всей зубной дуги"),
            ("all_on_4", "Этап 2. Рентгеновский пример установки четырёх и шести имплантов"),
            ("implant_overdenture", "Этап 3. Протез с опорой на импланты"),
        ],
        "Костная пластика / НКР": [
            ("bone_graft_material", "Этап 1. Костный материал для восстановления объёма"),
            ("bone_graft", "Этап 2. Схема костной пластики"),
        ],
        "Синус-лифтинг": [
            ("sinus_lift", "Этап 1. 3D-схема поднятия дна верхнечелюстной пазухи"),
            ("sinus_lift_lateral", "Этап 2. Схема латерального доступа"),
            ("sinus_graft", "Этап 3. Внесение костного материала в область синуса"),
        ],
        "Лечение корневых каналов": [
            ("anatomy", "Этап 1. Строение зуба"),
            ("root_canal", "Этап 2. Обработка корневых каналов — схема"),
            ("crown", "Этап 3. Восстановление зуба коронкой"),
        ],
        "Лечение пульпита": [
            ("anatomy", "Этап 1. Строение зуба"),
            ("root_canal", "Этап 2. Лечение корневых каналов — схема"),
            ("crown", "Этап 3. Восстановление коронковой части зуба"),
        ],
    }
    result = []
    for visual_key, stage_title in stages.get(name, []):
        filename, credit, license_url = DENTAL_VISUALS[visual_key]
        photo_url = "https://commons.wikimedia.org/wiki/Special:FilePath/" + quote(filename) + "?width=1100"
        file_page = "https://commons.wikimedia.org/wiki/File:" + quote(filename.replace(" ", "_"))
        caption = f"{stage_title}. {credit}. Лицензия: {license_url}. Источник: {file_page}. Учебная иллюстрация."
        result.append((photo_url, caption))
    return result


def _compare_stage_visuals(name: str) -> list[tuple[str, str]]:
    pairs = {
        "Имплант или мост": [
            ("implant", "Вариант 1. Имплант как отдельная опора"),
            ("bridge", "Вариант 2. Мостовидный протез с опорой на соседние зубы"),
        ],
        "Брекеты или элайнеры": [
            ("braces", "Вариант 1. Брекет-система"),
            ("aligners", "Вариант 2. Прозрачные элайнеры"),
        ],
        "Коронка или винир": [
            ("crown", "Вариант 1. Зубная коронка"),
            ("veneer", "Вариант 2. Винир"),
        ],
        "Съёмный протез или импланты": [
            ("denture", "Вариант 1. Съёмный протез"),
            ("implant_overdenture", "Вариант 2. Конструкция с опорой на импланты"),
        ],
    }
    result = []
    for visual_key, title in pairs.get(name, []):
        filename, credit, license_url = DENTAL_VISUALS[visual_key]
        photo_url = "https://commons.wikimedia.org/wiki/Special:FilePath/" + quote(filename) + "?width=1100"
        file_page = "https://commons.wikimedia.org/wiki/File:" + quote(filename.replace(" ", "_"))
        result.append((photo_url, f"{title}. {credit}. Лицензия: {license_url}. Источник: {file_page}. Учебная иллюстрация."))
    return result


def _service_detail_text(name: str, section: str) -> str:
    what, when, how, benefit, limits, ask = ALL_SERVICES[name]
    extra = SERVICE_EXTRA.get(name, ("", "", "", ""))
    variants, factors, concerns, next_step = extra
    deep = SERVICE_DEEP.get(name, "")
    patient = SCRIPTS.get(name) or (
        f"{what} Врач сначала оценит состояние и объяснит, подходит ли этот вариант именно вам. "
        "До осмотра нельзя точно определить показания и объём лечения."
    )
    if section == "how":
        return f"🧭 Как проходит: {name}\n\n{how}\n\n{deep or 'Последовательность и количество этапов врач определяет индивидуально.'}"
    if section == "patient":
        return f"💬 Как объяснить пациенту: {name}\n\n{patient}"
    if section == "indications":
        return f"✅ Когда может применяться: {name}\n\n{when}\n\nОкончательные показания подтверждает врач после осмотра и необходимой диагностики."
    return (
        f"⚠️ Противопоказания и ограничения: {name}\n\n{limits}\n\n"
        "У процедуры могут быть временные или постоянные ограничения, связанные с общим здоровьем, "
        "состоянием полости рта, принимаемыми препаратами и особенностями лечения. "
        "Универсальный список противопоказаний для всех пациентов некорректен: его определяет врач "
        "после сбора анамнеза и обследования. Менеджер не должен самостоятельно допускать пациента к процедуре."
    )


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
    photo, caption = _dental_visual("script", "Осмотр стоматолога")
    await send_photo_screen(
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
        photo, caption = _dental_visual("script", "Осмотр стоматолога")
        await send_photo_screen(
            callback.message,
            "🦷 СТОМАТОЛОГИЯ\n\nВыбери раздел справочника.",
            photo=photo,
            caption=caption,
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


@router.callback_query(F.data.startswith("dentistry:detail:"))
async def dentistry_service_detail_callback(callback: CallbackQuery, state: FSMContext) -> None:
    parts = callback.data.split(":")
    if len(parts) != 5 or parts[2] != "service":
        await callback.answer("Раздел не найден.", show_alert=True)
        return
    try:
        index = int(parts[3])
        name = list(ALL_SERVICES)[index]
    except (ValueError, IndexError):
        await callback.answer("Услуга не найдена.", show_alert=True)
        return
    section = parts[4]
    if section not in {"how", "patient", "indications", "contra"}:
        await callback.answer("Материал не найден.", show_alert=True)
        return
    if callback.message is not None:
        stage_visuals = _service_stage_visuals(name) if section == "how" else []
        if stage_visuals:
            (photo, caption), *extra_photos = stage_visuals
        else:
            photo, caption = _dental_visual("service", name)
            extra_photos = []
        await send_photo_screen(
            callback.message,
            _service_detail_text(name, section),
            photo=photo,
            caption=caption,
            extra_photos=extra_photos,
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="⬅️ Назад к карточке услуги", callback_data=f"dentistry:item:service:{index}")],
                [InlineKeyboardButton(text="⬅️ К списку услуг", callback_data="dentistry:list:service")],
            ]),
        )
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
        markup = _item_keyboard(kind, int(raw_index) if kind == "service" else None)
        if kind in {"sale", "salesflow", "template"}:
            await send_screen(callback.message, body, reply_markup=markup)
        elif kind == "compare":
            visuals = _compare_stage_visuals(name)
            if visuals:
                (photo, caption), *extra_photos = visuals
                await send_photo_screen(callback.message, body, photo=photo, caption=caption, extra_photos=extra_photos, reply_markup=markup)
            else:
                await send_screen(callback.message, body, reply_markup=markup)
        else:
            photo, caption = _dental_visual(kind, name)
            await send_photo_screen(callback.message, body, photo=photo, caption=caption, reply_markup=markup)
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
    photo, caption = _dental_visual("script")
    await send_photo_screen(
        message,
        "🦷 СТОМАТОЛОГИЯ\n\nВыбери, что хочешь узнать, или найди материал обычными словами.",
        reply_markup=dentistry_menu_keyboard(),
        photo=photo,
        caption=caption,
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
        await send_screen(
            callback.message, f"📝 {question}",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
        )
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
