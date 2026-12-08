"""JSON logging so each request line is easy to grep with its request id."""

from __future__ import annotations  # postpone annotation evaluation

import json  # emit one JSON object per log line
import logging  # stdlib logging only, no extra dependency
from datetime import UTC, datetime  # UTC timestamps in ISO form
from typing import Any  # formatter record extras

from app.middleware import request_id_var  # contextvar set by the request middleware


class JsonFormatter(logging.Formatter):
    """Format each log record as a single JSON object on one line."""

    def format(self, record: logging.LogRecord) -> str:
        """Build the JSON payload; never include passwords or full request bodies."""

        payload: dict[str, Any] = {
            "timestamp": datetime.now(tz=UTC).isoformat().replace("+00:00", "Z"),  # UTC with Z
            "level": record.levelname,  # INFO, ERROR, ...
            "logger": record.name,  # logger hierarchy name
            "message": record.getMessage(),  # already-interpolated message
            "request_id": request_id_var.get(""),  # empty when outside a request
        }
        for key in ("transfer_id", "customer_id", "amount", "method", "path", "status_code", "duration_ms"):
            if hasattr(record, key):  # optional structured extras from LoggerAdapter/extra=
                payload[key] = getattr(record, key)
        if record.exc_info:  # include traceback text only in the log, never in HTTP bodies
            payload["exc_info"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)  # default=str keeps Decimals serialisable


def configure_logging(level: str = "INFO") -> None:
    """Replace root handlers with a single JSON stream handler."""

    root = logging.getLogger()  # process-wide root logger
    root.handlers.clear()  # avoid duplicate lines if create_app is called twice in tests
    handler = logging.StreamHandler()  # write to stderr
    handler.setFormatter(JsonFormatter())  # one JSON object per line
    root.addHandler(handler)
    root.setLevel(level.upper())  # honour LOG_LEVEL from settings
