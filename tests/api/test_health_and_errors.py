"""Health failure, error envelope and request ID behaviour."""

from __future__ import annotations  # postpone annotation evaluation

from typing import Any  # fixture typing

import pytest  # markers
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.config import Settings
from app.errors import register_exception_handlers
from app.main import create_app
from app.middleware import RequestIdMiddleware


@pytest.mark.api
def test_health_ok(client: TestClient) -> None:
    """Health returns exactly {\"status\": \"ok\"} when the database is reachable."""

    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.api
def test_health_unavailable_when_database_down(settings: Settings, schema_db: str) -> None:
    """Health returns 503 quickly when pointed at an unused port."""

    _ = schema_db
    bad = Settings(
        db_host=settings.db_host,
        db_port=1,  # nothing listens here
        db_name=settings.test_db_name,
        db_user=settings.db_user,
        db_password=settings.db_password,
        test_db_name=settings.test_db_name,
        log_level="WARNING",
        db_connect_timeout_seconds=1,
        db_pool_min_size=1,
        db_pool_max_size=1,
    )
    app = create_app(bad)
    with TestClient(app) as test_client:
        response = test_client.get("/health")
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "unavailable"
    assert body["error"]["code"] == "DATABASE_UNAVAILABLE"


@pytest.mark.api
def test_unknown_route_and_wrong_method(client: TestClient) -> None:
    """Unknown route → 404 NOT_FOUND; wrong method → 405."""

    missing = client.get("/no-such-route")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "NOT_FOUND"
    wrong = client.delete("/transfers/1")
    assert wrong.status_code == 405
    assert wrong.json()["error"]["code"] == "METHOD_NOT_ALLOWED"


@pytest.mark.api
def test_unexpected_exception_returns_internal_error_without_traceback() -> None:
    """Unhandled exceptions become 500 INTERNAL_ERROR with no traceback in the body."""

    app = FastAPI()
    app.add_middleware(RequestIdMiddleware)
    register_exception_handlers(app)

    @app.get("/boom")
    def boom() -> None:
        raise RuntimeError("secret stack")

    with TestClient(app, raise_server_exceptions=False) as test_client:
        response = test_client.get("/boom")
    assert response.status_code == 500
    body = response.json()
    assert body["error"]["code"] == "INTERNAL_ERROR"
    assert "secret stack" not in response.text
    assert "Traceback" not in response.text


@pytest.mark.api
def test_request_id_echo_and_hostile_replaced(client: TestClient) -> None:
    """Sane X-Request-ID is echoed; hostile values are replaced."""

    echoed = client.get("/health", headers={"X-Request-ID": "abc-123"})
    assert echoed.headers.get("X-Request-ID") == "abc-123"
    assert echoed.json() == {"status": "ok"}
    hostile = client.get("/nope", headers={"X-Request-ID": "bad value!!!" + ("x" * 80)})
    request_id = hostile.headers.get("X-Request-ID", "")
    assert request_id != "bad value!!!" + ("x" * 80)
    assert len(request_id) == 32  # uuid4 hex
    assert hostile.json()["requestId"] == request_id


@pytest.mark.api
def test_error_body_includes_request_id(client: TestClient, seeded_api: dict[str, Any]) -> None:
    """Error responses include requestId matching the response header."""

    response = client.get("/transfers/999999", headers={"X-Request-ID": "err-id-1"})
    assert response.status_code == 404
    assert response.json()["requestId"] == "err-id-1"
    assert response.headers.get("X-Request-ID") == "err-id-1"
