"""GET transfer, cancel conflicts and customer list filters."""

from __future__ import annotations  # postpone annotation evaluation

from decimal import Decimal  # builder amounts
from typing import Any  # fixture typing

import pytest  # markers
from fastapi.testclient import TestClient

from tests.api.conftest import hours_ago, make_transfer


@pytest.mark.api
def test_get_transfer_shape_and_missing(client: TestClient, seeded_api: dict[str, Any]) -> None:
    """GET existing returns shape; missing returns 404; bad paths return 400."""

    created = client.post(
        "/transfers",
        json={
            "customerId": seeded_api["customer_one"],
            "recipientId": seeded_api["recipient_one"],
            "amount": "50.00",
        },
    )
    transfer_id = created.json()["id"]
    ok = client.get(f"/transfers/{transfer_id}")
    assert ok.status_code == 200
    assert ok.json()["id"] == transfer_id
    missing = client.get("/transfers/999999")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "TRANSFER_NOT_FOUND"
    assert client.get("/transfers/abc").status_code == 400
    assert client.get("/transfers/0").status_code == 400


@pytest.mark.api
def test_cancel_pending_updates_status(client: TestClient, seeded_api: dict[str, Any]) -> None:
    """Cancel PENDING → 200 CANCELLED and updatedAt changes."""

    created = client.post(
        "/transfers",
        json={
            "customerId": seeded_api["customer_one"],
            "recipientId": seeded_api["recipient_one"],
            "amount": "50.00",
        },
    )
    body = created.json()
    cancelled = client.patch(f"/transfers/{body['id']}/cancel")
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "CANCELLED"
    assert cancelled.json()["updatedAt"] >= body["createdAt"]


@pytest.mark.api
@pytest.mark.parametrize("status", ["PAID", "FAILED", "CANCELLED"])
def test_cancel_non_pending_returns_409(client: TestClient, seeded_api: dict[str, Any], status: str) -> None:
    """Cancel on non-PENDING returns 409 with current status in the message."""

    transfer_id = make_transfer(
        seeded_api["db_url"],
        customer_id=seeded_api["customer_one"],
        recipient_id=seeded_api["recipient_one"],
        status=status,
    )
    response = client.patch(f"/transfers/{transfer_id}/cancel")
    assert response.status_code == 409
    err = response.json()["error"]
    assert err["code"] == "TRANSFER_NOT_CANCELLABLE"
    assert status in err["message"]
    # Row unchanged after 409.
    got = client.get(f"/transfers/{transfer_id}")
    assert got.json()["status"] == status


@pytest.mark.api
def test_cancel_missing_transfer_returns_404(client: TestClient, seeded_api: dict[str, Any]) -> None:
    """Cancel on a missing id returns 404."""

    response = client.patch("/transfers/999999/cancel")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "TRANSFER_NOT_FOUND"


@pytest.mark.api
def test_list_customer_transfers_newest_first(client: TestClient, seeded_api: dict[str, Any]) -> None:
    """List is newest first; equal created_at broken by id DESC."""

    older = make_transfer(
        seeded_api["db_url"],
        customer_id=seeded_api["customer_one"],
        recipient_id=seeded_api["recipient_one"],
        amount=Decimal("10.00"),
        created_at=hours_ago(2),
    )
    stamp = hours_ago(1)
    mid = make_transfer(
        seeded_api["db_url"],
        customer_id=seeded_api["customer_one"],
        recipient_id=seeded_api["recipient_one"],
        amount=Decimal("20.00"),
        created_at=stamp,
    )
    newer_same_stamp = make_transfer(
        seeded_api["db_url"],
        customer_id=seeded_api["customer_one"],
        recipient_id=seeded_api["recipient_one_b"],
        amount=Decimal("30.00"),
        created_at=stamp,
    )
    response = client.get(f"/customers/{seeded_api['customer_one']}/transfers")
    assert response.status_code == 200
    ids = [item["id"] for item in response.json()["items"]]
    assert ids.index(newer_same_stamp) < ids.index(mid)  # higher id first on tie
    assert ids.index(mid) < ids.index(older)
    assert response.json()["count"] == 3


@pytest.mark.api
@pytest.mark.parametrize(
    ("query", "expected_status"),
    [("PAID", "PAID"), ("paid", "PAID"), ("CANCELLED", "CANCELLED")],
)
def test_list_status_filter_case_insensitive(
    client: TestClient, seeded_api: dict[str, Any], query: str, expected_status: str
) -> None:
    """?status= filters case-insensitively."""

    make_transfer(
        seeded_api["db_url"],
        customer_id=seeded_api["customer_one"],
        recipient_id=seeded_api["recipient_one"],
        status="PAID",
    )
    make_transfer(
        seeded_api["db_url"],
        customer_id=seeded_api["customer_one"],
        recipient_id=seeded_api["recipient_one"],
        status="CANCELLED",
    )
    response = client.get(
        f"/customers/{seeded_api['customer_one']}/transfers",
        params={"status": query},
    )
    assert response.status_code == 200
    assert response.json()["count"] >= 1
    assert all(item["status"] == expected_status for item in response.json()["items"])


@pytest.mark.api
def test_list_invalid_status_filter(client: TestClient, seeded_api: dict[str, Any]) -> None:
    """Unknown status returns 400 INVALID_STATUS_FILTER listing allowed values."""

    response = client.get(
        f"/customers/{seeded_api['customer_one']}/transfers",
        params={"status": "DONE"},
    )
    assert response.status_code == 400
    err = response.json()["error"]
    assert err["code"] == "INVALID_STATUS_FILTER"
    assert "PENDING" in err["message"]


@pytest.mark.api
def test_list_empty_and_missing_customer(client: TestClient, seeded_api: dict[str, Any]) -> None:
    """Customer with no transfers → empty list; missing customer → 404."""

    empty = client.get(f"/customers/{seeded_api['customer_two']}/transfers")
    assert empty.status_code == 200
    assert empty.json() == {"items": [], "count": 0}
    missing = client.get("/customers/999999/transfers")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "CUSTOMER_NOT_FOUND"


@pytest.mark.api
def test_list_never_returns_other_customers_transfers(client: TestClient, seeded_api: dict[str, Any]) -> None:
    """Listing customer one never includes customer two's transfers."""

    make_transfer(
        seeded_api["db_url"],
        customer_id=seeded_api["customer_two"],
        recipient_id=seeded_api["recipient_two"],
    )
    response = client.get(f"/customers/{seeded_api['customer_one']}/transfers")
    assert all(item["customerId"] == seeded_api["customer_one"] for item in response.json()["items"])
