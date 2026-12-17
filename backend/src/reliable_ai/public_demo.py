"""Single-worker public demo with expiring, isolated fictional accounts."""

import os
import secrets
import time
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

import anyio
import certifi
from fastapi import Depends, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from psycopg import Error as PostgresError
from psycopg.conninfo import make_conninfo

from reliable_ai.agent.config import AgentSettings
from reliable_ai.api.operations import SessionChatBudget
from reliable_ai.api.routes.auth import get_current_user
from reliable_ai.auth.config import AuthSettings
from reliable_ai.auth.schemas import AccessTokenResponse, AuthenticatedUser
from reliable_ai.auth.tokens import create_access_token
from reliable_ai.database.connection import DatabaseError
from reliable_ai.database.postgres import PostgresDatabase
from reliable_ai.main import create_app

SESSION_LIMIT = 128
SESSION_MINUTES = 15
# Retain fixtures briefly after JWT expiry so in-flight operations can finish.
CLEANUP_GRACE_SECONDS = 60


def neon_conninfo(url: str) -> str:
    try:
        endpoint = urlsplit(url)
        options = dict(parse_qsl(endpoint.query, strict_parsing=True))
        if (
            endpoint.scheme == "postgresql"
            and (endpoint.hostname or "").endswith(".neon.tech")
            and "-pooler." not in (endpoint.hostname or "")
            and endpoint.port in (None, 5432)
            and endpoint.path == "/reliableai_public"
            and endpoint.username
            and endpoint.password
            and not endpoint.fragment
            and set(options) <= {"sslmode", "channel_binding"}
        ):
            return make_conninfo(
                url,
                sslmode="verify-full",
                sslrootcert=certifi.where(),
                channel_binding="require",
            )
    except (ValueError, PostgresError):
        pass
    raise ValueError(
        "Provide a dedicated direct Neon URL for reliableai_public"
    ) from None


def migrate_sessions(database):
    database.initialize()
    with database.transaction() as connection:
        connection.execute("SELECT pg_advisory_xact_lock(91453)")
        connection.execute(
            """CREATE TABLE IF NOT EXISTS public_demo_sessions (
                username TEXT PRIMARY KEY REFERENCES demo_users(username) ON DELETE CASCADE,
                expires_at BIGINT NOT NULL
            )"""
        )


def issue_session(database, auth):
    ident = secrets.token_hex(16).upper()
    username = f"visitor-{ident}"
    customer = f"CUST-{ident}"
    now = int(time.time())
    with database.transaction() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(91453)")
        expired = conn.execute(
            """SELECT s.username, u.customer_id FROM public_demo_sessions s
               JOIN demo_users u ON u.username = s.username WHERE s.expires_at <= ?""",
            (now - CLEANUP_GRACE_SECONDS,),
        ).fetchall()
        for row in expired:
            conn.execute(
                "DELETE FROM refunds WHERE customer_id = ?", (row["customer_id"],)
            )
            conn.execute(
                "DELETE FROM orders WHERE customer_id = ?", (row["customer_id"],)
            )
            conn.execute(
                "DELETE FROM demo_users WHERE username = ?", (row["username"],)
            )
        if (
            conn.execute("SELECT COUNT(*) AS n FROM public_demo_sessions").fetchone()[
                "n"
            ]
            >= SESSION_LIMIT
        ):
            raise HTTPException(503, "Demo is at capacity. Try again in a few minutes.")
        conn.execute(
            "INSERT INTO demo_users VALUES (?, ?, ?)", (username, customer, "disabled")
        )
        conn.execute(
            "INSERT INTO public_demo_sessions VALUES (?, ?)",
            (username, now + auth.token_expire_minutes * 60 + 5),
        )
        conn.execute(
            "INSERT INTO orders VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                f"ORD-{ident}",
                customer,
                "delivered",
                4999,
                "USD",
                datetime.now(UTC).isoformat(),
                1,
            ),
        )
        token, expires = create_access_token(
            username=username, customer_id=customer, settings=auth
        )
    return AccessTokenResponse(
        access_token=token,
        expires_in=expires,
        user=AuthenticatedUser(username=username, customer_id=customer),
    )


def create_public_app(database, secret: str, static_root: Path):
    auth = AuthSettings(secret, SESSION_MINUTES)
    app = create_app(
        database=database,
        auth_settings=auth,
        agent_settings=AgentSettings(max_retries=0, routing="policy"),
        expose_docs=False,
    )
    app.state.public_demo = True
    app.state.chat_budget = SessionChatBudget()
    base_lifespan = app.router.lifespan_context

    @asynccontextmanager
    async def lifespan(application):
        # Bound DB connections, worker threads and request memory in one process.
        anyio.to_thread.current_default_thread_limiter().total_tokens = 8
        migrate_sessions(database)
        async with base_lifespan(application):
            if not application.state.intent_model.is_loaded:
                raise RuntimeError("Public intent model failed startup validation")
            yield

    app.router.lifespan_context = lifespan

    @app.post("/api/v1/auth/public-session", response_model=AccessTokenResponse)
    def public_session():
        try:
            return issue_session(database, auth)
        except DatabaseError:
            raise HTTPException(503, "Demo database is unavailable") from None

    @app.post("/api/v1/auth/logout")
    def revoke_session(user: AuthenticatedUser = Depends(get_current_user)):
        now = int(time.time())
        try:
            with database.transaction() as connection:
                connection.execute(
                    "UPDATE public_demo_sessions SET expires_at = ? "
                    "WHERE username = ? AND expires_at > ?",
                    (now, user.username, now),
                )
        except DatabaseError:
            raise HTTPException(503, "Demo database is unavailable") from None
        return {"revoked": True}

    @app.middleware("http")
    async def public_headers(request, call_next):
        if request.url.path.startswith("/api/") and request.headers.get(
            "sec-fetch-site"
        ) in {"cross-site", "same-site"}:
            return JSONResponse({"detail": "Use the demo website"}, status_code=403)
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'self'"
        )
        return response

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(
            static_root / "index.html", headers={"Cache-Control": "no-cache"}
        )

    app.mount("/assets", StaticFiles(directory=static_root / "assets"), name="assets")
    return app


def app_factory():
    conninfo = neon_conninfo(os.getenv("RELIABLEAI_DATABASE_URL", ""))
    database = PostgresDatabase(conninfo, timeout_seconds=2)
    return create_public_app(
        database, os.getenv("RELIABLEAI_AUTH_SECRET", ""), Path("/app/web")
    )
