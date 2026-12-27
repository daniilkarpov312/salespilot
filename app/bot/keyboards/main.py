from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup


def _keyboard(rows: list[list[str]], placeholder: str) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=item) for item in row] for row in rows],
        resize_keyboard=True,
        input_field_placeholder=placeholder,
        selective=True,
    )


def main_menu_keyboard() -> ReplyKeyboardMarkup:
    """Compact top-level navigation; detailed actions live in section menus."""
    return _keyboard([
        ["☀️ Мой день"],
        ["👥 Клиенты", "💼 Сделки"],
        ["📅 Задачи", "🎯 Продажи"],
        ["🦷 Стоматология"],
        ["🔎 Умный поиск"],
        ["📊 Аналитика", "👥 Команда"],
        ["⚙️ Ещё"],
    ], "Выберите раздел SalesPilot")


def dentistry_menu_keyboard() -> ReplyKeyboardMarkup:
    return _keyboard([
        ["🔎 Найти по описанию"],
        ["😟 Жалобы и симптомы", "🦷 Услуги и лечение"],
        ["💬 Объяснения пациентам", "📚 Термины"],
        ["🧑‍💼 Помощь менеджеру"],
        ["⬅️ Главное меню"],
    ], "Стоматология — простой справочник")


def dentistry_tools_keyboard() -> ReplyKeyboardMarkup:
    return _keyboard([
        ["⚖️ Сравнение методов", "🛡 Возражения пациентов"],
        ["🧭 Этапы общения", "🎓 Обучение менеджера"],
        ["✉️ Шаблоны сообщений", "❓ Вопросы пациенту"],
        ["⬅️ К стоматологии"],
    ], "Помощь менеджеру стоматологии")


def clients_menu_keyboard() -> ReplyKeyboardMarkup:
    return _keyboard([
        ["📋 Список клиентов", "➕ Добавить клиента"],
        ["🔎 Поиск клиента", "🏢 Добавить компанию"],
        ["⚙️ Фильтр клиентов"],
        ["🗂 Архив клиентов", "📝 Заметки"],
        ["⬅️ Главное меню"],
    ], "Раздел клиентов")


def deals_menu_keyboard() -> ReplyKeyboardMarkup:
    return _keyboard([
        ["📋 Список сделок", "➕ Новая сделка"],
        ["🔄 Изменить этап сделки", "✏️ Данные сделки"],
        ["🧭 Воронка продаж", "⬅️ Главное меню"],
    ], "Раздел сделок")


def tasks_menu_keyboard() -> ReplyKeyboardMarkup:
    return _keyboard([
        ["📋 Мои задачи", "➕ Новая задача"],
        ["🔁 Повторяющаяся задача"],
        ["🔔 Настройки сводки"],
        ["⏰ Напоминания", "⬅️ Главное меню"],
    ], "Раздел задач")


def sales_menu_keyboard() -> ReplyKeyboardMarkup:
    return _keyboard([
        ["🧠 Техники продаж", "🛡 Возражения"],
        ["🏭 Отраслевые сценарии"],
        ["💬 Шаблоны сообщений", "⬅️ Главное меню"],
    ], "Инструменты продаж")


def sales_techniques_keyboard() -> ReplyKeyboardMarkup:
    return _keyboard([
        ["🧩 SPIN", "✨ FAB"],
        ["📣 AIDA", "🤝 Выявление потребности"],
        ["🔒 Закрытие сделки", "🎭 Тренировка диалога"],
        ["⬅️ К продажам"],
    ], "Выберите технику продаж")


def more_menu_keyboard() -> ReplyKeyboardMarkup:
    return _keyboard([
        ["👤 Профиль", "🏢 Организация"],
        ["📥 Импорт", "📤 Экспорт"],
        ["📚 Профили импорта"],
        ["📄 Экспорт XLSX"],
        ["❓ Помощь", "⬅️ Главное меню"],
    ], "Дополнительные функции")


def team_menu_keyboard(is_owner: bool = True) -> ReplyKeyboardMarkup:
    rows = [["👤 Список сотрудников"], ["➕ Пригласить сотрудника"]]
    if is_owner:
        rows.extend([
            ["➖ Удалить сотрудника", "🔧 Изменить роль"],
            ["🔐 Права доступа"],
        ])
    rows.append(["⬅️ Главное меню"])
    return _keyboard(rows, "Управление командой")


def team_roles_keyboard(allow_admin: bool = True) -> ReplyKeyboardMarkup:
    rows = [["👔 Менеджер", "👀 Наблюдатель"]]
    if allow_admin:
        rows.append(["🛡 Администратор"])
    rows.append(["⬅️ В команду"])
    return _keyboard(rows, "Выберите роль сотрудника")


def team_confirm_keyboard() -> ReplyKeyboardMarkup:
    return _keyboard([
        ["✅ Да, отключить", "❌ Отмена"],
        ["⬅️ В команду"],
    ], "Подтвердите действие")


def import_confirm_keyboard(save_mapping: bool = False) -> ReplyKeyboardMarkup:
    rows = [["✅ Подтвердить импорт"], ["🗂 Сопоставить поля"]]
    if save_mapping:
        rows.append(["💾 Сохранить профиль"])
    rows.append(["❌ Отмена"])
    return _keyboard(rows, "Проверьте и подтвердите импорт")


def import_menu_keyboard() -> ReplyKeyboardMarkup:
    return _keyboard([["📚 Профили импорта"], ["⬅️ К дополнительным функциям"]], "Импорт клиентской базы")


def import_profiles_keyboard(items: list[tuple[int, str]], can_manage: bool) -> ReplyKeyboardMarkup:
    rows = [[f"🗑 Удалить профиль · #{profile_id} · {name[:24]}"] for profile_id, name in items] if can_manage else []
    rows.append(["⬅️ К импорту"])
    return _keyboard(rows, "Общие профили организации")


def import_mapping_keyboard() -> ReplyKeyboardMarkup:
    return _keyboard([
        ["❌ Отмена"],
    ], "Сопоставление столбцов")


def analytics_menu_keyboard() -> ReplyKeyboardMarkup:
    return _keyboard([
        ["📊 Общая аналитика", "📊 По воронкам"],
        ["📈 Конверсия по месяцам", "👥 Отчёт по команде"],
        ["🎯 Мой план"],
        ["👥 Планы команды", "➕ План сотруднику"],
        ["⚙️ Настроить план", "🧾 Журнал действий"],
        ["⬅️ Главное меню"],
    ], "Аналитика и цели")


def analytics_pipeline_keyboard(items: list[tuple[int, str]]) -> ReplyKeyboardMarkup:
    rows = [[f"📊 Воронка · #{pipeline_id} · {name[:24]}"] for pipeline_id, name in items]
    rows.append(["⬅️ К аналитике"])
    return _keyboard(rows, "Выберите воронку")


def team_target_member_keyboard(items: list[tuple[int, str]], action: str = "view") -> ReplyKeyboardMarkup:
    prefix = "👤" if action == "view" else "🎯"
    rows = [[f"{prefix} {name[:20]} · ID {telegram_id}"] for telegram_id, name in items]
    rows.append(["⬅️ К аналитике"])
    return _keyboard(rows, "Выберите сотрудника")


def organization_menu_keyboard(is_owner: bool = False) -> ReplyKeyboardMarkup:
    rows = [
        ["📋 Мои пространства", "➕ Создать пространство"],
        ["🔄 Сменить пространство"],
    ]
    if is_owner:
        rows.append(["🔐 Безопасность"])
    rows.append(["⬅️ Главное меню"])
    return _keyboard(rows, "Рабочие пространства")


def organization_security_keyboard() -> ReplyKeyboardMarkup:
    return _keyboard([
        ["🔁 Приглашения администраторам"],
        ["🔁 Экспорт клиентской базы"],
        ["⬅️ В организацию"],
    ], "Настройки безопасности")


def organization_switch_keyboard(items: list[tuple[int, str]]) -> ReplyKeyboardMarkup:
    rows = [[f"🏢 {name} · #{org_id}"] for org_id, name in items]
    rows.append(["⬅️ В организацию"])
    return _keyboard(rows, "Выберите пространство")


def template_menu_keyboard() -> ReplyKeyboardMarkup:
    return _keyboard([
        ["📋 Список шаблонов", "➕ Создать шаблон"],
        ["🗑 Удалить шаблон"],
        ["⬅️ К продажам"],
    ], "Шаблоны сообщений")


def pipeline_menu_keyboard(can_manage: bool = True) -> ReplyKeyboardMarkup:
    rows = [["🗂 Мои воронки", "📋 Этапы воронки"]]
    if can_manage:
        rows.extend([
            ["➕ Добавить этап"],
            ["↕️ Порядок этапов", "➖ Удалить этап"],
            ["📌 Обязательные поля"],
        ])
    rows.extend([["⬅️ К списку воронок"], ["⬅️ К сделкам"]])
    return _keyboard(rows, "Настройка воронки")


def pipeline_list_keyboard(items: list[tuple[int, str]], can_manage: bool = True) -> ReplyKeyboardMarkup:
    rows = [[f"🧭 {name[:32]} · #{pipeline_id}"] for pipeline_id, name in items]
    if can_manage:
        rows.append(["➕ Создать воронку"])
    rows.append(["⬅️ К сделкам"])
    return _keyboard(rows, "Выберите воронку")


def pipeline_select_keyboard(items: list[tuple[int, str]]) -> ReplyKeyboardMarkup:
    rows = [[f"🧭 {name[:32]} · #{pipeline_id}"] for pipeline_id, name in items]
    rows.append(["⬅️ К сделкам"])
    return _keyboard(rows, "Выберите воронку")


def pipeline_reorder_keyboard(items: list[tuple[str, str]]) -> ReplyKeyboardMarkup:
    rows = []
    for key, label in items:
        rows.append([f"⬆️ {label} · {key}", f"⬇️ {label} · {key}"])
    rows.append(["⬅️ К воронке"])
    return _keyboard(rows, "Переместите этап выше или ниже")


def template_items_keyboard(items: list[tuple[int, str]], action: str = "open") -> ReplyKeyboardMarkup:
    prefix = "📄" if action == "open" else "🗑"
    rows = [[f"{prefix} {title} · #{item_id}"] for item_id, title in items]
    rows.append(["⬅️ К шаблонам"])
    return _keyboard(rows, "Выберите шаблон")


def pipeline_items_keyboard(items: list[tuple[str, str]], action: str = "remove") -> ReplyKeyboardMarkup:
    prefix = "➖" if action == "remove" else "📋"
    rows = [[f"{prefix} {label} · {key}"] for key, label in items]
    rows.append(["⬅️ К воронке"])
    return _keyboard(rows, "Выберите этап")


def pipeline_requirement_stage_keyboard(items: list[tuple[str, str]]) -> ReplyKeyboardMarkup:
    rows = [[f"📌 {label} · {key}"] for key, label in items]
    rows.append(["⬅️ К воронке"])
    return _keyboard(rows, "Для какого этапа задать требования")


def pipeline_requirement_fields_keyboard(items: list[tuple[str, str]], selected: list[str]) -> ReplyKeyboardMarkup:
    rows = []
    for key, label in items:
        prefix = "✅" if key in selected else "▫️"
        rows.append([f"{prefix} {label} · {key}"])
    rows.extend([["💾 Сохранить требования"], ["⬅️ К выбору этапа"]])
    return _keyboard(rows, "Отметь обязательные данные")


def deal_details_fields_keyboard() -> ReplyKeyboardMarkup:
    return _keyboard([
        ["💰 Сумма сделки", "👤 Контактное лицо"],
        ["🧭 Следующий шаг", "📅 Дата предложения"],
        ["📞 Следующий контакт"],
        ["✅ Готово", "⬅️ К сделкам"],
    ], "Какие данные изменить")


def task_list_keyboard(items: list[tuple[int, str]]) -> ReplyKeyboardMarkup:
    rows = [[f"✅ Выполнить #{task_id} · {title[:18]}", f"✏️ Изменить #{task_id}"] for task_id, title in items]
    rows.append(["⬅️ В задачи"])
    return _keyboard(rows, "Выберите задачу")


def digest_settings_keyboard(enabled: bool) -> ReplyKeyboardMarkup:
    toggle = "🔕 Выключить сводку" if enabled else "🔔 Включить сводку"
    return _keyboard([
        [toggle],
        ["🕘 Время сводки", "🌍 Часовой пояс"],
        ["⬅️ В задачи"],
    ], "Настройки напоминаний")


def deal_list_keyboard(items: list[tuple[int, str]]) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(
            text=f"💼 {title[:34]} · #{deal_id}",
            callback_data=f"deal:open:{deal_id}",
        )]
        for deal_id, title in items
    ]
    rows.append([InlineKeyboardButton(text="⬅️ К сделкам", callback_data="deal:menu")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def deal_card_keyboard(
    deal_id: int,
    can_edit: bool = True,
    can_change_stage: bool = True,
    client_id: int | None = None,
    can_create_task: bool = False,
    is_closed: bool = False,
) -> InlineKeyboardMarkup:
    rows = []
    if can_change_stage:
        if not is_closed:
            rows.extend([
                [InlineKeyboardButton(text="🏆 Успешно закрыть", callback_data=f"deal:won:{deal_id}")],
                [InlineKeyboardButton(text="❌ Закрыть как отказ", callback_data=f"deal:lost:{deal_id}")],
            ])
        rows.append([InlineKeyboardButton(
            text="🔄 Изменить этап",
            callback_data=f"deal:stage:{deal_id}",
        )])
    rows.append([InlineKeyboardButton(
        text="🕘 История сделки",
        callback_data=f"deal:history:{deal_id}",
    )])
    if can_edit:
        rows.append([InlineKeyboardButton(
            text="✏️ Изменить данные",
            callback_data=f"deal:edit:{deal_id}",
        )])
    if client_id is not None:
        rows.append([InlineKeyboardButton(
            text="👤 Открыть клиента",
            callback_data=f"deal:client:{deal_id}",
        )])
        if can_create_task:
            rows.append([InlineKeyboardButton(
                text="📌 Создать задачу",
                callback_data=f"deal:task:{deal_id}",
            )])
    rows.append([InlineKeyboardButton(
        text="⬅️ К списку сделок",
        callback_data="deal:list",
    )])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def deal_next_contact_keyboard() -> ReplyKeyboardMarkup:
    return _keyboard([["🚫 Убрать дату"], ["⬅️ К сделкам"]], "Дата и время следующего контакта")


def deal_task_input_keyboard() -> ReplyKeyboardMarkup:
    return _keyboard([["⬅️ К карточке сделки"]], "Введите задачу или вернитесь к сделке")


def deal_task_due_keyboard() -> ReplyKeyboardMarkup:
    return _keyboard([["🚫 Без срока"], ["⬅️ К карточке сделки"]], "Укажите срок задачи или оставьте его пустым")


def deal_lost_reason_keyboard() -> ReplyKeyboardMarkup:
    return _keyboard([["⬅️ К карточке сделки"]], "Укажите причину отказа или вернитесь к сделке")


def deal_select_keyboard(items: list[tuple[int, str]]) -> ReplyKeyboardMarkup:
    rows = [[f"💼 {title[:28]} · #{deal_id}"] for deal_id, title in items]
    rows.append(["⬅️ К сделкам"])
    return _keyboard(rows, "Выберите сделку")


def deal_client_select_keyboard(items: list[tuple[int, str]]) -> ReplyKeyboardMarkup:
    rows = [[f"👤 {name[:28]} · #{client_id}"] for client_id, name in items]
    rows.append(["⬅️ К сделкам"])
    return _keyboard(rows, "Выберите клиента для сделки")


def deal_stage_keyboard(items: list[tuple[str, str]]) -> ReplyKeyboardMarkup:
    rows = [[f"➡️ {label} · {key}"] for key, label in items]
    rows.append(["⬅️ К выбору сделки"])
    return _keyboard(rows, "Выберите новый этап")


def client_filter_fields_keyboard() -> ReplyKeyboardMarkup:
    return _keyboard([
        ["Тип клиента", "Статус"],
        ["Источник", "Город"],
        ["Сфера деятельности"],
        ["⬅️ К клиентам"],
    ], "Выберите поле фильтра")


def team_member_select_keyboard(items: list[tuple[int, str]], action: str = "role") -> ReplyKeyboardMarkup:
    prefix = "👤" if action == "role" else "🔐"
    rows = [[f"{prefix} {name} · ID {telegram_id}"] for telegram_id, name in items]
    rows.append(["⬅️ В команду"])
    return _keyboard(rows, "Выберите сотрудника")


def team_role_select_keyboard() -> ReplyKeyboardMarkup:
    return _keyboard([
        ["👔 Менеджер", "👀 Наблюдатель"],
        ["🛡 Администратор"],
        ["⬅️ В команду"],
    ], "Выберите новую роль")


def team_permissions_keyboard(items: list[tuple[str, str]]) -> ReplyKeyboardMarkup:
    rows = [[f"🔐 {label} · {key}"] for key, label in items]
    rows.append(["⬅️ В команду"])
    return _keyboard(rows, "Выберите право доступа")


def permission_value_keyboard() -> ReplyKeyboardMarkup:
    return _keyboard([
        ["✅ Включить право", "⛔ Выключить право"],
        ["⬅️ В команду"],
    ], "Изменить доступ")


def recurrence_choice_keyboard() -> ReplyKeyboardMarkup:
    return _keyboard([
        ["Ежедневно", "Еженедельно"],
        ["Ежемесячно"],
        ["⬅️ В задачи"],
    ], "Период повторения")


def task_edit_due_keyboard() -> ReplyKeyboardMarkup:
    return _keyboard([
        ["⏭ Оставить срок", "🚫 Без срока"],
        ["⬅️ В задачи"],
    ], "Изменение срока задачи")
