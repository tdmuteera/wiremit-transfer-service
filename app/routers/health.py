"""GET /health: proves the process is up and can reach PostgreSQL."""

from __future__ import annotations  # postpone annotation evaluation

from fastapi import APIRouter, Request  # request carries the pool on app.state
from fastapi.responses import JSONResponse  # custom 503 body shape
from psycopg import OperationalError  # DB down during SELECT 1
from psycopg_pool import PoolTimeout  # pool gave up waiting for a connection

from app.middleware import request_id_var  # request id for unavailable body
from app.schemas.transfers import HealthResponse  # 200 response model

router = APIRouter(tags=["health"])


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Liveness and database reachability",
    responses={503: {"description": "Database unreachable"}},
)
def health(request: Request) -> HealthResponse | JSONResponse:
    """Return {\"status\": \"ok\"} after SELECT 1, or 503 when the database is down."""

    pool = request.app.state.pool  # installed by lifespan
    try:
        with pool.connection() as conn, conn.cursor() as cur:  # borrow + cursor together
            cur.execute("SELECT 1")  # cheap reachability probe
            cur.fetchone()
    except (OperationalError, PoolTimeout, OSError):
        body = {
            "status": "unavailable",
            "error": {
                "code": "DATABASE_UNAVAILABLE",
                "message": "database is unavailable",
            },
            "requestId": request_id_var.get(""),
        }
        return JSONResponse(status_code=503, content=body)
    return HealthResponse(status="ok")
