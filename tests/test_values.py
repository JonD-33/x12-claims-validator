"""Amounts, dates, times, NPIs and ICD-10 codes, including the boundary values."""

from datetime import date
from decimal import Decimal

import pytest

from x12validator import values


@pytest.mark.parametrize("text, expected", [
    ("150", Decimal("150")), ("150.00", Decimal("150.00")), ("-12.5", Decimal("-12.5")),
    (".75", Decimal(".75")), ("0", Decimal("0")),
])
def test_valid_amounts(text, expected):
    assert values.amount(text) == expected


@pytest.mark.parametrize("text", ["", "1,000", "$150", "12.5.0", "abc", "1e3", "+5"])
def test_invalid_amounts(text):
    assert values.amount(text) is None


def test_decimal_avoids_float_rounding():
    assert values.amount("0.1") + values.amount("0.2") == values.amount("0.3")


def test_money_format():
    assert values.money(Decimal("110")) == "110.00"


@pytest.mark.parametrize("text, expected", [
    ("20260115", date(2026, 1, 15)),
    ("20000229", date(2000, 2, 29)),     # leap day in a leap year
    ("20241231", date(2024, 12, 31)),
])
def test_real_dates(text, expected):
    assert values.ccyymmdd(text) == expected


@pytest.mark.parametrize("text", ["19990229", "20260231", "20261301", "20260100", "2026011", "2026-01-15", ""])
def test_not_real_dates(text):
    assert values.ccyymmdd(text) is None


def test_isa_short_date():
    assert values.yymmdd("260115") == date(2026, 1, 15)
    assert values.yymmdd("261315") is None
    assert values.yymmdd("20260115") is None


def test_date_ranges():
    assert values.date_range("20260105-20260107") == (date(2026, 1, 5), date(2026, 1, 7))
    assert values.date_range("20260105-20260105") == (date(2026, 1, 5), date(2026, 1, 5))
    assert values.date_range("20260107-20260105") is None      # ends before it starts
    assert values.date_range("20260105") is None
    assert values.date_range("20260105-20260230") is None


@pytest.mark.parametrize("text", ["0000", "1200", "2359", "235959", "12000050"])
def test_real_times(text):
    assert values.time_ok(text)


@pytest.mark.parametrize("text", ["2400", "1260", "120", "12:00", "123060", ""])
def test_not_real_times(text):
    assert not values.time_ok(text)


@pytest.mark.parametrize("npi", ["1234567893", "1234567802", "1987654328"])
def test_valid_npis(npi):
    assert values.npi_ok(npi)


@pytest.mark.parametrize("npi", [
    "1234567890",      # wrong check digit
    "1234567894",      # off by one
    "123456789",       # 9 digits
    "12345678930",     # 11 digits
    "12345A7893",      # a letter
    "",
])
def test_invalid_npis(npi):
    assert not values.npi_ok(npi)


@pytest.mark.parametrize("code", ["J0300", "R509", "E119", "M545", "S72001A", "J069"])
def test_valid_icd10(code):
    assert values.icd10_ok(code)


@pytest.mark.parametrize("code", ["J03.00", "j0300", "0300", "JJ300", "J0", "S72001AB", ""])
def test_invalid_icd10(code):
    assert not values.icd10_ok(code)
