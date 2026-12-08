"""Transfer business rules: ownership checks, fees, cancel and idempotency."""

from __future__ import annotations  # postpone annotation evaluation

import logging  # structured transfer events
import re  # validate optional Idempotency-Key header
from typing import Any  # connection typing

from psycopg import errors as pg_errors  # map unexpected constraint hits to 400

from app.domain.fees import calculate_fee  # single source of fee truth
from app.domain.money import to_money  # quantise total
from app.domain.statuses import TransferStatus  # allowed status filter values
from app.errors import (
    CustomerNotFoundError,
    IdempotencyKeyReusedError,
    InvalidStatusFilterError,
    RecipientNotFoundError,
    TransferNotCancellableError,
    TransferNotFoundError,
    ValidationFailedError,
)
from app.repositories import customers as customers_repo
from app.repositories import recipients as recipients_repo
from app.repositories import transfers as transfers_repo
from app.schemas.transfers import CreateTransferRequest

logger = logging.getLogger("wiremit.transfers")

# Idempotency-Key: 1..100 chars of letters, digits, underscore or hyphen.
_IDEMPOTENCY_KEY_RE = re.compile(r"^[A-Za-z0-9_-]{1,100}$")


def validate_idempotency_key(raw: str | None) -> str | None:
    """Return a cleaned key, None when absent, or raise ValidationFailedError."""

    if raw is None:
        return None  # header omitted entirely is optional
    key = raw.strip()
    if key == "" or not _IDEMPOTENCY_KEY_RE.fullmatch(key):
        # Empty or illegal values are invalid input (brief/contract: 400).
        raise ValidationFailedError(
            "Idempotency-Key must be 1 to 100 characters: letters, digits, _ or -",
            details=[{"field": "Idempotency-Key", "issue": "invalid format"}],
        )
    return key


def create_transfer(
    conn: Any, request: CreateTransferRequest, idempotency_key: str | None
) -> tuple[dict[str, Any], bool]:
    """Create a PENDING transfer; return (row, replayed)."""

    with conn.transaction():  # one atomic unit for checks + insert
        if not customers_repo.exists(conn, request.customer_id):
            raise CustomerNotFoundError(request.customer_id, status_code=400)  # brief: invalid input
        if not recipients_repo.belongs_to_customer(conn, request.recipient_id, request.customer_id):
            raise RecipientNotFoundError()  # same message for missing or foreign
        fee = calculate_fee(request.amount)  # domain fee, never duplicated here
        total = to_money(request.amount + fee)  # amount + fee as money
        try:
            row = transfers_repo.insert(
                conn,
                customer_id=request.customer_id,
                recipient_id=request.recipient_id,
                amount=request.amount,
                fee=fee,
                total=total,
                idempotency_key=idempotency_key,
            )
        except (pg_errors.ForeignKeyViolation, pg_errors.CheckViolation) as exc:
            # Safety net if a race bypasses the service checks; should be rare.
            raise ValidationFailedError("transfer could not be saved") from exc

        if row is None:
            # Idempotency conflict: load the existing row and decide replay vs reuse error.
            existing = transfers_repo.get_by_idempotency_key(conn, request.customer_id, idempotency_key or "")
            if existing is None:
                raise ValidationFailedError("idempotency conflict could not be resolved")
            same_payload = existing["recipient_id"] == request.recipient_id and existing["amount"] == request.amount
            if not same_payload:
                raise IdempotencyKeyReusedError()
            return existing, True  # replay: original transfer, no second row

        logger.info(
            "transfer_created",
            extra={
                "transfer_id": row["id"],
                "customer_id": request.customer_id,
                "amount": str(request.amount),
            },
        )
        return row, False


def get_transfer(conn: Any, transfer_id: int) -> dict[str, Any]:
    """Return one transfer or raise 404."""

    row = transfers_repo.get_by_id(conn, transfer_id)
    if row is None:
        raise TransferNotFoundError(transfer_id)
    return row


def cancel_transfer(conn: Any, transfer_id: int) -> dict[str, Any]:
    """Cancel a PENDING transfer race-safely; 404 if missing, 409 if not PENDING."""

    with conn.transaction():
        row = transfers_repo.cancel_if_pending(conn, transfer_id)
        if row is not None:
            logger.info("transfer_cancelled", extra={"transfer_id": transfer_id})
            return row
        existing = transfers_repo.get_by_id(conn, transfer_id)
        if existing is None:
            raise TransferNotFoundError(transfer_id)
        raise TransferNotCancellableError(transfer_id, str(existing["status"]))


def list_customer_transfers(conn: Any, customer_id: int, status_raw: str | None) -> list[dict[str, Any]]:
    """List transfers for a customer; validate optional status filter."""

    if not customers_repo.exists(conn, customer_id):
        raise CustomerNotFoundError(customer_id, status_code=404)  # path resource missing
    status: str | None = None
    if status_raw is not None and status_raw.strip() != "":
        normalised = status_raw.strip().upper()
        allowed = [s.value for s in TransferStatus]
        if normalised not in allowed:
            raise InvalidStatusFilterError(allowed)
        status = normalised
    return transfers_repo.list_for_customer(conn, customer_id, status)
