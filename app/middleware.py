"""HTTP middleware: request IDs and one access log line per request."""

from __future__ import annotations  # postpone annotation evaluation

import logging  # access logger
import re  # validate incoming request id characters
import time  # measure duration_ms
import uuid  # generate request ids when the client does not send one
from collections.abc import Awaitable, Callable  # ASGI callables
from contextvars import ContextVar  # per-request id visible to logging

from starlette.middleware.base import BaseHTTPMiddleware  # simple request/response hook
from starlette.requests import Request  # incoming HTTP request
from starlette.responses import Response  # outgoing HTTP response

# Holds the active request id for the current async task / thread.
request_id_var: ContextVar[str] = ContextVar("request_id", default="")

# Access logger used for one structured line per completed request.
access_logger = logging.getLogger("wiremit.access")

# Incoming X-Request-ID may only contain letters, digits, hyphen and underscore.
_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


class RequestIdMiddleware(BaseHTTPMiddleware):
    """Attach X-Request-ID and emit an access log with method, path, status and duration."""

    async def dispatch(self, request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        """Run the rest of the stack inside a request-id context."""

        incoming = request.headers.get("x-request-id", "").strip()  # client-supplied id if any
        request_id = incoming if _REQUEST_ID_RE.fullmatch(incoming) else uuid.uuid4().hex  # reuse or mint
        token = request_id_var.set(request_id)  # publish for logging and error bodies
        started = time.perf_counter()  # high-resolution start time
        try:
            response = await call_next(request)  # run routers and handlers
        finally:
            request_id_var.reset(token)  # always clear the contextvar
        duration_ms = round((time.perf_counter() - started) * 1000, 2)  # elapsed milliseconds
        response.headers["X-Request-ID"] = request_id  # echo on every response
        access_logger.info(
            "request completed",
            extra={
                "method": request.method,
                "path": request.url.path,
                "status_code": response.status_code,
                "duration_ms": duration_ms,
            },
        )
        # Re-bind the request id for the response path so error bodies still see it if needed.
        request_id_var.set(request_id)
        return response
