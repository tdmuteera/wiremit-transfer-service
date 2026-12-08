"""POST /transfers: edges, validation matrix, ownership and response shape."""

from __future__ import annotations  # postpone annotation evaluation

from decimal import Decimal  # DB assertions
from typing import Any  # seeded fixture typing

import psycopg  # persistence checks
import pytest  # markers and parametrize
from fastapi.testclient import TestClient
from psycopg.rows import dict_row


@pytest.mark.api
@pytest.mark.parametrize(
    ("amount", "fee", "total"),
    [
        ("10", "2.00", "12.00"),
        ("1000", "30.00", "1030.00"),
        ("66.67", "2.00", "68.67"),
        ("101.50", "3.05", "104.55"),
    ],
)
def test_create_transfer_amount_edges(
    client: TestClient, seeded_api: dict[str, Any], amount: str, fee: str, total: str
) -> None:
    """Create accepts both amount edges and the rounding cases via the API."""

    response = client.post(
        "/transfers",
        json={
            "customerId": seeded_api["customer_one"],
            "recipientId": seeded_api["recipient_one"],
            "amount": amount,
        },
    )
    assert response.status_code == 201
    body = response.json()
    assert body["fee"] == fee
    assert body["total"] == total
    assert body["status"] == "PENDING"
    assert body["createdAt"].endswith("Z")
    assert response.headers.get("X-Request-ID")
    assert response.headers.get("Location") == f"/transfers/{body['id']}"


@pytest.mark.api
@pytest.mark.parametrize(
    "payload",
    [
        {"customerId": 1, "recipientId": 1, "amount": "9.99"},
        {"customerId": 1, "recipientId": 1, "amount": "1000.01"},
        {"customerId": 1, "recipientId": 1, "amount": "10.005"},
        {"customerId": 1, "recipientId": 1, "amount": "0"},
        {"customerId": 1, "recipientId": 1, "amount": "-10"},
        {"customerId": 1, "recipientId": 1, "amount": "abc"},
        {"customerId": 1, "recipientId": 1, "amount": ""},
        {"customerId": 1, "recipientId": 1, "amount": True},
        {"customerId": 1, "recipientId": 1, "amount": None},
        {"customerId": 1, "recipientId": 1, "amount": "NaN"},
        {"customerId": 1, "recipientId": 1},
        {"recipientId": 1, "amount": "100.00"},
        {"customerId": "1", "recipientId": 1, "amount": "100.00"},
        {"customerId": 0, "recipientId": 1, "amount": "100.00"},
        {"customerId": True, "recipientId": 1, "amount": "100.00"},
        {"customerId": 1, "recipientId": 1, "amount": "100.00", "extra": 1},
    ],
)
def test_create_transfer_validation_errors(
    client: TestClient, seeded_api: dict[str, Any], payload: dict[str, Any]
) -> None:
    """Invalid bodies return 400 VALIDATION_ERROR."""

    fixed = dict(payload)
    # Replace placeholder int 1 only (bool True == 1 in Python, so check type explicitly).
    if type(fixed.get("customerId")) is int and fixed["customerId"] == 1:
        fixed["customerId"] = seeded_api["customer_one"]
    if type(fixed.get("recipientId")) is int and fixed["recipientId"] == 1:
        fixed["recipientId"] = seeded_api["recipient_one"]
    response = client.post("/transfers", json=fixed)
    assert response.status_code == 400
    body = response.json()
    assert body["error"]["code"] == "VALIDATION_ERROR"
    assert body["error"]["message"]
    assert "requestId" in body


@pytest.mark.api
def test_create_transfer_rejects_malformed_json(client: TestClient) -> None:
    """Raw non-JSON body returns 400 VALIDATION_ERROR."""

    response = client.post(
        "/transfers",
        content=b"{not-json",
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


@pytest.mark.api
def test_create_transfer_rejects_empty_body(client: TestClient) -> None:
    """Empty JSON object returns 400."""

    response = client.post("/transfers", json={})
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


@pytest.mark.api
def test_create_transfer_customer_not_found(client: TestClient, seeded_api: dict[str, Any]) -> None:
    """Unknown customer returns 400 CUSTOMER_NOT_FOUND."""

    response = client.post(
        "/transfers",
        json={
            "customerId": 999999,
            "recipientId": seeded_api["recipient_one"],
            "amount": "100.00",
        },
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "CUSTOMER_NOT_FOUND"


@pytest.mark.api
def test_create_transfer_missing_and_foreign_recipient_same_message(
    client: TestClient, seeded_api: dict[str, Any]
) -> None:
    """Missing and foreign recipients share the same 400 message."""

    missing = client.post(
        "/transfers",
        json={
            "customerId": seeded_api["customer_one"],
            "recipientId": 999999,
            "amount": "100.00",
        },
    )
    foreign = client.post(
        "/transfers",
        json={
            "customerId": seeded_api["customer_one"],
            "recipientId": seeded_api["recipient_two"],
            "amount": "100.00",
        },
    )
    assert missing.status_code == 400
    assert foreign.status_code == 400
    assert missing.json()["error"]["code"] == "RECIPIENT_NOT_FOUND"
    assert foreign.json()["error"]["code"] == "RECIPIENT_NOT_FOUND"
    assert missing.json()["error"]["message"] == foreign.json()["error"]["message"]


@pytest.mark.api
def test_create_transfer_persists_row(client: TestClient, seeded_api: dict[str, Any]) -> None:
    """Stored row matches the response amounts as Decimal."""

    response = client.post(
        "/transfers",
        json={
            "customerId": seeded_api["customer_one"],
            "recipientId": seeded_api["recipient_one"],
            "amount": "100.00",
        },
    )
    body = response.json()
    with psycopg.connect(seeded_api["db_url"], row_factory=dict_row) as conn, conn.cursor() as cur:
        cur.execute("SELECT amount, fee, total, status FROM transfers WHERE id = %s", (body["id"],))
        row = cur.fetchone()
    assert row is not None
    assert row["amount"] == Decimal("100.00")
    assert row["fee"] == Decimal("3.00")
    assert row["total"] == Decimal("103.00")
    assert row["status"] == "PENDING"


@pytest.mark.api
@pytest.mark.parametrize("amount", [100.1, "100.10"])
def test_create_transfer_number_and_string_amount(
    client: TestClient, seeded_api: dict[str, Any], amount: object
) -> None:
    """JSON number 100.1 and string 100.10 both store 100.10."""

    response = client.post(
        "/transfers",
        json={
            "customerId": seeded_api["customer_one"],
            "recipientId": seeded_api["recipient_one"],
            "amount": amount,
        },
    )
    assert response.status_code == 201
    assert response.json()["amount"] == "100.10"
