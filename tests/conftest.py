"""Shared pytest fixtures for SQL, unit and (later) API tests."""

from __future__ import annotations  # postpone evaluation of annotations

from collections.abc import Iterator  # type for fixture generators
from pathlib import Path  # locate schema.sql and queries.sql on disk

import psycopg  # talk to PostgreSQL directly
import pytest  # fixture and hook APIs
from psycopg import sql as pgsql  # safe SQL identifiers for CREATE DATABASE

from app.config import Settings  # load DB settings from the environment

# Repository root so we can open db/*.sql regardless of the working directory.
ROOT = Path(__file__).resolve().parents[1]

# Absolute path to the schema file required by the brief.
SCHEMA_PATH = ROOT / "db" / "schema.sql"

# Absolute path to the relative-date seed file.
SEED_PATH = ROOT / "db" / "seed.sql"

# Absolute path to the three named analytical queries.
QUERIES_PATH = ROOT / "db" / "queries.sql"


def load_named_queries() -> dict[str, str]:
    """Split queries.sql on `-- name:` markers into a name → SQL map."""

    text = QUERIES_PATH.read_text(encoding="utf-8")  # read the whole queries file
    queries: dict[str, str] = {}  # accumulate named statements
    current_name: str | None = None  # name of the query currently being collected
    current_lines: list[str] = []  # SQL lines for that query

    for line in text.splitlines():  # walk line by line
        if line.startswith("-- name:"):  # marker that starts a new named query
            if current_name is not None:  # flush the previous query first
                queries[current_name] = "\n".join(current_lines).strip()
            current_name = line.removeprefix("-- name:").strip()  # capture the new name
            current_lines = []  # reset the buffer
            continue  # do not treat the marker as SQL
        if current_name is not None:  # still inside a named block
            current_lines.append(line)  # keep comment and SQL lines for that query

    if current_name is not None:  # flush the final query at end of file
        queries[current_name] = "\n".join(current_lines).strip()

    return queries  # name → SQL text


def run_sql_script(conn: psycopg.Connection, script: str) -> None:
    """Run a multi-statement .sql file via libpq (supports BEGIN/COMMIT blocks)."""

    conn.pgconn.exec_(script.encode("utf-8"))  # low-level exec runs the whole script


@pytest.fixture(scope="session")
def settings() -> Settings:
    """Session-wide settings object built once from the environment."""

    return Settings.from_env()  # same defaults as .env.example when env is empty


@pytest.fixture(scope="session")
def ensure_test_database(settings: Settings) -> str:
    """Create the test database if needed; refuse names that do not end in `_test`."""

    if not settings.test_db_name.endswith("_test"):  # safety guard against wiping the dev DB
        raise RuntimeError(f"refusing to use test database {settings.test_db_name!r}; name must end with '_test'")

    # Connect to the maintenance database so we can CREATE DATABASE if missing.
    with psycopg.connect(settings.conninfo(dbname="postgres"), autocommit=True) as conn, conn.cursor() as cur:
        cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (settings.test_db_name,))
        exists = cur.fetchone() is not None  # True when the test DB already exists
        if not exists:  # first run on this machine
            cur.execute(
                pgsql.SQL("CREATE DATABASE {}").format(pgsql.Identifier(settings.test_db_name))
            )  # identifier only after the _test suffix guard above

    return settings.test_db_name  # hand the name to dependent fixtures


@pytest.fixture(scope="session")
def schema_db(settings: Settings, ensure_test_database: str) -> Iterator[str]:
    """Drop and recreate public schema, then apply schema.sql once per test session."""

    with psycopg.connect(settings.conninfo(dbname=ensure_test_database), autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute("DROP SCHEMA public CASCADE")  # wipe previous test objects
            cur.execute("CREATE SCHEMA public")  # fresh empty schema
        run_sql_script(conn, SCHEMA_PATH.read_text(encoding="utf-8"))  # apply Task 1 schema

    yield ensure_test_database  # tests receive the database name


@pytest.fixture
def db_conn(settings: Settings, schema_db: str) -> Iterator[psycopg.Connection]:
    """Open a connection and truncate all tables before each test for isolation."""

    with psycopg.connect(settings.conninfo(dbname=schema_db)) as conn:
        with conn.cursor() as cur:
            # Restart identity so tests can rely on predictable ids when they insert.
            cur.execute("TRUNCATE TABLE transfers, recipients, customers RESTART IDENTITY CASCADE")
        conn.commit()  # make the truncate visible to the test
        yield conn  # test body runs here
        conn.rollback()  # discard any uncommitted test leftovers


@pytest.fixture
def seeded_db(db_conn: psycopg.Connection) -> psycopg.Connection:
    """Apply seed.sql on top of a truncated schema for query and seed tests."""

    db_conn.commit()  # clear any open transaction before running a script with BEGIN
    prev = db_conn.autocommit  # remember the previous mode
    db_conn.autocommit = True  # allow seed.sql's own BEGIN/COMMIT to run cleanly
    try:
        run_sql_script(db_conn, SEED_PATH.read_text(encoding="utf-8"))  # load relative-date sample data
    finally:
        db_conn.autocommit = prev  # restore transactional mode for the rest of the test
    return db_conn  # same connection, now populated
