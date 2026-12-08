"""Transfer lifecycle statuses allowed by the Wiremit brief."""

from __future__ import annotations  # postpone annotation evaluation

from enum import StrEnum  # string enum so values serialise as plain text


class TransferStatus(StrEnum):
    """The four statuses stored in transfers.status."""

    PENDING = "PENDING"  # created and waiting
    PAID = "PAID"  # money moved (set by a future payment processor)
    FAILED = "FAILED"  # payment attempt failed
    CANCELLED = "CANCELLED"  # cancelled while still PENDING


# Only PENDING transfers may be cancelled through this API.
CANCELLABLE = {TransferStatus.PENDING}
