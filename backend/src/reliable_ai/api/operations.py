"""Single-process demo controls. Aggregates never retain messages or identities."""

import asyncio
import json
import logging
import math
import time
import uuid
from collections import Counter, deque

from fastapi import Depends, HTTPException
from fastapi.responses import JSONResponse
from starlette.datastructures import MutableHeaders

from reliable_ai.api.routes.auth import get_current_user


class RequestTrace:
    """Observe response headers without creating an extra task or buffering the body."""

    def __init__(self, app, metrics):
        self.app = app
        self.metrics = metrics

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        request_id = uuid.uuid4().hex
        started = time.perf_counter()
        status = 500
        elapsed = None

        async def traced_send(message):
            nonlocal status, elapsed
            if message["type"] == "http.response.start":
                status = message["status"]
                elapsed = time.perf_counter() - started
                headers = MutableHeaders(scope=message)
                headers["X-Request-ID"] = request_id
                headers["X-Content-Type-Options"] = "nosniff"
                headers["X-Frame-Options"] = "DENY"
                headers["Referrer-Policy"] = "no-referrer"
                if scope["path"].startswith("/api/"):
                    headers["Cache-Control"] = "no-store"
            await send(message)

        try:
            await self.app(scope, receive, traced_send)
        finally:
            state = scope.get("state", {})
            if elapsed is None:
                elapsed = time.perf_counter() - started
            event = {
                "event": "http_request", "request_id": request_id,
                "route": getattr(scope.get("route"), "path", "unmatched"), "status": status,
                "duration_ms": round(elapsed * 1000, 3),
                "agent": state.get("agent_summary"),
            }
            self.metrics.record(event, state.get("prediction_fallback"))
            logging.getLogger("uvicorn.error").info(json.dumps(event))


class RequestGuard:
    """Bound uploads before the JSON parser, including chunked requests."""

    def __init__(self, app, *, public=False):
        self.app = app
        self.public = public
        self.windows = {"login": deque(), "api": deque(), "ready": deque()}

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        ready = self.public and scope["path"].rstrip("/") == "/ready"
        if not ready and not scope["path"].startswith("/api/"):
            return await self.app(scope, receive, send)
        login = scope["path"].rstrip("/") in {
            "/api/v1/auth/demo-login", "/api/v1/auth/public-session"
        }
        window = self.windows["ready" if ready else "login" if login else "api"]
        now = time.monotonic()
        while window and window[0] <= now - 60:
            window.popleft()
        limit = 12 if (login or ready) else (120 if self.public else 600)
        if len(window) >= limit:
            retry = str(max(1, math.ceil(window[0] + 60 - now)))
            return await JSONResponse(
                {"detail": "Too many requests"}, 429, headers={"Retry-After": retry}
            )(scope, receive, send)
        window.append(now)
        if scope["method"] != "POST":
            return await self.app(scope, receive, send)
        data = bytearray()
        try:
            async with asyncio.timeout(5):
                while True:
                    event = await receive()
                    if event["type"] == "http.disconnect":
                        return
                    chunk = event.get("body", b"")
                    if len(data) + len(chunk) > 16384:
                        return await JSONResponse({"detail": "Request too large"}, 413)(
                            scope, receive, send
                        )
                    data.extend(chunk)
                    if not event.get("more_body"):
                        break
        except TimeoutError:
            return await JSONResponse({"detail": "Upload timed out"}, 408)(
                scope, receive, send
            )

        async def replay():
            if data:
                body = bytes(data)
                data.clear()
                return {"type": "http.request", "body": body}
            return await receive()

        if not data:
            return await JSONResponse({"detail": "Missing request body"}, 422)(
                scope, receive, send
            )
        try:
            await self.app(scope, replay, send)
        except RecursionError:
            return await JSONResponse({"detail": "Invalid nesting"}, 422)(
                scope, receive, send
            )


class SessionChatBudget:
    """Limit verified visitors independently of spoofable network identifiers."""

    def __init__(self, limit=12):
        self.limit = limit
        self.windows = {}

    def check(self, username):
        # Called on the event loop after auth. No await between reading and reserving.
        now = time.monotonic()
        for key, window in list(self.windows.items()):
            while window and window[0] <= now - 60:
                window.popleft()
            if not window:
                del self.windows[key]
        window = self.windows.setdefault(username, deque())
        if len(window) >= self.limit:
            raise HTTPException(
                429, "Visitor chat limit reached",
                headers={"Retry-After": str(max(1, math.ceil(window[0] + 60 - now)))},
            )
        window.append(now)


class Metrics:
    def __init__(self):
        self.counts = Counter()
        self.latency = deque(maxlen=1024)

    def record(self, event, prediction):
        c = self.counts
        c["requests"] += 1
        c["http_errors"] += event["status"] >= 400
        c["auth_failures"] += event["status"] == 401
        c["rate_limited"] += event["status"] == 429
        self.latency.append(event["duration_ms"])
        agent = event["agent"]
        if agent:
            prediction = agent["requires_fallback"]
            c["agent_runs"] += 1
            c["agent_steps"] += agent["agent_steps"]
            c["tool_calls"] += agent["tool_calls"]
            c["execution_fallbacks"] += bool(agent["fallback_reason"])
            tool_timeout = any(
                step["tool_name"] and step["tool_result_status"] == "request_timeout"
                for step in agent["execution_trace"]
            )
            c["tool_timeouts"] += tool_timeout
            c["provider_fallbacks"] += not tool_timeout and agent["fallback_reason"] in {
                "missing_credentials",
                "provider_error",
                "request_timeout",
                "provider_rate_limited",
            }
            c["provider_retries"] += agent["provider_retries"]
            for step in agent["execution_trace"]:
                status = step["tool_result_status"]
                c["tool_failures"] += status == "DATABASE_ERROR"
                c["refunds_created"] += status == "REFUND_CREATED"
                c["refund_replays"] += status == "IDEMPOTENT_REPLAY"
                c["refund_duplicates"] += status == "ALREADY_REFUNDED"
        if prediction is not None:
            c["classifications"] += 1
            c["classifier_fallbacks"] += prediction

    async def snapshot(self, user=Depends(get_current_user)):
        values = sorted(self.latency)
        c = self.counts
        return {
            "counts": dict(c),
            "http_error_rate": c["http_errors"] / max(c["requests"], 1),
            "classifier_fallback_rate": c["classifier_fallbacks"]
            / max(c["classifications"], 1),
            "latency_ms": {
                f"p{p}": values[math.ceil(p * len(values) / 100) - 1]
                for p in (50, 95, 99)
                if values
            },
        }
