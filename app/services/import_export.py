import csv
import io
from collections.abc import Iterable

from openpyxl import load_workbook
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Activity, Client, ImportMappingProfile
from app.services.accounts import get_active_membership
from app.services.permissions import has_permission


MAX_IMPORT_ROWS = 500
HEADER_ALIASES = {
    "name": {"name", "имя", "фио", "клиент", "название", "название компании", "company name", "имя / компания", "имя/компания"},
    "phone": {"phone", "телефон", "номер", "мобильный"},
    "email": {"email", "почта", "электронная почта"},
    "type": {"type", "тип", "тип клиента"},
    "company": {"company", "company name", "компания", "организация", "название компании"},
    "contact": {"contact", "контакт", "контактное лицо"},
    "tax_id": {"tax id", "inn", "инн"},
    "address": {"address", "адрес"},
    "industry": {"industry", "сфера", "отрасль"},
    "source": {"source", "источник"},
    "city": {"city", "город"},
    "comment": {"comment", "комментарий", "примечание"},
}


def _normalize_phone(value: str) -> str:
    return "".join(character for character in value if character.isdigit())


def _normalize_tax_id(value: str) -> str:
    return "".join(character for character in value.upper() if character.isalnum())


def _normalize_header(value: object) -> str:
    return str(value or "").strip().lower().replace("_", " ")


def _records_from_rows(
    rows: Iterable[Iterable[object]],
    field_mapping: dict[str, str] | None = None,
) -> list[dict[str, str]]:
    iterator = iter(rows)
    try:
        headers = [_normalize_header(value) for value in next(iterator)]
    except StopIteration:
        raise ValueError("Файл пустой.")
    company_name_column = any(header in {"название компании", "company name"} for header in headers)
    mapping: dict[str, int] = {}
    for key, aliases in HEADER_ALIASES.items():
        for index, header in enumerate(headers):
            if header in aliases:
                mapping[key] = index
                break
    for key, source_header in (field_mapping or {}).items():
        if key not in HEADER_ALIASES:
            raise ValueError(f"Неизвестное поле сопоставления: {key}.")
        matches = [
            index for index, header in enumerate(headers)
            if header == _normalize_header(source_header)
        ]
        if len(matches) != 1:
            raise ValueError(
                f"Столбец «{source_header}» отсутствует или встречается несколько раз."
            )
        mapping[key] = matches[0]
    if "name" not in mapping and "company" in mapping:
        if not (field_mapping and "company" in field_mapping):
            known_headers = set().union(*HEADER_ALIASES.values())
            unknown_headers = [header for header in headers if header and header not in known_headers]
            if unknown_headers:
                raise ValueError("Не найден обязательный столбец «Имя» или «Название компании».")
        # A manual company mapping explicitly identifies the company column
        # as the record name, even when the file has unrelated custom headers.
        mapping["name"] = mapping["company"]
    if "name" not in mapping:
        raise ValueError("Не найден обязательный столбец «Имя» или «Название компании».")
    result: list[dict[str, str]] = []
    for line_number, row in enumerate(iterator, start=2):
        values = list(row)
        name = str(values[mapping["name"]] or "").strip() if mapping["name"] < len(values) else ""
        if not name:
            continue
        item = {}
        for key in HEADER_ALIASES:
            index = mapping.get(key)
            item[key] = str(values[index] or "").strip() if index is not None and index < len(values) else ""
        declared_type = item["type"].strip().lower()
        person_types = {"person", "физлицо", "физическое лицо", "b2c", "individual", "individual person"}
        company_types = {
            "company", "компания", "юрлицо", "юридическое лицо", "организация",
            "b2b", "business", "legal entity",
        }
        if declared_type and declared_type not in person_types | company_types:
            raise ValueError(f"Строка {line_number}: неизвестный тип клиента «{item['type']}».")
        if declared_type in person_types:
            item["type"] = "person"
        elif declared_type in company_types:
            item["type"] = "company"
        elif declared_type:
            raise ValueError(
                f"Строка {line_number}: неизвестный тип клиента «{item['type']}»."
            )
        elif (
            company_name_column
            or bool(item["company"])
            or bool(item["tax_id"] and (item["contact"] or item["industry"]))
        ):
            item["type"] = "company"
        else:
            item["type"] = "person"
        item["name"] = name
        item["_line"] = str(line_number)
        result.append(item)
        if len(result) > MAX_IMPORT_ROWS:
            raise ValueError(f"За один импорт можно загрузить не более {MAX_IMPORT_ROWS} строк.")
    return result


def parse_client_file(
    filename: str,
    content: bytes,
    field_mapping: dict[str, str] | None = None,
) -> list[dict[str, str]]:
    if len(content) > 5 * 1024 * 1024:
        raise ValueError("Размер файла не должен превышать 5 МБ.")
    lower = filename.lower()
    if lower.endswith(".csv"):
        try:
            text = content.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise ValueError("CSV должен быть сохранён в кодировке UTF-8.") from exc
        try:
            dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t")
        except csv.Error:
            dialect = csv.excel
        return _records_from_rows(csv.reader(io.StringIO(text), dialect), field_mapping)
    if lower.endswith(".xlsx"):
        try:
            workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
            try:
                return _records_from_rows(workbook.active.iter_rows(values_only=True), field_mapping)
            finally:
                workbook.close()
        except ValueError:
            raise
        except Exception as exc:
            raise ValueError("Не удалось прочитать XLSX. Проверь файл.") from exc
    raise ValueError("Поддерживаются только файлы .xlsx и .csv.")



def get_client_file_headers(filename: str, content: bytes) -> list[str]:
    if len(content) > 5 * 1024 * 1024:
        raise ValueError("Размер файла не должен превышать 5 МБ.")
    lower = filename.lower()
    if lower.endswith(".csv"):
        try:
            text = content.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise ValueError("CSV должен быть сохранён в кодировке UTF-8.") from exc
        try:
            dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t")
        except csv.Error:
            dialect = csv.excel
        try:
            return [str(value or "").strip() for value in next(csv.reader(io.StringIO(text), dialect))]
        except StopIteration as exc:
            raise ValueError("Файл пустой.") from exc
    if lower.endswith(".xlsx"):
        try:
            workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
            try:
                return [
                    str(value or "").strip()
                    for value in next(workbook.active.iter_rows(values_only=True))
                ]
            finally:
                workbook.close()
        except StopIteration as exc:
            raise ValueError("Файл пустой.") from exc
        except ValueError:
            raise
        except Exception as exc:
            raise ValueError("Не удалось прочитать XLSX. Проверь файл.") from exc
    raise ValueError("Поддерживаются только файлы .xlsx и .csv.")


def parse_field_mapping(value: str, headers: list[str]) -> dict[str, str]:
    field_aliases = {
        "name": {"name", "full name", "имя", "фио", "название", "клиент", "полное имя"},
        "phone": {"phone", "mobile", "mobile phone", "телефон", "номер телефона", "мобильный"},
        "email": {"email", "e-mail", "почта", "электронная почта"},
        "type": {"type", "тип", "тип клиента"},
        "company": {"company", "компания", "организация"},
        "contact": {"contact", "контакт", "контактное лицо"},
        "tax_id": {"tax_id", "tax id", "inn", "инн"},
        "address": {"address", "адрес"},
        "industry": {"industry", "сфера", "отрасль"},
        "source": {"source", "источник"},
        "city": {"city", "город"},
        "comment": {"comment", "комментарий", "примечание"},
    }
    available = {_normalize_header(header): header for header in headers}
    mapping: dict[str, str] = {}
    for pair in value.split(";"):
        if not pair.strip():
            continue
        key, separator, source_header = pair.partition("=")
        if not separator or not source_header.strip():
            raise ValueError("Используй формат поле=название столбца; например: name=ФИО; phone=Мобильный.")
        normalized_key = _normalize_header(key)
        field = next(
            (name for name, aliases in field_aliases.items() if normalized_key in aliases),
            None,
        )
        if field is None:
            raise ValueError(f"Неизвестное поле «{key.strip()}». Допустимые поля: name, phone, email, type, company, contact, tax_id, address, industry, source, city, comment.")
        if field in mapping:
            raise ValueError(f"Поле «{field}» указано несколько раз.")
        normalized_header = _normalize_header(source_header)
        if normalized_header not in available:
            raise ValueError(f"В файле нет столбца «{source_header.strip()}».")
        mapping[field] = available[normalized_header]
    if "name" not in mapping and not any(
        _normalize_header(header) in HEADER_ALIASES["name"] for header in headers
    ) and "company" not in mapping:
        raise ValueError("Обязательно сопоставь поле name=ФИО или company=Название организации.")
    return mapping


async def import_clients(session: AsyncSession, telegram_id: int,
                         rows: list[dict[str, str]]) -> tuple[int, int]:
    context = await get_active_membership(session, telegram_id)
    if context is None:
        raise ValueError("Сначала выполните /start.")
    user, membership, organization = context
    if not has_permission(membership, "clients.import"):
        raise PermissionError("У вашей роли нет права импортировать клиентов.")
    if len(rows) > MAX_IMPORT_ROWS:
        raise ValueError(f"За один импорт можно загрузить не более {MAX_IMPORT_ROWS} строк.")
    existing_result = await session.execute(
        select(Client.phone, Client.tax_id).where(
            Client.organization_id == organization.id,
            Client.is_archived.is_(False),
        )
    )
    existing_phones: set[str] = set()
    existing_tax_ids: set[str] = set()
    for existing_phone, existing_tax_id in existing_result.all():
        if existing_phone:
            existing_phones.add(_normalize_phone(existing_phone))
        if existing_tax_id:
            existing_tax_ids.add(_normalize_tax_id(existing_tax_id))
    seen_phones: set[str] = set()
    seen_tax_ids: set[str] = set()
    imported = 0
    skipped = 0
    field_limits = {
        "name": 200, "phone": 40, "email": 254, "company": 200,
        "contact": 160, "tax_id": 20, "address": 255, "industry": 120,
        "source": 80, "city": 100, "comment": 4000,
    }
    for row_number, item in enumerate(rows, start=2):
        if not isinstance(item, dict):
            raise ValueError(f"Строка {row_number}: некорректный формат записи.")
        clean = {
            key: str(item.get(key) or "").strip()
            for key in field_limits
        }
        if not 2 <= len(clean["name"]) <= field_limits["name"]:
            raise ValueError(f"Строка {row_number}: имя или название компании должно содержать от 2 до 200 символов.")
        for field, limit in field_limits.items():
            if len(clean[field]) > limit:
                raise ValueError(f"Строка {row_number}: поле «{field}» превышает лимит {limit} символов.")
        client_type = str(item.get("type") or "person").strip().lower()
        if client_type not in {"person", "company"}:
            raise ValueError(f"Строка {row_number}: тип клиента должен быть person или company.")
        phone = clean["phone"]
        tax_id = clean["tax_id"]
        normalized_phone = _normalize_phone(phone)
        normalized_tax_id = _normalize_tax_id(tax_id)
        if (
            (normalized_phone and (normalized_phone in existing_phones or normalized_phone in seen_phones))
            or (normalized_tax_id and (normalized_tax_id in existing_tax_ids or normalized_tax_id in seen_tax_ids))
        ):
            skipped += 1
            continue
        client = Client(
            organization_id=organization.id,
            owner_user_id=user.id,
            client_type=client_type,
            name=clean["name"],
            phone=phone or None,
            email=clean["email"] or None,
            company_name=(clean["company"] or (clean["name"] if client_type == "company" else "")) or None,
            contact_name=clean["contact"] or None,
            tax_id=tax_id or None,
            address=clean["address"] or None,
            industry=clean["industry"] or None,
            source=clean["source"] or None,
            city=clean["city"] or None,
            comment=clean["comment"] or None,
        )
        session.add(client)
        if normalized_phone:
            seen_phones.add(normalized_phone)
            existing_phones.add(normalized_phone)
        if normalized_tax_id:
            seen_tax_ids.add(normalized_tax_id)
            existing_tax_ids.add(normalized_tax_id)
        imported += 1
    session.add(Activity(
        organization_id=organization.id,
        actor_user_id=user.id,
        action="clients.imported",
        details=f"Импортировано: {imported}; пропущено дубликатов: {skipped}",
    ))
    await session.commit()
    return imported, skipped



def safe_csv_cell(value: object) -> object:
    """Prevent spreadsheet formula execution when exporting untrusted text to CSV."""
    if not isinstance(value, str):
        return value
    if value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value

def build_clients_xlsx(clients: Iterable[Client]) -> bytes:
    from openpyxl import Workbook

    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = "Клиенты"
    worksheet.append([
        "ID", "Тип", "Имя / Компания", "Компания", "Телефон", "Email", "Контактное лицо",
        "ИНН", "Адрес", "Сфера", "Источник", "Город", "Комментарий",
    ])
    for client in clients:
        worksheet.append([
            client.id, client.client_type, client.name, client.company_name or "", client.phone or "", client.email or "",
            client.contact_name or "", client.tax_id or "", client.address or "",
            client.industry or "", client.source or "", client.city or "", client.comment or "",
        ])
        for cell in worksheet[worksheet.max_row]:
            if isinstance(cell.value, str):
                cell.data_type = "s"
    worksheet.freeze_panes = "A2"
    worksheet.auto_filter.ref = worksheet.dimensions
    for column, width in {
        "A": 10, "B": 14, "C": 28, "D": 28, "E": 18, "F": 28,
        "G": 24, "H": 16, "I": 28, "J": 20, "K": 18, "L": 18, "M": 40,
    }.items():
        worksheet.column_dimensions[column].width = width
    output = io.BytesIO()
    workbook.save(output)
    workbook.close()
    return output.getvalue()


async def list_exportable_clients(session: AsyncSession, telegram_id: int) -> list[Client]:
    """Return only active-organization clients the user is allowed to view and export."""
    context = await get_active_membership(session, telegram_id)
    if context is None:
        raise ValueError("Сначала открой главное меню.")
    user, membership, organization = context
    if not has_permission(membership, "clients.export"):
        raise PermissionError("У вашей роли нет права экспортировать клиентскую базу.")
    security = {
        "member_exports": True,
        **(organization.security_settings or {}),
    }
    if membership.role != "owner" and not security["member_exports"]:
        raise PermissionError("Владелец отключил экспорт клиентской базы для сотрудников.")
    can_view_all = has_permission(membership, "clients.view_all")
    if not can_view_all and not has_permission(membership, "clients.view_own"):
        raise PermissionError("Для экспорта нужно право просматривать клиентов.")
    query = select(Client).where(
        Client.organization_id == organization.id,
        Client.is_archived.is_(False),
    )
    if not can_view_all:
        query = query.where(Client.owner_user_id == user.id)
    result = await session.execute(query.order_by(Client.id))
    return list(result.scalars().all())


async def _import_profile_context(session: AsyncSession, telegram_id: int):
    context = await get_active_membership(session, telegram_id)
    if context is None:
        raise ValueError("Сначала открой главное меню.")
    user, membership, organization = context
    if not has_permission(membership, "clients.import"):
        raise PermissionError("У вашей роли нет права использовать профили импорта.")
    return user, membership, organization


async def list_import_mapping_profiles(session: AsyncSession, telegram_id: int) -> list[ImportMappingProfile]:
    _user, _membership, organization = await _import_profile_context(session, telegram_id)
    result = await session.execute(
        select(ImportMappingProfile).where(
            ImportMappingProfile.organization_id == organization.id
        ).order_by(ImportMappingProfile.name, ImportMappingProfile.id)
    )
    return list(result.scalars().all())


async def find_matching_import_mapping_profile(
    session: AsyncSession, telegram_id: int, headers: list[str]
) -> ImportMappingProfile | None:
    profiles = await list_import_mapping_profiles(session, telegram_id)
    normalized_headers = {_normalize_header(header) for header in headers}
    matches = [
        profile for profile in profiles
        if isinstance(profile.mapping, dict) and profile.mapping
        and all(_normalize_header(source) in normalized_headers for source in profile.mapping.values())
    ]
    return matches[0] if len(matches) == 1 else None


async def save_import_mapping_profile(
    session: AsyncSession, telegram_id: int, name: str, mapping: dict[str, str]
) -> ImportMappingProfile:
    user, membership, organization = await _import_profile_context(session, telegram_id)
    if membership.role not in {"owner", "admin"}:
        raise PermissionError("Сохранять и управлять профилями импорта может только владелец или администратор.")
    clean_name = name.strip()
    if not 2 <= len(clean_name) <= 80:
        raise ValueError("Название профиля должно содержать от 2 до 80 символов.")
    if not isinstance(mapping, dict) or not mapping or not ({"name", "company"} & set(mapping)):
        raise ValueError("В профиле должно быть сопоставление имени или названия компании.")
    if set(mapping) - set(HEADER_ALIASES):
        raise ValueError("В сопоставлении есть неизвестные поля.")
    clean_mapping = {str(key): str(value).strip() for key, value in mapping.items()}
    if any(not value for value in clean_mapping.values()):
        raise ValueError("В сопоставлении обнаружен пустой заголовок.")
    existing = await session.execute(select(ImportMappingProfile).where(
        ImportMappingProfile.organization_id == organization.id,
        ImportMappingProfile.name == clean_name,
    ))
    if existing.scalar_one_or_none() is not None:
        raise ValueError("Профиль с таким названием уже существует. Выбери другое название.")
    profile = ImportMappingProfile(
        organization_id=organization.id, created_by_user_id=user.id,
        name=clean_name, mapping=clean_mapping,
    )
    session.add(profile)
    session.add(Activity(
        organization_id=organization.id, actor_user_id=user.id,
        action="import.profile_created", details=f"Создан профиль импорта «{clean_name}»",
    ))
    await session.commit()
    await session.refresh(profile)
    return profile


async def delete_import_mapping_profile(session: AsyncSession, telegram_id: int, profile_id: int) -> bool:
    user, membership, organization = await _import_profile_context(session, telegram_id)
    if membership.role not in {"owner", "admin"}:
        raise PermissionError("Удалять профили импорта может только владелец или администратор.")
    profile = (await session.execute(select(ImportMappingProfile).where(
        ImportMappingProfile.id == profile_id,
        ImportMappingProfile.organization_id == organization.id,
    ))).scalar_one_or_none()
    if profile is None:
        raise ValueError("Профиль не найден в активной организации.")
    name = profile.name
    await session.delete(profile)
    session.add(Activity(
        organization_id=organization.id, actor_user_id=user.id,
        action="import.profile_deleted", details=f"Удалён профиль импорта «{name}»",
    ))
    await session.commit()
    return True
