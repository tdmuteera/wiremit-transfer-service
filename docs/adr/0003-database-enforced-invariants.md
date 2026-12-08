# ADR 0003: Database-enforced invariants

- Status: Accepted
- Date: 2026-12-08

## Context

The API will validate inputs, but money systems also need the database to refuse impossible rows. A bug, race or future admin script should not be able to attach a transfer to someone else's recipient, store a negative fee, or invent a fifth status.

## Decision

Encode the business rules in `db/schema.sql` as named CHECKs, foreign keys and indexes:

- Status is `TEXT` with `CHECK (status IN (...))` rather than a PostgreSQL ENUM, so adding a value later is a migration of a constraint instead of an enum rewrite.
- Amount, fee and total use `NUMERIC(12,2)` with range and `total = amount + fee` checks.
- A composite foreign key `(recipient_id, customer_id) → recipients(id, customer_id)` makes cross-customer recipients impossible at the storage layer.
- Foreign keys use `ON DELETE RESTRICT` so financial history is never deleted by accident.
- "This month" for query (b) means the current calendar month in `Africa/Harare`, using a half-open timestamp range.
- Monthly totals count `PENDING` and `PAID` only; `FAILED` and `CANCELLED` are excluded because no fee was collected.
- Seed timestamps are relative to `now()` so demos and tests stay valid in any month.

## Alternatives considered

1. **App-only validation**: simpler schema, but one missed check creates corrupt money data.
2. **PostgreSQL ENUM for status**: slightly stronger typing, harder to evolve in a short practical.
3. **Hard-coded calendar dates in seed data**: go stale after a month and break query (b) demos.

## Consequences

- Constraint violation error names are stable and tested.
- The API and the database agree on the same rules (defence in depth).
- Reviewers can read `schema.sql` and see the invariants without opening Python.
