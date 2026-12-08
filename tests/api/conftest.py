"""API test fixtures: TestClient against the test database with builders."""

from __future__ import annotations  # postpone annotation evaluation

from collections.abc import Iterator  # fixture generator types
from datetime import UTC, datetime, timedelta  # stamp transfers for ordering tests
from decimal import Decimal  # seed amounts
from typing import Any  # builder return typing

import psycopg  # direct inserts for fixture data
import pytest  # fixtures
from fastapi.testclient import TestClient  # sync client that runs the lifespan
from psycopg.rows import dict_row  # readable inserts

from app.config import Settings
from app.domain.fees import calculate_fee  # keep fixture fees consistent with domain
from app.main import create_app


@pytest.fixture
def api_settings(settings: Settings) -> Settings:
    """Point the app at the test database on the same host/port."""

    return Settings(
        db_host=settings.db_host,
        db_port=settings.db_port,
        db_name=settings.test_db_name,  # API under test uses wiremit_test
        db_user=settings.db_user,
        db_password=settings.db_password,
        test_db_name=settings.test_db_name,
        log_level="WARNING",
        db_connect_timeout_seconds=settings.db_connect_timeout_seconds,
        db_pool_min_size=1,
        db_pool_max_size=5,
    )


@pytest.fixture
def client(api_settings: Settings, schema_db: str) -> Iterator[TestClient]:
    """Build the app and open a TestClient so lifespan starts the pool."""

    _ = schema_db  # ensure Task 1 schema exists before the pool opens
    app = create_app(api_settings)
    with TestClient(app) as test_client:  # lifespan runs enter/exit
        yield test_client


@pytest.fixture
def db_url(settings: Settings, schema_db: str) -> str:
    """Connection string for builders that insert rows outside the API."""

    return settings.conninfo(dbname=schema_db)


@pytest.fixture
def seeded_api(client: TestClient, db_url: str) -> dict[str, Any]:
    """Insert two customers and recipients, truncating first for isolation."""

    with psycopg.connect(db_url, row_factory=dict_row) as conn:
        with conn.cursor() as cur:
            cur.execute("TRUNCATE TABLE transfers, recipients, customers RESTART IDENTITY CASCADE")
            cur.execute(
                "INSERT INTO customers (full_name, email) VALUES (%s, %s) RETURNING id",
                ("Api Customer One", "api.one@example.com"),
            )
            customer_one = int(cur.fetchone()["id"])
            cur.execute(
                "INSERT INTO customers (full_name, email) VALUES (%s, %s) RETURNING id",
                ("Api Customer Two", "api.two@example.com"),
            )
            customer_two = int(cur.fetchone()["id"])
            cur.execute(
                "INSERT INTO recipients (customer_id, full_name, phone_number) VALUES (%s, %s, %s) RETURNING id",
                (customer_one, "Api Recipient One", "+263770000001"),
            )
            recipient_one = int(cur.fetchone()["id"])
            cur.execute(
                "INSERT INTO recipients (customer_id, full_name, phone_number) VALUES (%s, %s, %s) RETURNING id",
                (customer_two, "Api Recipient Two", "+263770000002"),
            )
            recipient_two = int(cur.fetchone()["id"])
            # Second recipient for customer one so list filters have more than one row owner.
            cur.execute(
                "INSERT INTO recipients (customer_id, full_name, phone_number) VALUES (%s, %s, %s) RETURNING id",
                (customer_one, "Api Recipient One B", "+263770000003"),
            )
            recipient_one_b = int(cur.fetchone()["id"])
        conn.commit()

    _ = client  # ensure the app pool is open against the same test database
    return {
        "customer_one": customer_one,
        "customer_two": customer_two,
        "recipient_one": recipient_one,
        "recipient_one_b": recipient_one_b,
        "recipient_two": recipient_two,
        "db_url": db_url,
    }


def make_transfer(
    db_url: str,
    *,
    customer_id: int,
    recipient_id: int,
    amount: Decimal = Decimal("100.00"),
    status: str = "PENDING",
    created_at: datetime | None = None,
    idempotency_key: str | None = None,
) -> int:
    """Insert a transfer via SQL so tests can set status and timestamps freely."""

    fee = calculate_fee(amount)
    total = amount + fee
    created = created_at or datetime.now(tz=UTC)
    with psycopg.connect(db_url, row_factory=dict_row) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO transfers (
                    customer_id, recipient_id, amount, fee, total, status,
                    idempotency_key, created_at, updated_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING id
                """,
                (
                    customer_id,
                    recipient_id,
                    amount,
                    fee,
                    total,
                    status,
                    idempotency_key,
                    created,
                    created,
                ),
            )
            transfer_id = int(cur.fetchone()["id"])
        conn.commit()
    return transfer_id


def hours_ago(hours: float) -> datetime:
    """Helper timestamp for ordering and age tests."""

    return datetime.now(tz=UTC) - timedelta(hours=hours)
