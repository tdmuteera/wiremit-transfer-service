"""Unit tests for calculate_fee: brief table, boundaries, types and original bugs."""

from __future__ import annotations  # postpone annotation evaluation

from decimal import Decimal  # exact expected values

import pytest  # parametrize and raises

from app.domain.fees import calculate_fee, calculate_total  # functions under test


def _original_calculate_fee(amount):  # noqa: ANN001, ANN202
    """Exact buggy function from the brief, kept to prove the bugs were real."""

    fee = amount * 0.3  # wrong rate: 30% instead of 3%
    if fee < 2:
        fee == 2  # noqa: B015  # pointless comparison: the minimum is never applied
    return round(fee)  # rounds to whole dollars and uses banker's rounding


@pytest.mark.unit
@pytest.mark.parametrize(
    ("amount", "expected"),
    [
        (Decimal("10.00"), Decimal("2.00")),  # floor applies
        (Decimal("50.00"), Decimal("2.00")),  # floor applies
        (Decimal("66.67"), Decimal("2.00")),  # 3% is 2.0001 → 2.00
        (Decimal("100.00"), Decimal("3.00")),  # plain 3%
        (Decimal("1000.00"), Decimal("30.00")),  # upper edge
    ],
)
def test_brief_fee_table(amount: Decimal, expected: Decimal) -> None:
    """Exact brief examples must match, each with exactly two decimal places."""

    fee = calculate_fee(amount)
    assert fee == expected  # matches the table in the brief
    assert fee.as_tuple().exponent == -2  # always two decimal places


@pytest.mark.unit
@pytest.mark.parametrize(
    ("amount", "expected"),
    [
        (Decimal("66.66"), Decimal("2.00")),  # still on the floor
        (Decimal("66.83"), Decimal("2.00")),  # 2.0049 rounds down to 2.00 then floor
        (Decimal("66.84"), Decimal("2.01")),  # first amount whose 3% exceeds 2.00 after rounding
        (Decimal("101.50"), Decimal("3.05")),  # half-up where banker's rounding would give 3.04
        (Decimal("999.99"), Decimal("30.00")),  # just below the max amount
        (Decimal("500.00"), Decimal("15.00")),  # mid-range 3%
    ],
)
def test_extra_fee_boundaries(amount: Decimal, expected: Decimal) -> None:
    """Extra boundaries prove rounding and the floor transition."""

    assert calculate_fee(amount) == expected  # boundary matches expected fee


@pytest.mark.unit
def test_zero_amount_still_pays_floor() -> None:
    """calculate_fee itself is range-agnostic; zero still hits the USD 2.00 floor."""

    assert calculate_fee(Decimal("0")) == Decimal("2.00")  # floor without parse_amount


@pytest.mark.unit
@pytest.mark.parametrize("bad", [0.0, 10, "10", None, True])
def test_calculate_fee_rejects_non_decimal(bad: object) -> None:
    """Non-Decimal inputs raise TypeError (including bool)."""

    with pytest.raises(TypeError):
        calculate_fee(bad)  # type: ignore[arg-type]


@pytest.mark.unit
@pytest.mark.parametrize(
    "bad",
    [Decimal("-1.00"), Decimal("NaN"), Decimal("Infinity")],
)
def test_calculate_fee_rejects_negative_and_non_finite(bad: Decimal) -> None:
    """Negative and non-finite Decimals raise ValueError."""

    with pytest.raises(ValueError):
        calculate_fee(bad)


@pytest.mark.unit
@pytest.mark.parametrize(
    ("amount", "expected_fee"),
    [
        (Decimal("10.00"), Decimal("2.00")),
        (Decimal("50.00"), Decimal("2.00")),
        (Decimal("66.67"), Decimal("2.00")),
        (Decimal("100.00"), Decimal("3.00")),
        (Decimal("1000.00"), Decimal("30.00")),
    ],
)
def test_original_buggy_function_disagrees_on_every_brief_row(amount: Decimal, expected_fee: Decimal) -> None:
    """Regression: the original function gets every brief example wrong."""

    buggy = _original_calculate_fee(float(amount))  # original accepted floats
    assert buggy != float(expected_fee)  # proves the bugs were real, not assumed
    assert calculate_fee(amount) == expected_fee  # fixed function matches the table


@pytest.mark.unit
@pytest.mark.parametrize(
    ("amount", "expected_total"),
    [
        (Decimal("100.00"), Decimal("103.00")),
        (Decimal("10.00"), Decimal("12.00")),
        (Decimal("1000.00"), Decimal("1030.00")),
    ],
)
def test_calculate_total(amount: Decimal, expected_total: Decimal) -> None:
    """Total is amount plus fee for the common demo amounts."""

    assert calculate_total(amount) == expected_total  # customer pays amount + fee
