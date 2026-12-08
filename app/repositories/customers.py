"""Customer lookups used by the transfer service."""

from __future__ import annotations  # postpone annotation evaluation

from typing import Any  # connection duck typing

# Columns are not needed beyond existence checks for customers.


def exists(conn: Any, customer_id: int) -> bool:
    """Return True when a customer with this id exists."""

    with conn.cursor() as cur:
        cur.execute("SELECT 1 FROM customers WHERE id = %s", (customer_id,))  # parameterised
        return cur.fetchone() is not None  # True if a row was found
