# Architecture Decision Records

An ADR is a short note that records a technical choice, the options we considered, and the consequences. Reviewers can read these instead of reverse-engineering intent from the code alone.

| ADR | Title | Status | Summary |
|---|---|---|---|
| [0001](0001-python-fastapi-and-plain-psycopg.md) | Python, FastAPI and plain psycopg | Accepted | Sync FastAPI with hand-written psycopg SQL; `schema.sql` is the source of truth, no ORM. |
| [0002](0002-money-as-decimal-with-half-up-rounding.md) | Money as Decimal with half-up rounding | Accepted | `Decimal` / `NUMERIC(12,2)`, round half up to cents, then apply the USD 2.00 minimum. |
| [0003](0003-database-enforced-invariants.md) | Database-enforced invariants | Accepted | CHECKs, composite recipient FK and indexes so impossible money rows cannot be stored. |
| [0004](0004-error-model-and-400-mapping.md) | Error model and 400 mapping | Accepted | One error body everywhere; remap FastAPI 422 to 400 for invalid input. |
| [0005](0005-idempotency-keys-for-create-transfer.md) | Idempotency keys for create transfer | Accepted | Optional per-customer key with race-safe `ON CONFLICT` insert and replay header. |
