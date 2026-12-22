from app.services.sales_playbook import find_objection, list_objections


def test_sales_objection_playbook_matches_common_phrases():
    expensive = find_objection("Клиент говорит: для нас это слишком дорого")
    assert expensive is not None
    assert expensive["key"] == "дорого"
    assert "С чем вы сравниваете" in expensive["question"]

    competitor = find_objection("У конкурентов дешевле")
    assert competitor is not None
    assert competitor["key"] == "конкуренты"

    budget = find_objection("Сейчас нет бюджета на покупку")
    assert budget is not None
    assert budget["key"] == "нет бюджета"

    approval = find_objection("Нужно согласовать с руководителем")
    assert approval is not None
    assert approval["key"] == "нужно согласовать"

    assert find_objection("совсем другая тема") is None
    items = list_objections()
    assert len(items) >= 10
    for item in items:
        assert item["diagnosis"]
        assert item["script"]
        assert item["crm_action"]
