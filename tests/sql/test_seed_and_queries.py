"""Prove seed data meets the brief and that the three queries behave correctly."""

from __future__ import annotations  # postpone annotation evaluation

from collections import defaultdict  # group seeded rows in Python for expected totals
from datetime import UTC, datetime  # compare ages and month bounds
from decimal import ROUND_HALF_UP, Decimal  # exact money comparisons with half-up cents
from zoneinfo import ZoneInfo  # Africa/Harare calendar month for query (b)

import psycopg  # database driver
import pytest  # markers

from tests.conftest import load_named_queries  # split queries.sql by -- name: markers

HARARE = ZoneInfo("Africa/Harare")  # timezone used for "this month" in the brief assumptions


@pytest.mark.sql
def test_seed_meets_brief_minimums(seeded_db: psycopg.Connection) -> None:
    """Seed has at least 3 customers, 4 recipients, 10 transfers and all four statuses."""

    with seeded_db.cursor() as cur:
        cur.execute("SELECT count(*) FROM customers")
        customers = int(cur.fetchone()[0])  # type: ignore[index]
        cur.execute("SELECT count(*) FROM recipients")
        recipients = int(cur.fetchone()[0])  # type: ignore[index]
        cur.execute("SELECT count(*) FROM transfers")
        transfers = int(cur.fetchone()[0])  # type: ignore[index]
        cur.execute("SELECT DISTINCT status FROM transfers")
        statuses = {row[0] for row in cur.fetchall()}

    assert customers >= 3  # brief minimum
    assert recipients >= 4  # brief minimum
    assert transfers >= 10  # brief minimum
    assert statuses == {"PENDING", "PAID", "FAILED", "CANCELLED"}  # all four present


@pytest.mark.sql
def test_seeded_fees_and_totals_match_sql_rule(seeded_db: psycopg.Connection) -> None:
    """Every seeded fee equals GREATEST(2.00, ROUND(amount * 0.03, 2)) and total = amount + fee."""

    with seeded_db.cursor() as cur:
        cur.execute("SELECT amount, fee, total FROM transfers")
        rows = cur.fetchall()

    for amount, fee, total in rows:
        expected_fee = max(
            Decimal("2.00"),
            (amount * Decimal("0.03")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
        )
        # PostgreSQL ROUND on numeric matches ROUND_HALF_UP for these positive amounts.
        assert fee == expected_fee  # seed fee formula matches
        assert total == amount + fee  # total invariant holds


@pytest.mark.sql
def test_query_a_pending_older_than_one_hour(seeded_db: psycopg.Connection) -> None:
    """Query (a) returns only PENDING rows older than 1 hour and excludes the 10-minute row."""

    sql = load_named_queries()["pending_older_than_1_hour"]
    with seeded_db.cursor() as cur:
        cur.execute(sql)
        rows = cur.fetchall()
        # Columns: id, customer_name, recipient_name, amount, fee, total, created_at, age
        cur.execute(
            """
            SELECT id, created_at
            FROM transfers
            WHERE status = 'PENDING' AND created_at > now() - interval '1 hour'
            """
        )
        fresh_pending_ids = {row[0] for row in cur.fetchall()}

    assert rows  # seed includes at least two old PENDING transfers
    returned_ids = {row[0] for row in rows}
    assert returned_ids.isdisjoint(fresh_pending_ids)  # 10-minute PENDING must be absent
    created_ats = [row[6] for row in rows]
    assert created_ats == sorted(created_ats)  # oldest first


@pytest.mark.sql
def test_query_b_monthly_totals_match_python_expectation(seeded_db: psycopg.Connection) -> None:
    """Query (b) matches a Python recomputation of PENDING/PAID rows in the Harare month."""

    sql = load_named_queries()["monthly_totals_per_customer"]
    now_utc = datetime.now(tz=UTC)
    month_start_harare = now_utc.astimezone(HARARE).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    # Convert month start back to an aware UTC instant comparable to TIMESTAMPTZ values.
    month_start = month_start_harare.astimezone(UTC)
    if month_start_harare.month == 12:
        next_month = month_start_harare.replace(year=month_start_harare.year + 1, month=1)
    else:
        next_month = month_start_harare.replace(month=month_start_harare.month + 1)
    month_end = next_month.astimezone(UTC)

    with seeded_db.cursor() as cur:
        cur.execute(
            """
            SELECT c.id, c.full_name, t.amount, t.fee, t.status, t.created_at
            FROM transfers t
            JOIN customers c ON c.id = t.customer_id
            """
        )
        seeded = cur.fetchall()
        cur.execute(sql)
        actual = cur.fetchall()

    totals: dict[tuple[int, str], list[Decimal]] = defaultdict(lambda: [Decimal("0"), Decimal("0"), Decimal("0")])
    for customer_id, name, amount, fee, status, created_at in seeded:
        if status not in {"PENDING", "PAID"}:
            continue  # FAILED and CANCELLED excluded by policy
        created = created_at if created_at.tzinfo else created_at.replace(tzinfo=UTC)
        if not (month_start <= created < month_end):
            continue  # last-month rows must be excluded
        key = (int(customer_id), str(name))
        totals[key][0] += 1  # count
        totals[key][1] += amount  # sum amount
        totals[key][2] += fee  # sum fee

    expected = [(cid, name, int(vals[0]), vals[1], vals[2]) for (cid, name), vals in totals.items()]
    expected.sort(key=lambda row: (-row[3], row[1]))  # amount DESC, name ASC

    assert len(actual) == len(expected)  # same number of customer groups
    for got, want in zip(actual, expected, strict=True):
        assert got[0] == want[0]  # customer id
        assert got[1] == want[1]  # customer name
        assert int(got[2]) == want[2]  # transfer count
        assert got[3] == want[3]  # total amount
        assert got[4] == want[4]  # total fees


@pytest.mark.sql
def test_query_c_customers_without_transfers(seeded_db: psycopg.Connection) -> None:
    """Query (c) returns exactly the customer who was seeded with no transfers."""

    sql = load_named_queries()["customers_without_transfers"]
    with seeded_db.cursor() as cur:
        cur.execute(sql)
        rows = cur.fetchall()

    assert len(rows) == 1  # only Nyasha has no transfers
    assert rows[0][1] == "Nyasha Chikore"  # full_name column
    assert rows[0][2] == "nyasha.chikore@example.com"  # email column
