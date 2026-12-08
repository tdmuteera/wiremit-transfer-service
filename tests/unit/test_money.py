"""Tests for parse_amount: accepts good shapes and rejects invalid money input."""

from __future__ import annotations  # postpone annotation evaluation

from decimal import Decimal  # expected parsed values

import pytest  # parametrize and raises

from app.domain.money import parse_amount  # under test


@pytest.mark.unit
@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("10", Decimal("10.00")),
        (10, Decimal("10.00")),
        ("10.00", Decimal("10.00")),
        (1000, Decimal("1000.00")),
        ("1000.00", Decimal("1000.00")),
        (100.1, Decimal("100.10")),  # JSON float via str() → no binary drift
    ],
)
def test_parse_amount_accepts_valid_values(raw: object, expected: Decimal) -> None:
    """Valid ints, strings and JSON floats parse to two-decimal Decimals."""

    assert parse_amount(raw) == expected  # normalised money value


@pytest.mark.unit
@pytest.mark.parametrize(
    ("raw", "fragment"),
    [
        ("9.99", "between 10.00 and 1000.00"),
        ("1000.01", "between 10.00 and 1000.00"),
        ("10.005", "at most 2 decimal places"),
        ("abc", "must be a number"),
        ("", "must be a number"),
        (True, "must be a number"),
        ("NaN", "finite"),
        ("Infinity", "finite"),
        (-50, "between 10.00 and 1000.00"),
    ],
)
def test_parse_amount_rejects_invalid_values(raw: object, fragment: str) -> None:
    """Invalid amounts raise ValueError with a clear human message."""

    with pytest.raises(ValueError) as exc_info:
        parse_amount(raw)
    assert fragment in str(exc_info.value)  # message names the rule that failed
