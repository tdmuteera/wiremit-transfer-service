"""Prove that schema.sql rejects invalid money, status and ownership rows."""

from __future__ import annotations  # postpone annotation evaluation

from decimal import Decimal  # exact money values in inserts

import psycopg  # database driver
import pytest  # markers and raises helpers
from psycopg import errors  # typed PostgreSQL error classes


def _insert_customer(conn: psycopg.Connection, email: str = "alice@example.com") -> int:
    """Insert one customer and return its id."""

    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO customers (full_name, email) VALUES (%s, %s) RETURNING id",
            ("Alice Example", email),
        )
        row = cur.fetchone()  # newly created customer
        assert row is not None  # insert must return an id
        return int(row[0])  # customer primary key


def _insert_recipient(conn: psycopg.Connection, customer_id: int, name: str = "Bob Payee") -> int:
    """Insert one recipient for the given customer and return its id."""

    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO recipients (customer_id, full_name, phone_number) VALUES (%s, %s, %s) RETURNING id",
            (customer_id, name, "+263771111111"),
        )
        row = cur.fetchone()
        assert row is not None
        return int(row[0])


def _insert_transfer(
    conn: psycopg.Connection,
    *,
    customer_id: int,
    recipient_id: int,
    amount: Decimal,
    fee: Decimal,
    total: Decimal,
    status: str = "PENDING",
    idempotency_key: str | None = None,
) -> None:
    """Insert a transfer row (may raise when a constraint fires)."""

    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO transfers (
                customer_id, recipient_id, amount, fee, total, status, idempotency_key
            ) VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (customer_id, recipient_id, amount, fee, total, status, idempotency_key),
        )


@pytest.mark.sql
def test_invalid_status_is_rejected(db_conn: psycopg.Connection) -> None:
    """Status values outside the four brief values must hit transfers_status_check."""

    customer_id = _insert_customer(db_conn)
    recipient_id = _insert_recipient(db_conn, customer_id)
    with pytest.raises(errors.CheckViolation) as exc_info:
        _insert_transfer(
            db_conn,
            customer_id=customer_id,
            recipient_id=recipient_id,
            amount=Decimal("100.00"),
            fee=Decimal("3.00"),
            total=Decimal("103.00"),
            status="DONE",  # not in the allowed set
        )
    assert exc_info.value.diag.constraint_name == "transfers_status_check"  # named constraint fires


@pytest.mark.sql
@pytest.mark.parametrize(
    ("amount", "should_pass"),
    [
        (Decimal("9.99"), False),  # just below the minimum
        (Decimal("10.00"), True),  # inclusive lower edge
        (Decimal("1000.00"), True),  # inclusive upper edge
        (Decimal("1000.01"), False),  # just above the maximum
    ],
)
def test_amount_range_edges(db_conn: psycopg.Connection, amount: Decimal, should_pass: bool) -> None:
    """Amount CHECK accepts 10.00 and 1000.00 and rejects the neighbours."""

    customer_id = _insert_customer(db_conn, email=f"amt-{amount}@example.com")
    recipient_id = _insert_recipient(db_conn, customer_id, name=f"Payee {amount}")
    fee = Decimal("2.00") if amount <= Decimal("66.66") else (amount * Decimal("0.03")).quantize(Decimal("0.01"))
    # Keep fee legal for the fee CHECK even when amount itself is out of range.
    if fee < Decimal("2.00"):
        fee = Decimal("2.00")
    total = amount + fee
    if should_pass:
        _insert_transfer(
            db_conn,
            customer_id=customer_id,
            recipient_id=recipient_id,
            amount=amount,
            fee=fee,
            total=total,
        )
        db_conn.commit()  # prove the row persisted
    else:
        with pytest.raises(errors.CheckViolation) as exc_info:
            _insert_transfer(
                db_conn,
                customer_id=customer_id,
                recipient_id=recipient_id,
                amount=amount,
                fee=fee,
                total=total,
            )
        assert exc_info.value.diag.constraint_name == "transfers_amount_range_check"


@pytest.mark.sql
def test_total_must_equal_amount_plus_fee(db_conn: psycopg.Connection) -> None:
    """transfers_total_matches_check rejects a drifted total."""

    customer_id = _insert_customer(db_conn)
    recipient_id = _insert_recipient(db_conn, customer_id)
    with pytest.raises(errors.CheckViolation) as exc_info:
        _insert_transfer(
            db_conn,
            customer_id=customer_id,
            recipient_id=recipient_id,
            amount=Decimal("100.00"),
            fee=Decimal("3.00"),
            total=Decimal("999.00"),  # deliberately wrong
        )
    assert exc_info.value.diag.constraint_name == "transfers_total_matches_check"


@pytest.mark.sql
def test_fee_below_minimum_is_rejected(db_conn: psycopg.Connection) -> None:
    """Fee 1.99 must hit transfers_fee_minimum_check."""

    customer_id = _insert_customer(db_conn)
    recipient_id = _insert_recipient(db_conn, customer_id)
    with pytest.raises(errors.CheckViolation) as exc_info:
        _insert_transfer(
            db_conn,
            customer_id=customer_id,
            recipient_id=recipient_id,
            amount=Decimal("10.00"),
            fee=Decimal("1.99"),
            total=Decimal("11.99"),
        )
    assert exc_info.value.diag.constraint_name == "transfers_fee_minimum_check"


@pytest.mark.sql
def test_transfer_to_another_customers_recipient_is_rejected(db_conn: psycopg.Connection) -> None:
    """Composite FK blocks sending to a recipient owned by a different customer."""

    owner_id = _insert_customer(db_conn, email="owner@example.com")
    other_id = _insert_customer(db_conn, email="other@example.com")
    foreign_recipient = _insert_recipient(db_conn, owner_id, name="Owned By Alice")
    with pytest.raises(errors.ForeignKeyViolation) as exc_info:
        _insert_transfer(
            db_conn,
            customer_id=other_id,  # different customer
            recipient_id=foreign_recipient,  # recipient belongs to owner_id
            amount=Decimal("100.00"),
            fee=Decimal("3.00"),
            total=Decimal("103.00"),
        )
    assert exc_info.value.diag.constraint_name == "transfers_recipient_belongs_to_customer_fk"  # composite FK name


@pytest.mark.sql
def test_duplicate_idempotency_key_rejected_but_nulls_allowed(db_conn: psycopg.Connection) -> None:
    """UNIQUE (customer_id, idempotency_key) rejects duplicates; NULL keys do not collide."""

    customer_id = _insert_customer(db_conn)
    recipient_id = _insert_recipient(db_conn, customer_id)
    _insert_transfer(
        db_conn,
        customer_id=customer_id,
        recipient_id=recipient_id,
        amount=Decimal("100.00"),
        fee=Decimal("3.00"),
        total=Decimal("103.00"),
        idempotency_key="abc-1",
    )
    db_conn.commit()  # keep customer, recipient and first transfer after the conflict attempt
    with pytest.raises(errors.UniqueViolation) as exc_info:
        _insert_transfer(
            db_conn,
            customer_id=customer_id,
            recipient_id=recipient_id,
            amount=Decimal("50.00"),
            fee=Decimal("2.00"),
            total=Decimal("52.00"),
            idempotency_key="abc-1",  # same key for same customer
        )
    assert exc_info.value.diag.constraint_name == "transfers_customer_id_idempotency_key_key"
    db_conn.rollback()  # clear only the failed duplicate insert
    # Two transfers with NULL keys must both succeed (NULL does not equal NULL in UNIQUE).
    _insert_transfer(
        db_conn,
        customer_id=customer_id,
        recipient_id=recipient_id,
        amount=Decimal("100.00"),
        fee=Decimal("3.00"),
        total=Decimal("103.00"),
        idempotency_key=None,
    )
    _insert_transfer(
        db_conn,
        customer_id=customer_id,
        recipient_id=recipient_id,
        amount=Decimal("50.00"),
        fee=Decimal("2.00"),
        total=Decimal("52.00"),
        idempotency_key=None,
    )
    db_conn.commit()  # both NULL-key rows persisted


@pytest.mark.sql
def test_duplicate_email_is_rejected(db_conn: psycopg.Connection) -> None:
    """customers_email_key rejects a second customer with the same email."""

    _insert_customer(db_conn, email="dup@example.com")
    with pytest.raises(errors.UniqueViolation) as exc_info:
        _insert_customer(db_conn, email="dup@example.com")
    assert exc_info.value.diag.constraint_name == "customers_email_key"
