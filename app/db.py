"""PostgreSQL connection pool and FastAPI dependency."""

from __future__ import annotations  # postpone annotation evaluation

from collections.abc import Iterator  # dependency generator type

from fastapi import Request  # read the pool from app.state
from psycopg import OperationalError  # connection failures
from psycopg.rows import dict_row  # rows as plain dicts
from psycopg_pool import ConnectionPool, PoolTimeout  # sync pool used by the API

from app.config import Settings  # pool sizing and conninfo
from app.errors import DatabaseUnavailableError  # map pool failures to 503


def create_pool(settings: Settings) -> ConnectionPool:
    """Create a pool that does not connect until open() is called.

    open=False lets the app start even when the database is down; /health then returns 503
    instead of the container crash-looping on boot.
    """

    return ConnectionPool(
        conninfo=settings.conninfo(),  # includes connect_timeout
        min_size=settings.db_pool_min_size,
        max_size=settings.db_pool_max_size,
        timeout=settings.db_connect_timeout_seconds,  # wait for a free connection
        open=False,  # do not connect during construction
        kwargs={"row_factory": dict_row, "connect_timeout": settings.db_connect_timeout_seconds},
    )


def get_connection(request: Request) -> Iterator[object]:
    """Yield a pooled connection; convert pool/connect failures into 503."""

    pool: ConnectionPool = request.app.state.pool  # installed by the lifespan
    try:
        with pool.connection() as conn:  # borrow from the pool
            yield conn  # routers/services use this connection
    except (OperationalError, PoolTimeout) as exc:
        raise DatabaseUnavailableError() from exc  # brief: health/API report DB down
