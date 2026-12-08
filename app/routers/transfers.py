"""Transfer create, get and cancel endpoints."""

from __future__ import annotations  # postpone annotation evaluation

from typing import Annotated, Any  # Annotated path params and connection typing

from fastapi import APIRouter, Depends, Header, Path, Response, status  # HTTP helpers

from app.db import get_connection
from app.schemas.transfers import CreateTransferRequest, TransferResponse
from app.services import transfers as transfers_service

router = APIRouter(tags=["transfers"])

# FastAPI dependency style preferred by ruff B008.
Conn = Annotated[Any, Depends(get_connection)]


@router.post(
    "/transfers",
    response_model=TransferResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a PENDING transfer",
    responses={
        400: {"description": "Invalid input or missing customer/recipient"},
        409: {"description": "Idempotency key reused with a different payload"},
        503: {"description": "Database unavailable"},
    },
)
def create_transfer(
    body: CreateTransferRequest,
    response: Response,
    conn: Conn,
    idempotency_key_header: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> TransferResponse:
    """Validate ownership, compute fee via calculate_fee, save as PENDING, return 201."""

    key = transfers_service.validate_idempotency_key(idempotency_key_header)
    row, replayed = transfers_service.create_transfer(conn, body, key)
    response.headers["Location"] = f"/transfers/{row['id']}"
    if replayed:
        response.headers["Idempotent-Replayed"] = "true"
    return TransferResponse.model_validate(row)


@router.get(
    "/transfers/{transfer_id}",
    response_model=TransferResponse,
    summary="Get one transfer by id",
    responses={
        400: {"description": "Invalid path id"},
        404: {"description": "Transfer not found"},
        503: {"description": "Database unavailable"},
    },
)
def get_transfer(
    transfer_id: Annotated[int, Path(gt=0)],
    conn: Conn,
) -> TransferResponse:
    """Return one transfer or 404."""

    row = transfers_service.get_transfer(conn, transfer_id)
    return TransferResponse.model_validate(row)


@router.patch(
    "/transfers/{transfer_id}/cancel",
    response_model=TransferResponse,
    summary="Cancel a PENDING transfer",
    responses={
        404: {"description": "Transfer not found"},
        409: {"description": "Transfer is not PENDING"},
        503: {"description": "Database unavailable"},
    },
)
def cancel_transfer(
    transfer_id: Annotated[int, Path(gt=0)],
    conn: Conn,
) -> TransferResponse:
    """Cancel only when status is PENDING; race-safe conditional UPDATE."""

    row = transfers_service.cancel_transfer(conn, transfer_id)
    return TransferResponse.model_validate(row)
