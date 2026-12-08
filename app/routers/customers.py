"""Customer-scoped transfer listing."""

from __future__ import annotations  # postpone annotation evaluation

from typing import Annotated, Any  # path/query typing

from fastapi import APIRouter, Depends, Path, Query  # HTTP helpers

from app.db import get_connection
from app.schemas.transfers import TransferListResponse, TransferResponse
from app.services import transfers as transfers_service

router = APIRouter(tags=["customers"])

# FastAPI dependency style preferred by ruff B008.
Conn = Annotated[Any, Depends(get_connection)]


@router.get(
    "/customers/{customer_id}/transfers",
    response_model=TransferListResponse,
    summary="List a customer's transfers",
    responses={
        400: {"description": "Invalid status filter"},
        404: {"description": "Customer not found"},
        503: {"description": "Database unavailable"},
    },
)
def list_customer_transfers(
    customer_id: Annotated[int, Path(gt=0)],
    conn: Conn,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
) -> TransferListResponse:
    """Newest first; optional case-insensitive ?status= filter."""

    rows = transfers_service.list_customer_transfers(conn, customer_id, status_filter)
    items = [TransferResponse.model_validate(row) for row in rows]
    return TransferListResponse(items=items, count=len(items))
