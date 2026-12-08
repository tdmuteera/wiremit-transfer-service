"""Transfer request and response models with camelCase JSON and strict money."""

from __future__ import annotations  # postpone annotation evaluation

from datetime import UTC, datetime  # created_at / updated_at normalised to UTC
from decimal import Decimal  # money fields
from typing import Annotated, Any, Literal  # Annotated validators and literals

from pydantic import (  # v2 models and serializers
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StrictInt,
    field_serializer,
)
from pydantic.alias_generators import to_camel  # customerId style aliases

from app.domain.money import parse_amount  # shared amount rules for API and domain


def _parse_amount_field(value: object) -> Decimal:
    """Run parse_amount so JSON floats go through str() and never float arithmetic."""

    return parse_amount(value)  # raises ValueError → Pydantic validation error → 400


class ApiModel(BaseModel):
    """Shared config: camelCase aliases, populate by name, forbid unknowns on requests."""

    model_config = ConfigDict(
        alias_generator=to_camel,  # customer_id → customerId
        populate_by_name=True,  # accept snake_case in Python constructors
        from_attributes=True,  # allow building from dict rows
    )


class CreateTransferRequest(ApiModel):
    """Body for POST /transfers."""

    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        extra="forbid",  # unknown fields are invalid input
    )

    customer_id: Annotated[StrictInt, Field(gt=0)]  # reject bool/str/0/-1
    recipient_id: Annotated[StrictInt, Field(gt=0)]  # reject bool/str/0/-1
    amount: Annotated[Decimal, BeforeValidator(_parse_amount_field)]  # 10..1000, ≤2 decimals


class TransferResponse(ApiModel):
    """One transfer as returned by create/get/cancel/list."""

    id: int
    customer_id: int
    recipient_id: int
    amount: Decimal
    fee: Decimal
    total: Decimal
    currency: str
    status: str
    created_at: datetime
    updated_at: datetime

    @field_serializer("amount", "fee", "total")
    def serialize_money(self, value: Decimal) -> str:
        """Money leaves the API as strings with exactly two decimals."""

        return f"{value:.2f}"

    @field_serializer("created_at", "updated_at")
    def serialize_datetime(self, value: datetime) -> str:
        """Timestamps are ISO 8601 UTC with a Z suffix."""

        aware = value if value.tzinfo is not None else value.replace(tzinfo=UTC)
        return aware.astimezone(UTC).isoformat().replace("+00:00", "Z")


class TransferListResponse(ApiModel):
    """List payload for GET /customers/{id}/transfers."""

    items: list[TransferResponse]
    count: int


class HealthResponse(BaseModel):
    """Successful health body is exactly {\"status\": \"ok\"}."""

    status: Literal["ok"]


class HealthUnavailableResponse(BaseModel):
    """Health failure body includes status unavailable plus the shared error object."""

    status: Literal["unavailable"]
    error: dict[str, Any]
    requestId: str
