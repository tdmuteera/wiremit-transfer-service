"""GET /transfers/{id} and PATCH cancel behaviour."""

from __future__ import annotations  # postpone annotation evaluation

import pytest  # markers
from fastapi.testclient import TestClient


def _create(client: TestClient, seeded_api: dict[str, int]) -> int:
    """Helper: create one PENDING transfer and return its id."""

    response = client.post(
        "/transfers",
        json={
            "customerId": seeded_api["customer_one"],
            "recipientId": seeded_api["recipient_one"],
            "amount": "50.00",
        },
    )
    assert response.status_code == 201
    return int(response.json()["id"])


@pytest.mark.api
def test_get_existing_transfer(client: TestClient, seeded_api: dict[str, int]) -> None:
    """GET returns 200 for an existing transfer."""

    transfer_id = _create(client, seeded_api)
    response = client.get(f"/transfers/{transfer_id}")
    assert response.status_code == 200
    assert response.json()["id"] == transfer_id


@pytest.mark.api
def test_get_missing_transfer_returns_404(client: TestClient, seeded_api: dict[str, int]) -> None:
    """GET missing id returns 404 TRANSFER_NOT_FOUND."""

    response = client.get("/transfers/999999")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "TRANSFER_NOT_FOUND"


@pytest.mark.api
def test_cancel_pending_then_conflict(client: TestClient, seeded_api: dict[str, int]) -> None:
    """Cancel PENDING → 200 CANCELLED; cancel again → 409 TRANSFER_NOT_CANCELLABLE."""

    transfer_id = _create(client, seeded_api)
    first = client.patch(f"/transfers/{transfer_id}/cancel")
    assert first.status_code == 200
    assert first.json()["status"] == "CANCELLED"
    second = client.patch(f"/transfers/{transfer_id}/cancel")
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "TRANSFER_NOT_CANCELLABLE"
