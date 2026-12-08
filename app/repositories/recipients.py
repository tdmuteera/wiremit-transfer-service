"""Recipient ownership checks used by the transfer service."""

from __future__ import annotations  # postpone annotation evaluation

from typing import Any  # connection duck typing


def belongs_to_customer(conn: Any, recipient_id: int, customer_id: int) -> bool:
    """Return True when the recipient exists and is owned by the customer."""

    with conn.cursor() as cur:
        cur.execute(
            "SELECT 1 FROM recipients WHERE id = %s AND customer_id = %s",
            (recipient_id, customer_id),  # both sides of the ownership check
        )
        return cur.fetchone() is not None
