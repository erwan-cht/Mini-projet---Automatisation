import pytest

from app.normalize import (
    Code,
    EmptyValueError,
    InvalidCodeError,
    ean13_check_digit,
    normalize,
    normalize_ean13,
)


@pytest.mark.parametrize(
    "first_twelve, expected",
    [("400638133393", 1), ("301762042200", 3), ("000000000000", 0)],
)
def test_check_digit(first_twelve, expected):
    assert ean13_check_digit(first_twelve) == expected


@pytest.mark.parametrize(
    "raw", ["4006381333931", " 4 006381 333931 ", "4006381333931\r\n", "﻿4006381333931"]
)
def test_ean13_is_cleaned(raw):
    assert normalize(raw) == Code("EAN13", "4006381333931")


def test_ean13_with_wrong_key_is_rejected():
    with pytest.raises(InvalidCodeError):
        normalize("4006381333932")


@pytest.mark.parametrize("raw", ["123", "40063813339311", "٤٠٠٦٣٨١٣٣٣٩٣١"])
def test_anything_else_is_a_qr_text(raw):
    assert normalize(raw) == Code("QRCODE", raw)


def test_qr_text_keeps_spaces_and_newlines():
    assert normalize("  Bonjour le monde\nligne 2  ") == Code("QRCODE", "  Bonjour le monde\nligne 2  ")


def test_qr_text_loses_control_characters():
    assert normalize("ab\x00c\x07d") == Code("QRCODE", "abcd")


@pytest.mark.parametrize("raw", ["", "   ", "\x00\n\t"])
def test_empty_value(raw):
    with pytest.raises(EmptyValueError):
        normalize(raw)


def test_qr_length_limit():
    assert normalize("a" * 2000).type == "QRCODE"
    with pytest.raises(InvalidCodeError):
        normalize("a" * 2001)


def test_qr_length_counts_emojis_like_data_access():
    assert normalize("\U0001F600" * 1000).type == "QRCODE"
    with pytest.raises(InvalidCodeError):
        normalize("\U0001F600" * 1001)


def test_normalize_ean13_requires_13_digits():
    with pytest.raises(InvalidCodeError):
        normalize_ean13("12345")
