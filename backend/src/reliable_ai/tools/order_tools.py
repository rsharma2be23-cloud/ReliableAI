"""Ownership-checked order lookup, refund eligibility, and simulated refunds."""

from __future__ import annotations

from datetime import datetime, timezone
import uuid

from reliable_ai.database.connection import DatabaseError, DemoDatabase
from reliable_ai.tools.schemas import (
    OrderDetails,
    OrderLookupInput,
    OrderLookupResult,
    RefundEligibilityInput,
    RefundEligibilityResult,
    RefundOffer,
    RefundRequestInput,
    RefundRequestResult,
    SimulatedRefund,
)

_REFUND_NAMESPACE = uuid.UUID("0ba7b725-9203-4d2a-89e9-29c992764a5f")


def _order_details(row) -> OrderDetails:
    return OrderDetails(
        order_id=row["order_id"],
        order_status=row["order_status"],
        amount_cents=row["amount_cents"],
        currency=row["currency"],
        purchased_at=row["purchased_at"],
        refund_eligible=bool(row["refund_eligible"]),
    )


def _refund_details(row) -> SimulatedRefund:
    return SimulatedRefund(
        refund_id=row["refund_id"],
        order_id=row["order_id"],
        amount_cents=row["amount_cents"],
        currency=row["currency"],
        status=row["status"],
        created_at=row["created_at"],
    )


def _get_order(connection, request: OrderLookupInput):
    return connection.execute(
        """
        SELECT order_id, customer_id, order_status, amount_cents, currency,
               purchased_at, refund_eligible
        FROM orders
        WHERE order_id = ? AND customer_id = ?
        """,
        (request.order_id, request.customer_id),
    ).fetchone()


def lookup_order(
    request: OrderLookupInput,
    database: DemoDatabase,
) -> OrderLookupResult:
    """Return an order only when both supplied identifiers match."""
    try:
        with database.transaction() as connection:
            row = _get_order(connection, request)
    except DatabaseError:
        return OrderLookupResult(found=False, reason_code="DATABASE_ERROR")

    if row is None:
        # Missing and unauthorized orders intentionally share the same result.
        return OrderLookupResult(found=False, reason_code="ORDER_NOT_FOUND")
    return OrderLookupResult(
        found=True,
        reason_code="ORDER_FOUND",
        order=_order_details(row),
    )


def _eligibility_result(connection, request: RefundEligibilityInput) -> RefundEligibilityResult:
    order = _get_order(connection, request)
    if order is None:
        return RefundEligibilityResult(eligible=False, reason_code="ORDER_NOT_FOUND")

    existing_refund = connection.execute(
        "SELECT 1 FROM refunds WHERE order_id = ?",
        (request.order_id,),
    ).fetchone()
    if existing_refund is not None:
        return RefundEligibilityResult(eligible=False, reason_code="ALREADY_REFUNDED")
    if order["order_status"] != "delivered":
        return RefundEligibilityResult(eligible=False, reason_code="ORDER_NOT_DELIVERED")
    if not bool(order["refund_eligible"]):
        return RefundEligibilityResult(eligible=False, reason_code="NOT_REFUND_ELIGIBLE")

    return RefundEligibilityResult(
        eligible=True,
        reason_code="ELIGIBLE",
        offer=RefundOffer(
            order_id=order["order_id"],
            amount_cents=order["amount_cents"],
            currency=order["currency"],
        ),
    )


def check_refund_eligibility(
    request: RefundEligibilityInput,
    database: DemoDatabase,
) -> RefundEligibilityResult:
    """Check ownership, order state, and previous refunds without mutation."""
    try:
        with database.transaction() as connection:
            return _eligibility_result(connection, request)
    except DatabaseError:
        return RefundEligibilityResult(eligible=False, reason_code="DATABASE_ERROR")


def request_refund(
    request: RefundRequestInput,
    database: DemoDatabase,
) -> RefundRequestResult:
    """Create one local simulated refund atomically and enforce idempotency."""
    try:
        with database.refund_transaction(request.order_id, request.idempotency_key) as connection:
            existing_key = connection.execute(
                "SELECT * FROM refunds WHERE idempotency_key = ?",
                (request.idempotency_key,),
            ).fetchone()
            if existing_key is not None:
                if (
                    existing_key["order_id"] == request.order_id
                    and existing_key["customer_id"] == request.customer_id
                ):
                    return RefundRequestResult(
                        success=True,
                        created=False,
                        reason_code="IDEMPOTENT_REPLAY",
                        refund=_refund_details(existing_key),
                    )
                return RefundRequestResult(
                    success=False,
                    created=False,
                    reason_code="IDEMPOTENCY_KEY_CONFLICT",
                )

            eligibility = _eligibility_result(
                connection,
                OrderLookupInput(order_id=request.order_id, customer_id=request.customer_id),
            )
            if not eligibility.eligible:
                return RefundRequestResult(
                    success=False,
                    created=False,
                    reason_code=eligibility.reason_code,
                )

            order = connection.execute(
                "SELECT order_id, customer_id, amount_cents, currency FROM orders "
                "WHERE order_id = ? AND customer_id = ?",
                (request.order_id, request.customer_id),
            ).fetchone()
            refund_id = str(uuid.uuid5(_REFUND_NAMESPACE, request.idempotency_key))
            created_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
            connection.execute(
                """
                INSERT INTO refunds (
                    refund_id, order_id, customer_id, amount_cents, currency,
                    status, idempotency_key, created_at
                ) VALUES (?, ?, ?, ?, ?, 'simulated', ?, ?)
                """,
                (
                    refund_id,
                    order["order_id"],
                    order["customer_id"],
                    order["amount_cents"],
                    order["currency"],
                    request.idempotency_key,
                    created_at,
                ),
            )
            refund = SimulatedRefund(
                refund_id=refund_id,
                order_id=order["order_id"],
                amount_cents=order["amount_cents"],
                currency=order["currency"],
                status="simulated",
                created_at=created_at,
            )
            return RefundRequestResult(
                success=True,
                created=True,
                reason_code="REFUND_CREATED",
                refund=refund,
            )
    except DatabaseError:
        return RefundRequestResult(
            success=False,
            created=False,
            reason_code="DATABASE_ERROR",
        )
