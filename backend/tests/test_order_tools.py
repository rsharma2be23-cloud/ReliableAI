from concurrent.futures import ThreadPoolExecutor

import pytest
from pydantic import ValidationError

from reliable_ai.database.connection import DemoDatabase
from reliable_ai.database.seed import seed_demo_data
from reliable_ai.tools.order_tools import (
    check_refund_eligibility,
    lookup_order,
    request_refund,
)
from reliable_ai.tools.schemas import (
    OrderLookupInput,
    RefundEligibilityInput,
    RefundRequestInput,
)


@pytest.fixture
def database(tmp_path):
    database = DemoDatabase(tmp_path / "orders.sqlite3")
    database.initialize()
    seed_demo_data(database)
    return database


def test_database_initialization_and_seed_are_repeatable(tmp_path):
    database = DemoDatabase(tmp_path / "orders.sqlite3")
    first = seed_demo_data(database)
    second = seed_demo_data(database)

    assert (first.orders_inserted, first.refunds_inserted) == (5, 1)
    assert (second.orders_inserted, second.refunds_inserted) == (0, 0)
    assert database.count_rows("orders") == 5
    assert database.count_rows("refunds") == 1


def test_lookup_returns_owned_order_and_hides_missing_or_unauthorized(database):
    result = lookup_order(
        OrderLookupInput(order_id="ORD-DEMO-1001", customer_id="CUST-DEMO-ALPHA"),
        database,
    )
    assert result.found is True
    assert result.reason_code == "ORDER_FOUND"
    assert result.order.amount_cents == 4999

    missing = lookup_order(
        OrderLookupInput(order_id="ORD-UNKNOWN", customer_id="CUST-DEMO-ALPHA"),
        database,
    )
    unauthorized = lookup_order(
        OrderLookupInput(order_id="ORD-DEMO-1001", customer_id="CUST-DEMO-BETA"),
        database,
    )
    assert missing.model_dump() == unauthorized.model_dump()
    assert missing.reason_code == "ORDER_NOT_FOUND"


@pytest.mark.parametrize(
    ("order_id", "customer_id", "eligible", "reason"),
    [
        ("ORD-DEMO-1001", "CUST-DEMO-ALPHA", True, "ELIGIBLE"),
        ("ORD-DEMO-1002", "CUST-DEMO-BETA", False, "ALREADY_REFUNDED"),
        ("ORD-DEMO-1003", "CUST-DEMO-ALPHA", False, "ORDER_NOT_DELIVERED"),
        ("ORD-DEMO-1004", "CUST-DEMO-ALPHA", False, "NOT_REFUND_ELIGIBLE"),
        ("ORD-DEMO-1001", "CUST-DEMO-BETA", False, "ORDER_NOT_FOUND"),
    ],
)
def test_refund_eligibility(database, order_id, customer_id, eligible, reason):
    result = check_refund_eligibility(
        RefundEligibilityInput(order_id=order_id, customer_id=customer_id), database
    )
    assert result.eligible is eligible
    assert result.reason_code == reason
    assert (result.offer is not None) is eligible


def test_request_refund_creates_simulated_refund_and_replays_idempotently(database):
    request = RefundRequestInput(
        order_id="ORD-DEMO-1001",
        customer_id="CUST-DEMO-ALPHA",
        idempotency_key="request-1001-1",
    )
    created = request_refund(request, database)
    replay = request_refund(request, database)

    assert created.success is True
    assert created.created is True
    assert created.reason_code == "REFUND_CREATED"
    assert created.refund.status == "simulated"
    assert replay.success is True
    assert replay.created is False
    assert replay.reason_code == "IDEMPOTENT_REPLAY"
    assert replay.refund == created.refund
    assert database.count_rows("refunds") == 2


def test_idempotency_key_cannot_be_reused_for_another_order(database):
    first = RefundRequestInput(
        order_id="ORD-DEMO-1001", customer_id="CUST-DEMO-ALPHA", idempotency_key="shared-key"
    )
    second = RefundRequestInput(
        order_id="ORD-DEMO-1005", customer_id="CUST-DEMO-GAMMA", idempotency_key="shared-key"
    )
    assert request_refund(first, database).reason_code == "REFUND_CREATED"
    result = request_refund(second, database)
    assert result.success is False
    assert result.reason_code == "IDEMPOTENCY_KEY_CONFLICT"
    assert database.count_rows("refunds") == 2


def test_already_refunded_order_is_not_refunded_again(database):
    result = request_refund(
        RefundRequestInput(
            order_id="ORD-DEMO-1002",
            customer_id="CUST-DEMO-BETA",
            idempotency_key="another-refund-key",
        ),
        database,
    )
    assert result.success is False
    assert result.reason_code == "ALREADY_REFUNDED"
    assert database.count_rows("refunds") == 1


def test_invalid_inputs_are_rejected():
    with pytest.raises(ValidationError):
        OrderLookupInput(order_id=" ", customer_id="CUST-DEMO-ALPHA")
    with pytest.raises(ValidationError):
        OrderLookupInput(order_id="ORD/1001", customer_id="CUST-DEMO-ALPHA")
    with pytest.raises(ValidationError):
        RefundRequestInput(
            order_id="ORD-1", customer_id="CUST-1", idempotency_key="bad key"
        )
    with pytest.raises(ValidationError):
        RefundRequestInput(
            order_id="ORD-1", customer_id="CUST-1", idempotency_key="x" * 129
        )


def test_database_failures_return_safe_results_and_rollback(tmp_path, database):
    broken_database = DemoDatabase(tmp_path / "not_initialized.sqlite3")
    result = lookup_order(
        OrderLookupInput(order_id="ORD-DEMO-1001", customer_id="CUST-DEMO-ALPHA"),
        broken_database,
    )
    assert result.reason_code == "DATABASE_ERROR"
    assert "path" not in str(result.model_dump()).lower()

    with database.transaction(immediate=True) as connection:
        connection.execute(
            """CREATE TRIGGER reject_refund BEFORE INSERT ON refunds
               BEGIN SELECT RAISE(ABORT, 'simulated failure'); END"""
        )
    failed = request_refund(
        RefundRequestInput(
            order_id="ORD-DEMO-1001",
            customer_id="CUST-DEMO-ALPHA",
            idempotency_key="rollback-key",
        ),
        database,
    )
    assert failed.reason_code == "DATABASE_ERROR"
    assert database.count_rows("refunds") == 1


def test_concurrent_duplicate_refund_requests_create_one_record(database):
    request = RefundRequestInput(
        order_id="ORD-DEMO-1001",
        customer_id="CUST-DEMO-ALPHA",
        idempotency_key="concurrent-key",
    )
    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda _: request_refund(request, database), range(2)))

    assert sorted(result.reason_code for result in results) == [
        "IDEMPOTENT_REPLAY",
        "REFUND_CREATED",
    ]
    assert database.count_rows("refunds") == 2
