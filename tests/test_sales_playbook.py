from app.services.sales_playbook import (
    find_objection, list_objections, list_industry_packs,
    list_industry_scenarios, get_industry_scenario,
)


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


def test_industry_scenarios_cover_common_sales_verticals():
    packs = list_industry_packs()
    assert {item["key"] for item in packs} == {
        "real_estate", "b2b_supply", "services", "retail"
    }
    assert all(item["count"] >= 3 for item in packs)

    for pack in packs:
        scenarios = list_industry_scenarios(pack["key"])
        assert len(scenarios) == pack["count"]
        for scenario in scenarios:
            detail = get_industry_scenario(pack["key"], scenario["key"])
            assert detail is not None
            assert detail["diagnosis"]
            assert detail["response"]
            assert detail["question"]
            assert detail["next_step"]
            assert detail["crm_action"]
            assert detail["avoid"]

    assert list_industry_scenarios("unknown") == []
    assert get_industry_scenario("unknown", "missing") is None


def test_sales_menu_has_fast_access_to_industry_scenarios():
    from app.bot.keyboards.main import sales_menu_keyboard

    labels = [button.text for row in sales_menu_keyboard().keyboard for button in row]
    assert "🏭 Отраслевые сценарии" in labels
