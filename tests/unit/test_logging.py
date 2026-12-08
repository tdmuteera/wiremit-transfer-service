"""JSON formatter and access-log related coverage."""

from __future__ import annotations  # postpone annotation evaluation

import json  # parse formatter output
import logging  # build log records

import pytest  # markers

from app.logging_config import JsonFormatter, configure_logging
from app.middleware import request_id_var


@pytest.mark.unit
def test_json_formatter_includes_request_id_and_extras() -> None:
    """Formatter emits valid JSON with request_id and selected extra fields."""

    token = request_id_var.set("req-123")
    try:
        record = logging.LogRecord(
            name="wiremit.test",
            level=logging.INFO,
            pathname=__file__,
            lineno=1,
            msg="hello %s",
            args=("world",),
            exc_info=None,
        )
        record.method = "GET"  # type: ignore[attr-defined]
        record.path = "/health"  # type: ignore[attr-defined]
        record.status_code = 200  # type: ignore[attr-defined]
        record.duration_ms = 1.5  # type: ignore[attr-defined]
        payload = json.loads(JsonFormatter().format(record))
    finally:
        request_id_var.reset(token)

    assert payload["message"] == "hello world"
    assert payload["request_id"] == "req-123"
    assert payload["method"] == "GET"
    assert payload["path"] == "/health"
    assert payload["status_code"] == 200
    assert payload["duration_ms"] == 1.5
    assert "timestamp" in payload


@pytest.mark.unit
def test_configure_logging_sets_json_handler(caplog: pytest.LogCaptureFixture) -> None:
    """configure_logging installs a JSON formatter on the root logger."""

    configure_logging("INFO")
    root = logging.getLogger()
    assert root.handlers
    assert isinstance(root.handlers[0].formatter, JsonFormatter)
    # Password must never appear as a formatter concern; smoke-check message content.
    logging.getLogger("wiremit").info("ready")
    assert "local_dev_only_change_me" not in caplog.text
