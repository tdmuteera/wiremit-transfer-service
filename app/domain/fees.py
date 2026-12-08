"""Wiremit transfer fee calculation.

The brief included this buggy colleague function:

    def calculate_fee(amount):
        fee = amount * 0.3
        if fee < 2:
            fee == 2
        return round(fee)

Bugs fixed here (each covered by tests):
1. Wrong rate: 0.3 is 30%, not 3%.
2. Comparison instead of assignment: ``fee == 2`` never applies the minimum.
3. Rounds to whole dollars: ``round(fee)`` drops cents.
4. Binary floats for money: float cannot represent most cent values exactly.
5. Banker's rounding: Python ``round`` half-to-even (101.5*0.03 → 3.04); customers expect half-up (3.05).
6. No input validation: negatives, None, strings, NaN or booleans behave unpredictably.
7. No types or contract: unclear whether int, float or money comes back.

Rounding policy: compute 3% with Decimal, quantise to cents with ROUND_HALF_UP, then apply the
USD 2.00 minimum. This function does not enforce the 10..1000 amount range (that is parse_amount)
so it stays reusable for pure fee maths.
"""

from __future__ import annotations  # postpone annotation evaluation

from decimal import Decimal  # exact money arithmetic (never float)

from app.domain.money import to_money  # shared cent scale and half-up helper

# Exact 3% fee rate from the Wiremit brief (not 0.3 / 30%).
FEE_RATE = Decimal("0.03")

# Minimum fee of USD 2.00 from the brief.
MINIMUM_FEE = Decimal("2.00")


def calculate_fee(amount: Decimal) -> Decimal:
    """Return the Wiremit fee for a principal amount already expressed as Decimal money.

    Raises TypeError for non-Decimal inputs (including int/float/bool/str) and ValueError for
    non-finite or negative amounts. Does not check the 10..1000 business range.
    """

    if isinstance(amount, bool) or not isinstance(amount, Decimal):  # bool is a subclass of int
        raise TypeError("amount must be a Decimal")
    if not amount.is_finite():  # NaN / Infinity are not money
        raise ValueError("amount must be a finite number")
    if amount < Decimal("0"):  # negative principals are never valid here
        raise ValueError("amount must not be negative")

    raw_fee = amount * FEE_RATE  # exact 3% in decimal arithmetic
    fee = to_money(raw_fee)  # half-up to cents (fixes banker's rounding and float issues)
    return max(fee, MINIMUM_FEE)  # small transfers still pay the USD 2.00 floor


def calculate_total(amount: Decimal) -> Decimal:
    """Return amount plus fee, quantised to cents."""

    return to_money(amount + calculate_fee(amount))  # customer pays principal + fee
