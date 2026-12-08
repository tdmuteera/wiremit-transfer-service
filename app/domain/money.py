"""Money helpers: cent quantisation and amount parsing for the transfers API."""

from __future__ import annotations  # postpone annotation evaluation

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation  # exact decimal arithmetic

# One cent in USD; all money values are quantised to this scale.
CENT = Decimal("0.01")

# Inclusive lower bound from the Wiremit brief (USD 10.00).
MIN_AMOUNT = Decimal("10.00")

# Inclusive upper bound from the Wiremit brief (USD 1,000.00).
MAX_AMOUNT = Decimal("1000.00")

# This practical is USD-only; kept here so callers share one constant.
CURRENCY = "USD"


def to_money(value: Decimal) -> Decimal:
    """Quantise a Decimal to cents using half-up rounding (customer-friendly)."""

    return value.quantize(CENT, rounding=ROUND_HALF_UP)  # e.g. 3.045 becomes 3.05


def parse_amount(raw: object) -> Decimal:
    """Parse a JSON amount into a Decimal within 10.00..1000.00 with at most 2 decimals.

    Accepts int, str, or float (floats via str() so binary float bits are never fed to Decimal).
    Rejects bool (bool is a subclass of int), empty strings, non-numeric text, NaN/Infinity,
    more than two decimal places, and values outside the brief range.
    """

    if isinstance(raw, bool):  # True/False must not be treated as 1/0
        raise ValueError("amount must be a number")
    if raw is None:  # missing JSON null
        raise ValueError("amount is required")
    if isinstance(raw, (float, int)):  # JSON number or int; bool already rejected above
        text = str(raw)
    elif isinstance(raw, str):  # numeric strings like "100.00"
        text = raw.strip()
        if text == "":  # blank string is not an amount
            raise ValueError("amount must be a number")
    elif isinstance(raw, Decimal):  # already exact
        text = format(raw, "f")
    else:  # unexpected types (list, dict, ...)
        raise ValueError("amount must be a number")

    try:
        amount = Decimal(text)  # parse exact decimal from the text form
    except (InvalidOperation, ValueError) as exc:
        raise ValueError("amount must be a number") from exc

    if not amount.is_finite():  # reject NaN and Infinity
        raise ValueError("amount must be a finite number")

    # Reject more than two decimal places before quantising (10.005 is invalid input).
    exponent = amount.as_tuple().exponent
    if isinstance(exponent, int) and exponent < -2:
        raise ValueError("amount must have at most 2 decimal places")

    amount = to_money(amount)  # normalise to exactly two decimal places

    if amount < MIN_AMOUNT or amount > MAX_AMOUNT:  # brief range, both edges allowed
        raise ValueError("amount must be between 10.00 and 1000.00 USD")

    return amount  # ready for fee calculation and persistence
