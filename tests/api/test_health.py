"""GET /health happy path."""

from __future__ import annotations  # postpone annotation evaluation

import pytest  # markers
from fastapi.testclient import TestClient


@pytest.mark.api
def test_health_ok(client: TestClient) -> None:
    """Health returns exactly {\"status\": \"ok\"} when the database is reachable."""

    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
