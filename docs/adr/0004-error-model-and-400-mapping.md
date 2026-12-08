# ADR 0004: Error model and 400 mapping

- Status: Accepted
- Date: 2026-12-08

## Context

Callers need one predictable error shape. FastAPI defaults validation failures to 422, but the brief says invalid input must return 400 with a clear message.

## Decision

- Every error body is `{"error": {"code", "message", "details"}, "requestId"}`.
- Pydantic/`RequestValidationError` is remapped to **400** `VALIDATION_ERROR`.
- Missing customer on **create** is **400** `CUSTOMER_NOT_FOUND` (invalid input). Missing customer on **list** is **404** (path resource missing).
- Missing recipient and foreign recipient both return **400** `RECIPIENT_NOT_FOUND` with the same message so callers cannot probe other customers' recipients.
- Database failures return **503** `DATABASE_UNAVAILABLE`.

## Alternatives considered

1. Keep FastAPI's 422: rejected; conflicts with the brief wording.
2. Different messages for missing vs foreign recipient: rejected; enables recipient enumeration.

## Consequences

- OpenAPI documents 400/404/409/503 consistently.
- Clients can switch on `error.code` without parsing free text.
