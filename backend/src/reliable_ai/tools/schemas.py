"""Strict typed inputs and outputs for deterministic customer-support tools."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Identifier = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=1,
        max_length=64,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]*$",
    ),
]
IdempotencyKey = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=1,
        max_length=128,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]*$",
    ),
]


class StrictToolModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class OrderLookupInput(StrictToolModel):
    order_id: Identifier
    customer_id: Identifier


class RefundEligibilityInput(StrictToolModel):
    order_id: Identifier
    customer_id: Identifier


class RefundRequestInput(StrictToolModel):
    order_id: Identifier
    customer_id: Identifier
    idempotency_key: IdempotencyKey


class OrderDetails(BaseModel):
    order_id: str
    order_status: Literal["delivered", "cancelled", "processing", "shipped"]
    amount_cents: int = Field(gt=0)
    currency: str
    purchased_at: str
    refund_eligible: bool


class OrderLookupResult(BaseModel):
    found: bool
    reason_code: Literal["ORDER_FOUND", "ORDER_NOT_FOUND", "DATABASE_ERROR"]
    order: OrderDetails | None = None


class RefundOffer(BaseModel):
    order_id: str
    amount_cents: int = Field(gt=0)
    currency: str


class RefundEligibilityResult(BaseModel):
    eligible: bool
    reason_code: Literal[
        "ELIGIBLE",
        "ORDER_NOT_FOUND",
        "ALREADY_REFUNDED",
        "ORDER_NOT_DELIVERED",
        "NOT_REFUND_ELIGIBLE",
        "DATABASE_ERROR",
    ]
    offer: RefundOffer | None = None


class SimulatedRefund(BaseModel):
    refund_id: str
    order_id: str
    amount_cents: int = Field(gt=0)
    currency: str
    status: Literal["simulated"]
    created_at: str


class RefundRequestResult(BaseModel):
    success: bool
    created: bool
    reason_code: Literal[
        "REFUND_CREATED",
        "IDEMPOTENT_REPLAY",
        "IDEMPOTENCY_KEY_CONFLICT",
        "ORDER_NOT_FOUND",
        "ALREADY_REFUNDED",
        "ORDER_NOT_DELIVERED",
        "NOT_REFUND_ELIGIBLE",
        "DATABASE_ERROR",
    ]
    refund: SimulatedRefund | None = None
