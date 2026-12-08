"""Idempotency-Key behaviour on POST /transfers."""

from __future__ import annotations  # postpone annotation evaluation

from typing import Any  # fixture typing

import psycopg  # count rows
import pytest  # markers
from fastapi.testclient import TestClient


def _body(seeded_api: dict[str, Any], amount: str = "100.00") -> dict[str, object]:
    """Standard create payload for customer one."""

    return {
        "customerId": seeded_api["customer_one"],
        "recipientId": seeded_api["recipient_one"],
        "amount": amount,
    }


@pytest.mark.api
def test_idempotent_replay_returns_same_transfer(client: TestClient, seeded_api: dict[str, Any]) -> None:
    """Same key + same body twice → both 201, same id, second has Idempotent-Replayed."""

    headers = {"Idempotency-Key": "replay-key-1"}
    first = client.post("/transfers", json=_body(seeded_api), headers=headers)
    second = client.post("/transfers", json=_body(seeded_api), headers=headers)
    assert first.status_code == 201
    assert second.status_code == 201
    assert first.json()["id"] == second.json()["id"]
    assert second.headers.get("Idempotent-Replayed") == "true"
    with psycopg.connect(seeded_api["db_url"]) as conn, conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM transfers WHERE idempotency_key = %s", ("replay-key-1",))
        assert int(cur.fetchone()[0]) == 1  # exactly one row


@pytest.mark.api
def test_idempotency_key_reused_with_different_amount(client: TestClient, seeded_api: dict[str, Any]) -> None:
    """Same key + different amount → 409 IDEMPOTENCY_KEY_REUSED."""

    headers = {"Idempotency-Key": "reuse-key-1"}
    first = client.post("/transfers", json=_body(seeded_api, "100.00"), headers=headers)
    second = client.post("/transfers", json=_body(seeded_api, "50.00"), headers=headers)
    assert first.status_code == 201
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "IDEMPOTENCY_KEY_REUSED"


@pytest.mark.api
def test_idempotency_key_scoped_per_customer(client: TestClient, seeded_api: dict[str, Any]) -> None:
    """Same key used by two customers creates two transfers."""

    headers = {"Idempotency-Key": "shared-key"}
    one = client.post("/transfers", json=_body(seeded_api), headers=headers)
    two = client.post(
        "/transfers",
        json={
            "customerId": seeded_api["customer_two"],
            "recipientId": seeded_api["recipient_two"],
            "amount": "100.00",
        },
        headers=headers,
    )
    assert one.status_code == 201
    assert two.status_code == 201
    assert one.json()["id"] != two.json()["id"]


@pytest.mark.api
@pytest.mark.parametrize("bad_key", ["", "bad key!", "x" * 101])
def test_invalid_idempotency_key_rejected(client: TestClient, seeded_api: dict[str, Any], bad_key: str) -> None:
    """Empty, too long or illegal characters → 400."""

    response = client.post(
        "/transfers",
        json=_body(seeded_api),
        headers={"Idempotency-Key": bad_key},
    )
    assert response.status_code == 400


@pytest.mark.api
def test_no_idempotency_key_creates_two_transfers(client: TestClient, seeded_api: dict[str, Any]) -> None:
    """Without a key, two identical requests create two rows."""

    first = client.post("/transfers", json=_body(seeded_api))
    second = client.post("/transfers", json=_body(seeded_api))
    assert first.status_code == 201
    assert second.status_code == 201
    assert first.json()["id"] != second.json()["id"]
