import os
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from reliable_ai.agent.config import AgentSettings
from reliable_ai.auth.seed import seed_demo_users
from reliable_ai.database.connection import (
    configured_database,
    DatabaseError,
    SCHEMA_SQL,
)
from reliable_ai.database.seed import seed_demo_data
from reliable_ai.tools.order_tools import (
    lookup_order,
    check_refund_eligibility,
    request_refund,
)
from reliable_ai.tools.schemas import (
    OrderLookupInput,
    RefundEligibilityInput,
    RefundRequestInput,
)


def test_legacy_upgrade_and_newer_version(tmp_path):
    db = configured_database(tmp_path / "old.sqlite3")
    with sqlite3.connect(db.path) as conn:
        conn.executescript(SCHEMA_SQL)
        conn.execute(
            "INSERT INTO orders VALUES ('legacy','owner','delivered',99,'USD','2026',1)"
        )
    db.initialize()
    db.initialize()
    assert db.count_rows("orders") == 1
    with db.transaction() as conn:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 1
        conn.execute("PRAGMA user_version=2")
    with pytest.raises(DatabaseError):
        db.initialize()


def test_invalid_dsn(monkeypatch):
    with pytest.raises(ValueError, match="HTTPS"):
        AgentSettings(provider="openai", base_url="http://invalid.example")
    monkeypatch.setenv("RELIABLEAI_DATABASE_URL", "unknown://invalid")
    with pytest.raises(ValueError, match="PostgreSQL"):
        configured_database()


@pytest.mark.parametrize(
    "engine",
    ["sqlite"] + (["postgres"] if os.getenv("RELIABLEAI_TEST_POSTGRES_URL") else []),
)
def test_isolation_and_concurrent_writers(monkeypatch, engine):
    if engine == "postgres":
        url = os.environ["RELIABLEAI_TEST_POSTGRES_URL"]
        assert url.endswith("@127.0.0.1:5432/reliableai_ci")
        monkeypatch.setenv("RELIABLEAI_DATABASE_URL", url)
    db = configured_database()
    assert seed_demo_data(db).orders_inserted == 5
    assert seed_demo_users(db).users_inserted == 2
    assert db.get_auth_user("demo-alpha")["customer_id"] == "CUST-DEMO-ALPHA"
    other = dict(order_id="ORD-DEMO-1001", customer_id="CUST-DEMO-BETA")
    assert not lookup_order(OrderLookupInput(**other), db).found
    assert not check_refund_eligibility(RefundEligibilityInput(**other), db).eligible
    assert (
        request_refund(
            RefundRequestInput(**other, idempotency_key="denied"), db
        ).reason_code
        == "ORDER_NOT_FOUND"
    )
    owner = dict(other, customer_id="CUST-DEMO-ALPHA")
    assert lookup_order(OrderLookupInput(**owner), db).found

    def race(order, keys):
        gate = Barrier(len(keys), timeout=10)

        def write(key):
            gate.wait()
            return request_refund(
                RefundRequestInput(**order, idempotency_key=key), db
            ).reason_code

        with ThreadPoolExecutor(len(keys)) as pool:
            return list(pool.map(write, keys))

    statuses = race(owner, ["shared"] * 8)
    assert (
        statuses.count("REFUND_CREATED") == 1
        and statuses.count("IDEMPOTENT_REPLAY") == 7
    )
    more = dict(order_id="ORD-DEMO-1005", customer_id="CUST-DEMO-GAMMA")
    statuses = race(more, [f"distinct-{i}" for i in range(8)])
    assert (
        statuses.count("REFUND_CREATED") == 1
        and statuses.count("ALREADY_REFUNDED") == 7
    )
    reopened = configured_database()
    assert seed_demo_data(reopened).refunds_inserted == 0
    assert seed_demo_users(reopened).users_inserted == 0
    assert reopened.count_rows("refunds") == 3


def test_backup_cannot_replace_existing_database(tmp_path):
    from reliable_ai.database.snapshot import copy_database
    db = configured_database()
    seed_demo_data(db)
    backup = tmp_path / "snapshot.sqlite3"
    copy_database(db.path, backup)
    with pytest.raises(FileExistsError):
        copy_database(backup, db.path)
    restored = tmp_path / "verified.sqlite3"
    copy_database(backup, restored)
    assert configured_database(restored).count_rows("orders") == 5


def test_readiness_detects_lost_database(tmp_path):
    from test_auth import make_auth_client
    client, db = make_auth_client(tmp_path)
    with client:
        assert client.get("/ready").status_code == 200
        db.path = tmp_path / "unavailable.sqlite3"
        assert client.get("/ready").status_code == 503
        assert client.get("/health").status_code == 200
