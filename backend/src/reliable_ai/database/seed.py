"""Create a small fictional and repeatable order/refund demo dataset."""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict, dataclass
from pathlib import Path

from reliable_ai.database.connection import DemoDatabase, default_database_path

DEMO_ORDERS = (
    ("ORD-DEMO-1001", "CUST-DEMO-ALPHA", "delivered", 4999, "USD", "2026-11-20T12:00:00+00:00", 1),
    ("ORD-DEMO-1002", "CUST-DEMO-BETA", "delivered", 2599, "USD", "2026-11-18T09:30:00+00:00", 1),
    ("ORD-DEMO-1003", "CUST-DEMO-ALPHA", "cancelled", 1299, "USD", "2026-11-22T15:00:00+00:00", 0),
    ("ORD-DEMO-1004", "CUST-DEMO-ALPHA", "delivered", 8499, "USD", "2026-11-21T10:00:00+00:00", 0),
    ("ORD-DEMO-1005", "CUST-DEMO-GAMMA", "delivered", 3299, "USD", "2026-11-19T08:15:00+00:00", 1),
)
DEMO_REFUNDS = (
    (
        "RFD-DEMO-1002",
        "ORD-DEMO-1002",
        "CUST-DEMO-BETA",
        2599,
        "USD",
        "simulated",
        "seed-refund-1002",
        "2026-11-25T12:00:00+00:00",
    ),
)


@dataclass(frozen=True)
class SeedSummary:
    orders_inserted: int
    refunds_inserted: int


def seed_demo_data(database: DemoDatabase) -> SeedSummary:
    """Initialize and safely seed fictional orders, without overwriting data."""
    database.initialize()
    orders_inserted = 0
    refunds_inserted = 0
    with database.transaction(immediate=True) as connection:
        for order in DEMO_ORDERS:
            cursor = connection.execute(
                """
                INSERT INTO orders (
                    order_id, customer_id, order_status, amount_cents, currency,
                    purchased_at, refund_eligible
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(order_id) DO NOTHING
                """,
                order,
            )
            orders_inserted += cursor.rowcount

        for refund in DEMO_REFUNDS:
            cursor = connection.execute(
                """
                INSERT INTO refunds (
                    refund_id, order_id, customer_id, amount_cents, currency,
                    status, idempotency_key, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(order_id) DO NOTHING
                """,
                refund,
            )
            refunds_inserted += cursor.rowcount

    return SeedSummary(orders_inserted, refunds_inserted)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=default_database_path())
    args = parser.parse_args()
    summary = seed_demo_data(DemoDatabase(args.database))
    print(json.dumps(asdict(summary), indent=2))


if __name__ == "__main__":
    main()
