from io import BytesIO
from types import SimpleNamespace

import pytest
from openpyxl import load_workbook
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.database.base import Base
from app.database import models  # noqa: F401
from app.services.accounts import get_or_create_user
from app.services.import_export import (
    build_clients_xlsx, get_client_file_headers, parse_client_file,
    parse_field_mapping, safe_csv_cell, save_import_mapping_profile,
    list_import_mapping_profiles, find_matching_import_mapping_profile,
    delete_import_mapping_profile,
)


def test_parse_csv_with_semicolon_and_b2b_type():
    data = "Имя;Телефон;Тип\nООО Ромашка;+79990000000;Компания\nИван;+79991112233;Физлицо\n".encode()
    rows = parse_client_file("clients.csv", data)
    assert len(rows) == 2
    assert rows[0]["type"] == "company"
    assert rows[0]["name"] == "ООО Ромашка"
    assert rows[1]["type"] == "person"


def test_parse_company_column_named_company_without_name_header():
    data = "Компания;Телефон;Контакт\nООО Ромашка;+79990000000;Иванов\n".encode()
    rows = parse_client_file("companies.csv", data)
    assert rows[0]["name"] == "ООО Ромашка"
    assert rows[0]["company"] == "ООО Ромашка"
    assert rows[0]["type"] == "company"


def test_safe_csv_cell_prevents_spreadsheet_formulas():
    assert safe_csv_cell("=1+1") == "'=1+1"
    assert safe_csv_cell("  +SUM(A1:A2)") == "'  +SUM(A1:A2)"
    assert safe_csv_cell("-10") == "'-10"
    assert safe_csv_cell("@command") == "'@command"
    assert safe_csv_cell("Обычный текст") == "Обычный текст"
    assert safe_csv_cell(123) == 123


def test_parse_company_name_header_in_english():
    data = "Company name,Phone,Contact\nAcme Ltd,+12025550123,Alex\n".encode()
    rows = parse_client_file("companies.csv", data)
    assert rows[0]["name"] == "Acme Ltd"
    assert rows[0]["type"] == "company"


def test_reject_csv_without_name_column():
    with pytest.raises(ValueError, match="обязательный столбец"):
        parse_client_file("clients.csv", b"Phone,Email\n123,a@b.com\n")


def test_reject_unknown_client_type_in_import_file():
    data = "Имя;Тип\nИван Петров;enterprise\n".encode()
    with pytest.raises(ValueError, match="неизвестный тип клиента"):
        parse_client_file("clients.csv", data)


def test_reject_unsupported_file():
    with pytest.raises(ValueError, match="только файлы"):
        parse_client_file("clients.txt", b"hello")


def test_parse_company_profile_columns():
    data = (
        "Название компании;Телефон;Контактное лицо;ИНН;Адрес;Сфера;Город\n"
        "ООО Ромашка;+79990000000;Иванов Иван;7700000000;Москва;IT;Москва\n"
    ).encode()
    rows = parse_client_file("companies.csv", data)
    assert rows[0]["type"] == "company"
    assert rows[0]["contact"] == "Иванов Иван"
    assert rows[0]["tax_id"] == "7700000000"
    assert rows[0]["industry"] == "IT"


def test_parse_tab_separated_csv():
    data = "Имя\tТелефон\tТип\nИван Петров\t+79990000000\tФизлицо\n".encode()
    rows = parse_client_file("clients.csv", data)
    assert len(rows) == 1
    assert rows[0]["name"] == "Иван Петров"
    assert rows[0]["type"] == "person"


def test_build_clients_xlsx_preserves_company_fields_as_text():
    client = SimpleNamespace(
        id=7,
        client_type="company",
        name="Клиентский профиль",
        company_name="ООО Ромашка",
        phone="+79990000000",
        email="sales@example.com",
        contact_name="Иванов Иван",
        tax_id="7700000000",
        address="Москва",
        industry="IT",
        source="Рекомендация",
        city="Москва",
        comment="=HYPERLINK(\"https://example.com\",\"open\")",
    )
    content = build_clients_xlsx([client])
    workbook = load_workbook(BytesIO(content), data_only=False)
    worksheet = workbook.active
    assert worksheet["A2"].value == 7
    assert worksheet["C2"].value == "Клиентский профиль"
    assert worksheet["D2"].value == "ООО Ромашка"
    assert worksheet["H2"].value == "7700000000"
    assert worksheet["M2"].data_type == "s"
    assert worksheet["M2"].value.startswith("=")
    assert worksheet.freeze_panes == "A2"
    workbook.close()

    imported_rows = parse_client_file("salespilot_clients.xlsx", content)
    assert imported_rows[0]["name"] == "Клиентский профиль"
    assert imported_rows[0]["company"] == "ООО Ромашка"
    assert imported_rows[0]["type"] == "company"



def test_company_name_column_round_trips_through_csv_parser():
    data = (
        "Имя;Компания;Тип;Телефон;Контактное лицо\n"
        "Профиль клиента;ООО Ромашка;Компания;+79990000000;Иванов Иван\n"
    ).encode()
    rows = parse_client_file("clients.csv", data)

    assert rows[0]["name"] == "Профиль клиента"
    assert rows[0]["company"] == "ООО Ромашка"
    assert rows[0]["type"] == "company"



def test_csv_export_headers_can_be_imported_again():
    data = (
        "ID;Тип;Имя / Компания;Компания;Телефон;Email;Контактное лицо;ИНН;Адрес;Сфера;Источник;Город;Комментарий\n"
        "7;company;Клиентский профиль;ООО Ромашка;+79990000000;sales@example.com;Иванов Иван;7700000000;Москва;IT;Рекомендация;Москва;Примечание\n"
    ).encode()
    rows = parse_client_file("salespilot_clients.csv", data)

    assert rows[0]["name"] == "Клиентский профиль"
    assert rows[0]["company"] == "ООО Ромашка"
    assert rows[0]["type"] == "company"
    assert rows[0]["contact"] == "Иванов Иван"


def test_csv_export_import_preserves_b2c_type_with_b2b_columns_present():
    data = (
        "ID;Тип;Имя / Компания;Компания;Телефон;Email;Контактное лицо;ИНН;Адрес;Сфера;Источник;Город;Комментарий\n"
        "8;person;Иван Петров;;+79991112233;ivan@example.com;;;;;Рекомендация;Екатеринбург;Клиент B2C\n"
    ).encode()
    rows = parse_client_file("salespilot_clients.csv", data)

    assert rows[0]["name"] == "Иван Петров"
    assert rows[0]["type"] == "person"
    assert rows[0]["company"] == ""


def test_custom_field_mapping_parses_unrecognized_csv_headers():
    data = (
        "ФИО клиента;Мобильный;Почта;Организация;Контакт\n"
        "Иван Петров;+79990000000;ivan@example.com;ООО Ромашка;Иванов\n"
    ).encode()
    headers = get_client_file_headers("clients.csv", data)
    mapping = parse_field_mapping(
        "name=ФИО клиента; phone=Мобильный; email=Почта; company=Организация; contact=Контакт",
        headers,
    )
    rows = parse_client_file("clients.csv", data, mapping)
    assert rows[0]["name"] == "Иван Петров"
    assert rows[0]["phone"] == "+79990000000"
    assert rows[0]["email"] == "ivan@example.com"
    assert rows[0]["company"] == "ООО Ромашка"
    assert rows[0]["contact"] == "Иванов"
    assert rows[0]["type"] == "company"


def test_custom_field_mapping_requires_name_and_known_headers():
    headers = ["ФИО клиента", "Мобильный"]
    with pytest.raises(ValueError, match="Обязательно сопоставь"):
        parse_field_mapping("phone=Мобильный", headers)
    with pytest.raises(ValueError, match="нет столбца"):
        parse_field_mapping("name=ФИО; phone=Несуществующий", headers)
    with pytest.raises(ValueError, match="Неизвестное поле"):
        parse_field_mapping("unknown=ФИО клиента", headers)


def test_explicit_company_only_mapping_uses_company_as_record_name():
    data = "Full Name;Organization;Mobile\nИван Петров;ООО Ромашка;+79990000000\n".encode()
    headers = get_client_file_headers("clients.csv", data)
    mapping = parse_field_mapping("company=Organization; phone=Mobile", headers)
    rows = parse_client_file("clients.csv", data, mapping)

    assert rows[0]["name"] == "ООО Ромашка"
    assert rows[0]["company"] == "ООО Ромашка"
    assert rows[0]["type"] == "company"


def test_custom_field_mapping_supports_tab_delimited_headers():
    data = "Full Name\tMobile\tMail\nИван Петров\t+79990000000\tivan@example.com\n".encode()
    headers = get_client_file_headers("clients.csv", data)
    assert headers == ["Full Name", "Mobile", "Mail"]
    mapping = parse_field_mapping("name=Full Name; phone=Mobile; email=Mail", headers)
    rows = parse_client_file("clients.csv", data, mapping)
    assert rows[0]["name"] == "Иван Петров"
    assert rows[0]["phone"] == "+79990000000"
    assert rows[0]["email"] == "ivan@example.com"


def test_custom_name_column_with_company_column_requires_mapping():
    data = "Full Name;Organization;Mobile\nИван Петров;ООО Ромашка;+79990000000\n".encode()
    with pytest.raises(ValueError, match="обязательный столбец"):
        parse_client_file("clients.csv", data)
    headers = get_client_file_headers("clients.csv", data)
    mapping = parse_field_mapping("name=Full Name; company=Organization; phone=Mobile", headers)
    rows = parse_client_file("clients.csv", data, mapping)
    assert rows[0]["name"] == "Иван Петров"
    assert rows[0]["company"] == "ООО Ромашка"
    assert rows[0]["type"] == "company"


def test_manual_company_mapping_accepts_company_name_alias():
    data = "Название компании;Номер телефона\nООО Ромашка;+79990000000\n".encode()
    headers = get_client_file_headers("clients.csv", data)
    mapping = parse_field_mapping(
        "company=Название компании; phone=Номер телефона",
        headers,
    )
    rows = parse_client_file("clients.csv", data, mapping)
    assert rows[0]["name"] == "ООО Ромашка"
    assert rows[0]["company"] == "ООО Ромашка"
    assert rows[0]["type"] == "company"



@pytest.mark.asyncio
async def test_saved_import_mapping_profiles_match_headers_and_handle_ambiguity():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    telegram_user = SimpleNamespace(
        id=991001, username="import-owner", first_name="Import Owner"
    )

    async with factory() as session:
        await get_or_create_user(session, telegram_user)
        mapping = {"name": "ФИО клиента", "phone": "Мобильный"}
        first = await save_import_mapping_profile(
            session, telegram_user.id, "CRM экспорт", mapping
        )
        profiles = await list_import_mapping_profiles(session, telegram_user.id)
        assert [profile.name for profile in profiles] == ["CRM экспорт"]

        headers = ["ФИО клиента", "Мобильный", "Дополнительная колонка"]
        matched = await find_matching_import_mapping_profile(
            session, telegram_user.id, headers
        )
        assert matched is not None
        assert matched.id == first.id
        assert matched.mapping == mapping

        second = await save_import_mapping_profile(
            session, telegram_user.id, "Другой экспорт", mapping
        )
        assert second.id != first.id
        # Never guess when multiple saved profiles fit the same file headers.
        assert await find_matching_import_mapping_profile(
            session, telegram_user.id, headers
        ) is None

        with pytest.raises(ValueError, match="уже существует"):
            await save_import_mapping_profile(
                session, telegram_user.id, "CRM экспорт", mapping
            )

        assert await delete_import_mapping_profile(
            session, telegram_user.id, second.id
        ) is True
        remaining = await list_import_mapping_profiles(session, telegram_user.id)
        assert [profile.id for profile in remaining] == [first.id]
        matched = await find_matching_import_mapping_profile(
            session, telegram_user.id, headers
        )
        assert matched is not None and matched.id == first.id

    await engine.dispose()
