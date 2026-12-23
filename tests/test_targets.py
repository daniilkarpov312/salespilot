import os

import pytest

os.environ.setdefault("BOT_TOKEN", "123456:TEST_TOKEN_FOR_TARGET_TESTS")



def _parse_rubles(value: str) -> int:
    from app.bot.handlers.targets import _parse_rubles as parser

    return parser(value)


def test_parse_rubles_preserves_kopeks():
    assert _parse_rubles("150000") == 15_000_000
    assert _parse_rubles("150000.25") == 15_000_025
    assert _parse_rubles("0.01") == 1


def test_parse_rubles_rejects_fractional_kopeks():
    with pytest.raises(ValueError, match="двух знаков"):
        _parse_rubles("1.001")


def test_parse_rubles_rejects_non_finite_and_out_of_range_values():
    for value in ("NaN", "Infinity", "-1", "1000000000.01"):
        with pytest.raises(ValueError):
            _parse_rubles(value)
