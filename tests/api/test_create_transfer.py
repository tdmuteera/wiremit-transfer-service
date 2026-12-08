"""POST /transfers: happy path, validation and ownership checks."""

from __future__ import annotations  # postpone annotation evaluation

import pytest  # markers
from fastapi.testclient import TestClient


@pytest.mark.api
def test_create_transfer_returns_201_with_fee_and_total(client: TestClient, seeded_api: dict[str, int]) -> None:
    """Valid create returns 201 with fee 3.00 and total 103.00 for amount 100.00."""

    response = client.post(
        "/transfers",
        json={
            "customerId": seeded_api["customer_one"],
            "recipientId": seeded_api["recipient_one"],
            "amount": "100.00",
        },
    )
    assert response.status_code == 201  # brief requires 201 on create
    body = response.json()
    assert body["amount"] == "100.00"  # money as string
    assert body["fee"] == "3.00"  # calculate_fee(100) == 3.00
    assert body["total"] == "103.00"  # amount + fee
    assert body["status"] == "PENDING"
    assert body["currency"] == "USD"
    assert response.headers.get("Location") == f"/transfers/{body['id']}"


@pytest.mark.api
def test_create_transfer_rejects_amount_below_minimum(client: TestClient, seeded_api: dict[str, int]) -> None:
    """Amount 9.99 returns 400 VALIDATION_ERROR with a clear message."""

    response = client.post(
        "/transfers",
        json={
            "customerId": seeded_api["customer_one"],
            "recipientId": seeded_api["recipient_one"],
            "amount": "9.99",
        },
    )
    assert response.status_code == 400  # brief: 400 for invalid input, not 422
    body = response.json()
    assert body["error"]["code"] == "VALIDATION_ERROR"
    assert "amount" in body["error"]["message"].lower() or body["error"]["details"]


@pytest.mark.api
def test_create_transfer_rejects_recipient_owned_by_another_customer(
    client: TestClient, seeded_api: dict[str, int]
) -> None:
    """Customer one cannot send to customer two's recipient."""

    response = client.post(
        "/transfers",
        json={
            "customerId": seeded_api["customer_one"],
            "recipientId": seeded_api["recipient_two"],
            "amount": "100.00",
        },
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "RECIPIENT_NOT_FOUND"
