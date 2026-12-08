"""FastAPI application factory and ASGI entrypoint for Uvicorn."""

from __future__ import annotations  # postpone annotation evaluation

from collections.abc import AsyncIterator  # lifespan generator type
from contextlib import asynccontextmanager  # lifespan decorator

from fastapi import FastAPI  # web framework

from app.config import Settings  # environment-backed settings
from app.db import create_pool  # connection pool factory
from app.errors import register_exception_handlers  # consistent error envelope
from app.logging_config import configure_logging  # JSON logs
from app.middleware import RequestIdMiddleware  # request id + access log
from app.routers import customers, health, transfers  # HTTP routes


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the app with lifespan-managed pool, middleware, routers and handlers."""

    resolved = settings or Settings.from_env()  # tests inject Settings; uvicorn uses env/defaults
    configure_logging(resolved.log_level)  # one JSON formatter on the root logger

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        """Open the pool without waiting so a down DB does not block startup."""

        pool = create_pool(resolved)
        pool.open(wait=False)  # start accepting requests; health reports 503 if DB is down
        app.state.pool = pool
        app.state.settings = resolved
        try:
            yield
        finally:
            pool.close()  # return connections on shutdown

    app = FastAPI(
        title="Wiremit Transfers Service",
        version="1.0.0",
        lifespan=lifespan,
    )
    app.add_middleware(RequestIdMiddleware)  # outermost: request id on every response
    register_exception_handlers(app)
    app.include_router(health.router)
    app.include_router(transfers.router)
    app.include_router(customers.router)
    return app


# Module-level app for `uvicorn app.main:app`.
app = create_app()
