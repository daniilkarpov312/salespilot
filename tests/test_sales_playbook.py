from app.services.sales_playbook import find_objection, list_objections


def test_sales_objection_playbook_matches_common_phrases():
    expensive = find_objection("Клиент говорит: для нас это слишком дорого")
    assert expensive is not None
    assert expensive["key"] == "дорого"
    assert "с чем вы сравниваете" in expensive["question"]

    competitor = find_objection("У конкурентов дешевле")
    assert competitor is not None
    assert competitor["key"] == "конкуренты"

    assert find_objection("совсем другая тема") is None
    assert len(list_objections()) >= 5
