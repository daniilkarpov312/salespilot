import pytest

from app.services.import_export import parse_client_file


def test_parse_csv_with_semicolon_and_b2b_type():
    data = "Имя;Телефон;Тип\nООО Ромашка;+79990000000;Компания\nИван;+79991112233;Физлицо\n".encode()
    rows = parse_client_file("clients.csv", data)
    assert len(rows) == 2
    assert rows[0]["type"] == "company"
    assert rows[0]["name"] == "ООО Ромашка"
    assert rows[1]["type"] == "person"


def test_reject_csv_without_name_column():
    with pytest.raises(ValueError, match="обязательный столбец"):
        parse_client_file("clients.csv", b"Phone,Email\n123,a@b.com\n")


def test_reject_unsupported_file():
    with pytest.raises(ValueError, match="только файлы"):
        parse_client_file("clients.txt", b"hello")
