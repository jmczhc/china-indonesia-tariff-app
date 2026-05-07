"""TDD: input parser. Detects whether raw input is CN10, ID8, HS6, HS4 or free text."""
from __future__ import annotations

import pytest

from app.services.parser import ParsedQuery, parse_input


def test_cn10_is_recognized():
    parsed = parse_input("8517620000")
    assert parsed.kind == "cn10"
    assert parsed.value == "8517620000"


def test_id8_is_recognized():
    parsed = parse_input("85176200")
    assert parsed.kind == "id8"
    assert parsed.value == "85176200"


def test_hs6_is_recognized():
    parsed = parse_input("851762")
    assert parsed.kind == "hs6"
    assert parsed.value == "851762"


def test_hs4_is_recognized():
    parsed = parse_input("8517")
    assert parsed.kind == "hs4"
    assert parsed.value == "8517"


def test_description_is_recognized():
    parsed = parse_input("wireless earbuds")
    assert parsed.kind == "description"
    assert parsed.value == "wireless earbuds"


def test_strips_whitespace_and_punctuation_in_codes():
    parsed = parse_input("  8517.62.0000 ")
    assert parsed.kind == "cn10"
    assert parsed.value == "8517620000"


def test_alphanumeric_text_with_digits_is_description():
    parsed = parse_input("model 4G phone")
    assert parsed.kind == "description"
    assert parsed.value == "model 4G phone"


def test_empty_input_raises():
    with pytest.raises(ValueError):
        parse_input("")
    with pytest.raises(ValueError):
        parse_input("   ")


def test_short_pure_digits_treated_as_description_when_below_4():
    parsed = parse_input("85")
    assert parsed.kind == "description"


def test_unusual_digit_lengths_default_to_description():
    # 5, 7, 9 digits don't match any code schema
    for raw in ["12345", "1234567", "123456789"]:
        parsed = parse_input(raw)
        assert parsed.kind == "description", f"{raw} should be description"


def test_parsed_query_is_dataclass_like():
    parsed = parse_input("851762")
    assert isinstance(parsed, ParsedQuery)
    assert hasattr(parsed, "kind")
    assert hasattr(parsed, "value")
