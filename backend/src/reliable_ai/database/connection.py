"""SQLite connection, schema, and transaction management for the demo DB."""

from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

PROJECT_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_DATABASE_PATH = PROJECT_ROOT / "data" / "reliable_ai_demo.sqlite3"

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS orders (
    order_id TEXT PRIMARY KEY CHECK(length(order_id) BETWEEN 1 AND 64),
    customer_id TEXT NOT NULL CHECK(length(customer_id) BETWEEN 1 AND 64),
    order_status TEXT NOT NULL CHECK(order_status IN ('delivered', 'cancelled', 'processing', 'shipped')),
    amount_cents INTEGER NOT NULL CHECK(amount_cents > 0),
    currency TEXT NOT NULL CHECK(length(currency) = 3 AND currency = upper(currency)),
    purchased_at TEXT NOT NULL,
    refund_eligible INTEGER NOT NULL CHECK(refund_eligible IN (0, 1)),
    UNIQUE(order_id, customer_id)
);

CREATE INDEX IF NOT EXISTS idx_orders_customer_status
    ON orders(customer_id, order_status);

CREATE TABLE IF NOT EXISTS demo_users (
    username TEXT PRIMARY KEY CHECK(length(username) BETWEEN 1 AND 64),
    customer_id TEXT NOT NULL UNIQUE CHECK(length(customer_id) BETWEEN 1 AND 64),
    password_hash TEXT NOT NULL CHECK(length(password_hash) > 0)
);

CREATE TABLE IF NOT EXISTS refunds (
    refund_id TEXT PRIMARY KEY CHECK(length(refund_id) BETWEEN 1 AND 64),
    order_id TEXT NOT NULL UNIQUE,
    customer_id TEXT NOT NULL,
    amount_cents INTEGER NOT NULL CHECK(amount_cents > 0),
    currency TEXT NOT NULL CHECK(length(currency) = 3 AND currency = upper(currency)),
    status TEXT NOT NULL CHECK(status = 'simulated'),
    idempotency_key TEXT NOT NULL UNIQUE CHECK(length(idempotency_key) BETWEEN 1 AND 128),
    created_at TEXT NOT NULL,
    FOREIGN KEY(order_id, customer_id) REFERENCES orders(order_id, customer_id)
);

CREATE INDEX IF NOT EXISTS idx_refunds_customer ON refunds(customer_id);
"""


class DatabaseError(RuntimeError):
    """Safe database failure that does not expose SQL or filesystem details."""


def default_database_path() -> Path:
    """Return the configured database path or the ignored local default."""
    configured_path = os.getenv("RELIABLEAI_DATABASE_PATH", "").strip()
    return Path(configured_path) if configured_path else DEFAULT_DATABASE_PATH


def configured_database(path: Path | None = None, *, timeout_seconds: float = 10):
    """An explicit SQLite path always wins, including for offline evaluation."""
    url = os.getenv("RELIABLEAI_DATABASE_URL", "").strip()
    if path is None and url:
        if not url.startswith("postgresql://"):
            raise ValueError("Expected a PostgreSQL URL for RELIABLEAI_DATABASE_URL")
        from reliable_ai.database.postgres import PostgresDatabase
        return PostgresDatabase(url, timeout_seconds=timeout_seconds)
    return DemoDatabase(path or default_database_path(), timeout_seconds=timeout_seconds)


class DemoDatabase:
    """Opens a fresh SQLite connection per operation and manages transactions."""

    def __init__(self, path: Path, *, timeout_seconds: float = 10.0) -> None:
        self.path = Path(path)
        self.timeout_seconds = timeout_seconds

    def _connect(self) -> sqlite3.Connection:
        if not self.path.is_file():
            raise DatabaseError("Demo database is not initialized")
        try:
            connection = sqlite3.connect(
                self.path,
                timeout=self.timeout_seconds,
                isolation_level=None,
            )
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON")
            connection.execute(f"PRAGMA busy_timeout = {int(self.timeout_seconds * 1000)}")
            return connection
        except sqlite3.Error:
            if "connection" in locals():
                connection.close()
            raise DatabaseError("Demo database connection failed") from None

    def initialize(self) -> None:
        """Create the schema and indexes if they do not already exist."""
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            connection = sqlite3.connect(self.path, timeout=self.timeout_seconds)
            try:
                connection.execute("PRAGMA foreign_keys = ON")
                connection.execute("BEGIN IMMEDIATE")
                version = connection.execute("PRAGMA user_version").fetchone()[0]
                if version > 1:
                    raise DatabaseError("Unsupported database version")
                if version == 0:
                    # v1 also adopts the existing unversioned demo schema in place.
                    for statement in SCHEMA_SQL.split(";"):
                        if statement.strip():
                            connection.execute(statement)
                    connection.execute("PRAGMA user_version = 1")
                connection.commit()
            finally:
                connection.close()
        except (OSError, sqlite3.Error):
            raise DatabaseError("Demo database initialization failed") from None

    @contextmanager
    def transaction(self, *, immediate: bool = False) -> Iterator[sqlite3.Connection]:
        """Run a transaction, rolling it back on any failure."""
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE" if immediate else "BEGIN")
            yield connection
            connection.commit()
        except sqlite3.Error:
            if connection.in_transaction:
                connection.rollback()
            raise DatabaseError("Demo database operation failed") from None
        except BaseException:
            if connection.in_transaction:
                connection.rollback()
            raise
        finally:
            connection.close()

    def refund_transaction(self, order_id: str, key: str):
        return self.transaction(immediate=True)

    def count_rows(self, table_name: str) -> int:
        """Return a table row count for local operations and tests."""
        allowed_tables = {"orders", "refunds"}
        if table_name not in allowed_tables:
            raise ValueError("Unsupported table")
        try:
            with self.transaction() as connection:
                row = connection.execute(f"SELECT COUNT(*) AS total FROM {table_name}").fetchone()
                return int(row["total"])
        except DatabaseError:
            raise

    def get_auth_user(self, username: str) -> dict[str, str] | None:
        """Load an auth record for login/token validation (hash stays internal)."""
        try:
            with self.transaction() as connection:
                row = connection.execute(
                    "SELECT username, customer_id, password_hash FROM demo_users WHERE username = ?",
                    (username,),
                ).fetchone()
                return dict(row) if row is not None else None
        except DatabaseError:
            raise

    def create_auth_user_if_missing(
        self, *, username: str, customer_id: str, password_hash: str
    ) -> int:
        """Insert a hashed demo-user record without changing seeded credentials."""
        try:
            with self.transaction(immediate=True) as connection:
                cursor = connection.execute(
                    """INSERT INTO demo_users (username, customer_id, password_hash)
                    VALUES (?, ?, ?) ON CONFLICT(username) DO NOTHING""",
                    (username, customer_id, password_hash),
                )
                return cursor.rowcount
        except DatabaseError:
            raise
