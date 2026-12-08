"""Property-based tests for calculate_fee invariants across many amounts."""

from __future__ import annotations  # postpone annotation evaluation

from decimal import ROUND_HALF_UP, Decimal  # exact reference fee

import pytest  # marker
from hypothesis import given  # property-based testing
from hypothesis import strategies as st

from app.domain.fees import MINIMUM_FEE, calculate_fee, calculate_total  # under test
from app.domain.money import CENT  # cent scale

amounts = st.decimals(
    min_value=Decimal("10.00"),
    max_value=Decimal("1000.00"),
    places=2,
    allow_nan=False,
    allow_infinity=False,
)


@pytest.mark.unit
@given(amount=amounts)
def test_fee_always_between_floor_and_ceiling(amount: Decimal) -> None:
    """Fee is always at least 2.00 and at most 30.00 inside the brief amount range."""

    fee = calculate_fee(amount)
    assert fee >= MINIMUM_FEE  # floor always applied
    assert fee <= Decimal("30.00")  # 3% of 1000.00


@pytest.mark.unit
@given(amount=amounts)
def test_fee_always_has_two_decimal_places(amount: Decimal) -> None:
    """Every fee is quantised to cents."""

    assert calculate_fee(amount).as_tuple().exponent == -2  # exactly two decimals


@pytest.mark.unit
@given(amount=amounts)
def test_fee_close_to_exact_three_percent_with_floor(amount: Decimal) -> None:
    """Fee stays within half a cent of max(2.00, amount * 0.03) computed with Decimal."""

    exact = max(MINIMUM_FEE, (amount * Decimal("0.03")).quantize(CENT, rounding=ROUND_HALF_UP))
    fee = calculate_fee(amount)
    assert abs(fee - exact) <= Decimal("0.005")  # never more than half a cent away
    assert fee == exact  # with the same policy they should be identical


@pytest.mark.unit
@given(a=amounts, b=amounts)
def test_fee_is_monotonic(a: Decimal, b: Decimal) -> None:
    """Larger amounts never pay a smaller fee."""

    low, high = (a, b) if a <= b else (b, a)
    assert calculate_fee(low) <= calculate_fee(high)  # monotonic non-decreasing


@pytest.mark.unit
@given(amount=amounts)
def test_total_equals_amount_plus_fee(amount: Decimal) -> None:
    """calculate_total matches amount + calculate_fee exactly."""

    assert calculate_total(amount) == amount + calculate_fee(amount)  # exact identity


@pytest.mark.unit
@given(
    amount=st.decimals(
        min_value=Decimal("10.00"), max_value=Decimal("66.83"), places=2, allow_nan=False, allow_infinity=False
    )
)
def test_amounts_up_to_66_83_pay_exactly_floor(amount: Decimal) -> None:
    """Amounts up to 66.83 always pay exactly USD 2.00."""

    assert calculate_fee(amount) == Decimal("2.00")  # still on the floor


@pytest.mark.unit
@given(
    amount=st.decimals(
        min_value=Decimal("66.84"), max_value=Decimal("1000.00"), places=2, allow_nan=False, allow_infinity=False
    )
)
def test_amounts_from_66_84_pay_more_than_floor(amount: Decimal) -> None:
    """Amounts from 66.84 always pay more than the USD 2.00 floor."""

    assert calculate_fee(amount) > Decimal("2.00")  # 3% path after rounding
