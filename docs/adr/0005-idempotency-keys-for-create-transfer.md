# ADR 0005: Idempotency keys for create transfer

- Status: Accepted
- Date: 2026-12-08

## Context

Mobile and web clients retry after timeouts. Without idempotency, a retry can create two PENDING transfers and charge the customer twice.

## Decision

- Optional `Idempotency-Key` header (1..100 chars, `[A-Za-z0-9_-]`).
- Unique constraint on `(customer_id, idempotency_key)`; insert uses `ON CONFLICT DO NOTHING RETURNING`.
- Same key + same payload → original transfer, **201**, header `Idempotent-Replayed: true`.
- Same key + different payload → **409** `IDEMPOTENCY_KEY_REUSED`.
- Keys are scoped per customer. They do not expire in this practical (TTL is a next step).

## Alternatives considered

1. Require the header always: rejected; would change the brief's minimal contract.
2. Application-level lock only: rejected; not race-safe under concurrent retries.

## Consequences

- Retries are safe when clients send a key.
- Keys never expire here; a future TTL/cleanup job is listed under next steps.
