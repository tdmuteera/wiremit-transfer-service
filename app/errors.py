"""Application errors and FastAPI handlers that always return one error envelope."""

from __future__ import annotations  # postpone annotation evaluation

from typing import Any  # details payload typing

from fastapi import FastAPI, Request  # app registration and request access
from fastapi.exceptions import RequestValidationError  # Pydantic/body validation failures
from fastapi.responses import JSONResponse  # structured error responses
from starlette.exceptions import HTTPException as StarletteHTTPException  # 404/405 from the framework

from app.middleware import request_id_var  # current request id for the envelope


class AppError(Exception):
    """Base error with an HTTP status, stable code, message and optional field details."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int,
        code: str,
        details: list[dict[str, Any]] | None = None,
    ) -> None:
        """Store the fields the exception handler will serialise."""

        super().__init__(message)  # keep Exception.args useful in logs
        self.message = message  # human-readable summary
        self.status_code = status_code  # HTTP status to return
        self.code = code  # stable machine-readable code
        self.details = details or []  # optional per-field issues


class ValidationFailedError(AppError):
    """400 for domain validation that is not covered by Pydantic."""

    def __init__(self, message: str, details: list[dict[str, Any]] | None = None) -> None:
        super().__init__(message, status_code=400, code="VALIDATION_ERROR", details=details)


class CustomerNotFoundError(AppError):
    """Missing customer; status is 400 on create and 404 on list."""

    def __init__(self, customer_id: int, *, status_code: int) -> None:
        super().__init__(
            f"customer {customer_id} was not found",
            status_code=status_code,
            code="CUSTOMER_NOT_FOUND",
        )


class RecipientNotFoundError(AppError):
    """Missing or foreign recipient; same message either way to avoid enumeration."""

    def __init__(self) -> None:
        super().__init__(
            "recipient was not found for this customer",
            status_code=400,
            code="RECIPIENT_NOT_FOUND",
        )


class TransferNotFoundError(AppError):
    """404 when a transfer id does not exist."""

    def __init__(self, transfer_id: int) -> None:
        super().__init__(
            f"transfer {transfer_id} was not found",
            status_code=404,
            code="TRANSFER_NOT_FOUND",
        )


class TransferNotCancellableError(AppError):
    """409 when cancel is attempted on a non-PENDING transfer."""

    def __init__(self, transfer_id: int, status: str) -> None:
        super().__init__(
            f"transfer {transfer_id} cannot be cancelled because it is {status}",
            status_code=409,
            code="TRANSFER_NOT_CANCELLABLE",
        )


class IdempotencyKeyReusedError(AppError):
    """409 when the same key is reused with a different payload."""

    def __init__(self) -> None:
        super().__init__(
            "idempotency key was already used with a different transfer payload",
            status_code=409,
            code="IDEMPOTENCY_KEY_REUSED",
        )


class InvalidStatusFilterError(AppError):
    """400 when ?status= is not one of the four allowed values."""

    def __init__(self, allowed: list[str]) -> None:
        joined = ", ".join(allowed)
        super().__init__(
            f"status filter must be one of: {joined}",
            status_code=400,
            code="INVALID_STATUS_FILTER",
            details=[{"field": "status", "issue": f"must be one of: {joined}"}],
        )


class DatabaseUnavailableError(AppError):
    """503 when PostgreSQL cannot be reached."""

    def __init__(self, message: str = "database is unavailable") -> None:
        super().__init__(message, status_code=503, code="DATABASE_UNAVAILABLE")


def _error_body(code: str, message: str, details: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Build the single error envelope used everywhere."""

    return {
        "error": {"code": code, "message": message, "details": details or []},
        "requestId": request_id_var.get(""),
    }


def register_exception_handlers(app: FastAPI) -> None:
    """Attach handlers so every failure returns the same JSON shape.

    Validation uses 400 instead of FastAPI's default 422 because the brief says
    "Returns 400 with a clear message for invalid input".
    """

    @app.exception_handler(AppError)
    async def app_error_handler(_request: Request, exc: AppError) -> JSONResponse:
        """Map AppError subclasses to their status and envelope."""

        return JSONResponse(
            status_code=exc.status_code,
            content=_error_body(exc.code, exc.message, exc.details),
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(_request: Request, exc: RequestValidationError) -> JSONResponse:
        """Remap Pydantic/body errors to 400 VALIDATION_ERROR with field details."""

        details: list[dict[str, Any]] = []
        for err in exc.errors():
            loc = [str(part) for part in err.get("loc", ()) if part not in {"body", "query", "path"}]
            field = ".".join(loc) if loc else "body"
            details.append({"field": field, "issue": err.get("msg", "invalid")})
        first = details[0]["issue"] if details else "invalid request"
        message = f"{details[0]['field']}: {first}" if details else "invalid request"
        return JSONResponse(
            status_code=400,  # brief requires 400 for invalid input, not 422
            content=_error_body("VALIDATION_ERROR", message, details),
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_error_handler(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
        """Normalise framework 404/405 into the shared envelope."""

        if exc.status_code == 404:
            code = "NOT_FOUND"
        elif exc.status_code == 405:
            code = "METHOD_NOT_ALLOWED"
        else:
            code = "HTTP_ERROR"
        message = str(exc.detail) if exc.detail else "request failed"
        return JSONResponse(status_code=exc.status_code, content=_error_body(code, message))

    @app.exception_handler(Exception)
    async def unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
        """Hide unexpected failures from clients while logging the traceback."""

        import logging  # local import keeps module import graph simple

        logging.getLogger("wiremit").exception("unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse(
            status_code=500,
            content=_error_body("INTERNAL_ERROR", "an unexpected error occurred"),
        )
