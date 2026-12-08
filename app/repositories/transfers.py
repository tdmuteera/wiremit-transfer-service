"""Transfer SQL: insert, get, cancel and list. No business decisions here."""

from __future__ import annotations  # postpone annotation evaluation

from decimal import Decimal  # money parameters
from typing import Any  # connection and row typing

# Shared column list so every query returns the same shape for TransferResponse.
_COLS = "id, customer_id, recipient_id, amount, fee, total, currency, status, created_at, updated_at"

# Prebuilt statements keep user values in %s placeholders only (no f-string SQL).
_INSERT_SQL = (
    "INSERT INTO transfers ("
    "customer_id, recipient_id, amount, fee, total, status, idempotency_key"
    ") VALUES (%s, %s, %s, %s, %s, 'PENDING', %s) "
    "ON CONFLICT (customer_id, idempotency_key) DO NOTHING "
    f"RETURNING {_COLS}"
)
_GET_BY_ID_SQL = f"SELECT {_COLS} FROM transfers WHERE id = %s"
_GET_BY_KEY_SQL = f"SELECT {_COLS} FROM transfers WHERE customer_id = %s AND idempotency_key = %s"
_CANCEL_SQL = (
    "UPDATE transfers SET status = 'CANCELLED', updated_at = now() "
    f"WHERE id = %s AND status = 'PENDING' RETURNING {_COLS}"
)
_LIST_SQL = (
    f"SELECT {_COLS} FROM transfers "
    "WHERE customer_id = %s AND (%s::text IS NULL OR status = %s) "
    "ORDER BY created_at DESC, id DESC"
)


def insert(
    conn: Any,
    *,
    customer_id: int,
    recipient_id: int,
    amount: Decimal,
    fee: Decimal,
    total: Decimal,
    idempotency_key: str | None,
) -> dict[str, Any] | None:
    """Insert a PENDING transfer; return None when an idempotency key conflicts."""

    with conn.cursor() as cur:
        cur.execute(
            _INSERT_SQL,
            (customer_id, recipient_id, amount, fee, total, idempotency_key),
        )
        row = cur.fetchone()
        return dict(row) if row is not None else None  # None means conflict / DO NOTHING


def get_by_id(conn: Any, transfer_id: int) -> dict[str, Any] | None:
    """Load one transfer by id, or None if missing."""

    with conn.cursor() as cur:
        cur.execute(_GET_BY_ID_SQL, (transfer_id,))
        row = cur.fetchone()
        return dict(row) if row is not None else None


def get_by_idempotency_key(conn: Any, customer_id: int, key: str) -> dict[str, Any] | None:
    """Load the transfer previously stored under this customer + idempotency key."""

    with conn.cursor() as cur:
        cur.execute(_GET_BY_KEY_SQL, (customer_id, key))
        row = cur.fetchone()
        return dict(row) if row is not None else None


def cancel_if_pending(conn: Any, transfer_id: int) -> dict[str, Any] | None:
    """Atomically cancel a PENDING transfer; return None if no row matched."""

    with conn.cursor() as cur:
        cur.execute(_CANCEL_SQL, (transfer_id,))
        row = cur.fetchone()
        return dict(row) if row is not None else None


def list_for_customer(conn: Any, customer_id: int, status: str | None) -> list[dict[str, Any]]:
    """List a customer's transfers newest first; optional status filter is parameterised."""

    with conn.cursor() as cur:
        cur.execute(_LIST_SQL, (customer_id, status, status))  # never concatenate status into SQL
        return [dict(row) for row in cur.fetchall()]
