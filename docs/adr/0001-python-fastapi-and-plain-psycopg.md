# ADR 0001: Python, FastAPI and plain psycopg

- Status: Accepted
- Date: 2026-12-08

## Context

The Wiremit GT practical asks for a transfers API on PostgreSQL with a `schema.sql` file as the documented schema. I need a stack I can explain line by line on a live call, keep small enough for a few hours of work, and still show clear engineering judgement on money handling and database invariants.

## Decision

Use **Python 3.12**, **FastAPI** with **Pydantic v2** and **Uvicorn**, and talk to PostgreSQL with **plain psycopg 3** plus **psycopg_pool**. Hand-written SQL stays in `db/schema.sql`, `db/seed.sql`, `db/queries.sql` and the repository modules. There is no ORM.

## Alternatives considered

1. **SQLAlchemy ORM**: maps tables to Python classes. Rejected because the brief already requires `schema.sql` as the source of truth, and a second model layer would need to stay in sync and would be harder to explain under time pressure.
2. **SQLAlchemy Core**: explicit SQL with a query builder. Still adds a large dependency and a second dialect for the same SQL that already lives in `.sql` files.
3. **asyncpg with async FastAPI**: fine for high concurrency, but this practical is a small service. Sync endpoints with a connection pool are enough and keep every call stack simpler to reason about on the presentation call.

## Consequences

- Reviewers can open `schema.sql` and the repository SQL and see exactly what runs.
- Row mapping and transactions are written by hand; there is a little more boilerplate.
- Schema changes for now are applied by recreating the Docker volume (`docker compose down -v`). A real migration tool (Alembic or dbmate) is listed as a next step, not part of this submission.
