"""Small helpers that read X12 values: amounts, dates, times and NPIs."""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal, InvalidOperation

# X12 "R" (decimal) values: 150, 150.00, -12.5, .75 -- no thousands separators, no currency sign.
_AMOUNT = re.compile(r"^-?(\d+(\.\d*)?|\.\d+)$")


def amount(value: str) -> Decimal | None:
    """Return the value as a Decimal, or None if it is not a valid X12 amount.

    Decimal is used instead of float so that 0.1 + 0.2 really equals 0.3
    when we add up claim lines.
    """
    if not _AMOUNT.match(value):
        return None
    try:
        return Decimal(value)
    except InvalidOperation:  # pragma: no cover - the regex already guards this
        return None


def money(value: Decimal) -> str:
    """Format an amount for a message, always with two decimals."""
    return f"{value:.2f}"


def ccyymmdd(value: str) -> date | None:
    """Return the date in a CCYYMMDD value (``20260115``), or None if it is not a real date."""
    if not re.fullmatch(r"\d{8}", value):
        return None
    try:
        return date(int(value[:4]), int(value[4:6]), int(value[6:]))
    except ValueError:
        return None


def yymmdd(value: str) -> date | None:
    """Return the date in the ISA's 6-digit YYMMDD value (``260115``)."""
    return ccyymmdd("20" + value) if re.fullmatch(r"\d{6}", value) else None


def date_range(value: str) -> tuple[date, date] | None:
    """Return (start, end) for an RD8 range like ``20260110-20260112``, or None if invalid."""
    parts = value.split("-")
    if len(parts) != 2:
        return None
    start, end = ccyymmdd(parts[0]), ccyymmdd(parts[1])
    if start is None or end is None or end < start:
        return None
    return start, end


def time_ok(value: str) -> bool:
    """HHMM, HHMMSS or HHMMSSd..d with a real hour and minute."""
    if not re.fullmatch(r"\d{4}(\d{2}\d{0,2})?", value):
        return False
    hour, minute = int(value[:2]), int(value[2:4])
    second = int(value[4:6]) if len(value) >= 6 else 0
    return hour < 24 and minute < 60 and second < 60


def npi_ok(value: str) -> bool:
    """Check a 10-digit National Provider Identifier with its check digit.

    The last digit of an NPI is a Luhn check digit (the same idea used on credit
    cards). CMS computes it as if the number started with the prefix 80840, so
    we put that prefix in front and run a normal Luhn check over all 15 digits.
    """
    if not re.fullmatch(r"\d{10}", value):
        return False
    digits = [int(d) for d in "80840" + value]
    total = 0
    # Walk from the right. Every second digit (starting with the one left of the
    # check digit) is doubled, and 9 is subtracted if the result is over 9.
    for index, digit in enumerate(reversed(digits)):
        if index % 2 == 1:
            digit *= 2
            if digit > 9:
                digit -= 9
        total += digit
    return total % 10 == 0


# ICD-10-CM diagnosis code as sent in X12: no decimal point, 3 to 7 characters,
# a letter, a digit, then letters or digits. For example J0300 (strep throat) or E119.
_ICD10 = re.compile(r"^[A-Z][0-9][0-9A-Z]{1,5}$")


def icd10_ok(value: str) -> bool:
    return bool(_ICD10.match(value))
