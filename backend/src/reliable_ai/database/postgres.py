"""Optional PostgreSQL storage for concurrent demo deployments."""

from contextlib import contextmanager
import math

import psycopg
from psycopg.rows import dict_row

from reliable_ai.database.connection import DatabaseError, DemoDatabase, SCHEMA_SQL


class Session:
    """Adapt the fixed qmark statements in our repository. Values stay bound."""

    def __init__(self, connection):
        self.connection = connection

    def execute(self, sql, args=None):
        return self.connection.execute(sql.replace("?", "%s"), args)


class PostgresDatabase(DemoDatabase):
    def __init__(self, url, *, timeout_seconds):
        self._url = url
        self.timeout_seconds = timeout_seconds

    @contextmanager
    def transaction(self, *, immediate=False):
        ms = max(1, int(self.timeout_seconds * 1000))
        try:
            with psycopg.connect(
                self._url,
                row_factory=dict_row,
                connect_timeout=max(2, math.ceil(self.timeout_seconds)),
                options=f"-c lock_timeout={ms} -c statement_timeout={ms}",
            ) as connection:
                yield Session(connection)
        except psycopg.Error:
            raise DatabaseError("Database operation failed") from None

    def initialize(self):
        with self.transaction() as conn:
            conn.execute("SELECT pg_advisory_xact_lock(91452)")
            conn.execute(
                "CREATE TABLE IF NOT EXISTS reliableai_migrations (version INTEGER PRIMARY KEY)"
            )
            version = conn.execute(
                "SELECT COALESCE(MAX(version),0) AS v FROM reliableai_migrations"
            ).fetchone()["v"]
            if version > 1:
                raise DatabaseError("Unsupported database version")
            if version == 0:
                conn.execute(SCHEMA_SQL)
                conn.execute("INSERT INTO reliableai_migrations VALUES (1)")

    @contextmanager
    def refund_transaction(self, order_id, key):
        # Fixed namespace order. Under READ COMMITTED the next query sees the
        # winner's commit, including when the same key is used for another order.
        with self.transaction() as conn:
            conn.execute("SET TRANSACTION ISOLATION LEVEL READ COMMITTED")
            conn.execute("SELECT pg_advisory_xact_lock(1, hashtext(?))", (order_id,))
            conn.execute("SELECT pg_advisory_xact_lock(2, hashtext(?))", (key,))
            yield conn
