"""Parsing of the color notations accepted at the library boundary."""

import pytest

from app.core.errors import ValidationError
from app.core.utils import parse_hex_color


def test_parse_hex_color_returns_the_channels_of_a_six_digit_color():
    assert parse_hex_color("#FF8000") == (255, 128, 0)


def test_parse_hex_color_expands_a_three_digit_color():
    assert parse_hex_color("#F80") == (255, 136, 0)


def test_parse_hex_color_accepts_a_six_digit_color_without_the_hash():
    assert parse_hex_color("FF8000") == (255, 128, 0)


def test_parse_hex_color_accepts_a_three_digit_color_without_the_hash():
    assert parse_hex_color("F80") == (255, 136, 0)


def test_parse_hex_color_rejects_a_value_that_is_not_a_hex_color():
    with pytest.raises(ValidationError) as rejection:
        parse_hex_color("not-a-color")

    assert rejection.value.code == "VALIDATION_ERROR"


def test_parse_hex_color_rejects_a_color_with_an_unexpected_length():
    with pytest.raises(ValidationError) as rejection:
        parse_hex_color("#FFFF")

    assert rejection.value.code == "VALIDATION_ERROR"


def test_parse_hex_color_rejects_digits_outside_the_hex_alphabet():
    with pytest.raises(ValidationError) as rejection:
        parse_hex_color("#GG8000")

    assert rejection.value.code == "VALIDATION_ERROR"


def test_parse_hex_color_rejects_a_value_that_is_not_a_string():
    with pytest.raises(ValidationError) as rejection:
        parse_hex_color(123)

    assert rejection.value.code == "VALIDATION_ERROR"


def test_parse_hex_color_names_the_hash_notation_in_the_message():
    with pytest.raises(ValidationError) as rejection:
        parse_hex_color("not-a-color")

    assert "'#RGB'" in str(rejection.value)


def test_parse_hex_color_names_the_notation_without_the_hash_in_the_message():
    with pytest.raises(ValidationError) as rejection:
        parse_hex_color("not-a-color")

    assert "'RRGGBB'" in str(rejection.value)
