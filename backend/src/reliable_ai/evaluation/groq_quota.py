"""Durable request reservations and rolling quota checks for one sequential run."""

import asyncio
import json
import re
from time import monotonic, time


class QuotaStop(RuntimeError):
    """A local or upstream quota prevents the next request."""


def duration(value):
    """Parse Groq reset intervals such as 2m59.56s."""
    if value is None:
        return None
    if re.fullmatch(r"[0-9]{1,7}(?:\.\d{1,6})?", value):
        return float(value)
    parts = re.findall(r"(\d{1,7}(?:\.\d{1,6})?)(ms|d|h|m|s)", value)
    if parts and "".join(n + u for n, u in parts) == value:
        units = {"d": 86400, "h": 3600, "m": 60, "s": 1, "ms": 0.001}
        return sum(float(n) * units[u] for n, u in parts)
    return None


class Quota:
    monotonic = staticmethod(monotonic)

    def __init__(self, conn, revision, limits, max_attempts, *, reviewed_from=None):
        self.conn = conn
        self.limits = limits
        self.max_attempts = max_attempts
        self.identity = None
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS protocol (
                id INTEGER PRIMARY KEY CHECK(id = 1), revision TEXT
            );
            CREATE TABLE IF NOT EXISTS attempts (
                id INTEGER PRIMARY KEY, stage TEXT, model TEXT, case_id TEXT,
                started REAL, reserved_input INTEGER, reserved_output INTEGER,
                used_input INTEGER, used_output INTEGER
            );
            CREATE TABLE IF NOT EXISTS results (
                stage TEXT, model TEXT, case_id TEXT, result TEXT,
                PRIMARY KEY(stage, model, case_id)
            );
            CREATE TABLE IF NOT EXISTS interruptions (
                stage TEXT, model TEXT, case_id TEXT, reason TEXT, result TEXT
            );
            CREATE TABLE IF NOT EXISTS signals (
                scope TEXT PRIMARY KEY, remaining INTEGER, until REAL
            );
            CREATE TABLE IF NOT EXISTS revision_history (
                previous_revision TEXT, next_revision TEXT, changed_at REAL
            );
        """)
        with conn:
            conn.execute("INSERT OR IGNORE INTO protocol VALUES(1,?)", (revision,))
            current = conn.execute("SELECT revision FROM protocol").fetchone()[0]
            if current != revision:
                if current != reviewed_from:
                    raise ValueError("Checkpoint revision changed")
                conn.execute(
                    "INSERT INTO revision_history VALUES(?,?,?)",
                    (current, revision, time()),
                )
                conn.execute("UPDATE protocol SET revision=? WHERE id=1", (revision,))

    def _wait(self, model, in_tokens, out_tokens, slots=1):
        now = time()
        if (
            self.conn.execute("SELECT count(*) FROM attempts").fetchone()[0]
            >= self.max_attempts
        ):
            raise QuotaStop("run_attempt_limit")
        signals = dict(
            (k, (n, until))
            for k, n, until in self.conn.execute(
                "SELECT scope, remaining, until FROM signals WHERE until>?", (now,)
            )
        )
        if "retry_after" in signals or signals.get(model + "/day", (1, 0))[0] < 1:
            raise QuotaStop("upstream_quota_wait_for_reset")
        upstream = signals.get(model + "/minute")
        delay = (
            upstream[1] - now
            if upstream and upstream[0] < in_tokens + out_tokens
            else 0
        )
        day = self._totals(now - 86400)
        if (
            day[0] + 1 > self.limits.rpd
            or sum(day[1:3]) + in_tokens + out_tokens > self.limits.tpd
        ):
            raise QuotaStop("local_daily_limit")
        minute = self._totals(now - 60)
        recent_req, recent_in, recent_out, oldest = minute
        if (
            recent_req + slots > self.limits.rpm
            or recent_in + recent_out + in_tokens + out_tokens > self.limits.tpm
            or self.limits.input_tpm is not None
            and recent_in + in_tokens > self.limits.input_tpm
            or self.limits.output_tpm is not None
            and recent_out + out_tokens > self.limits.output_tpm
        ):
            if oldest is None:
                raise QuotaStop("single_reservation_exceeds_minute_limit")
            delay = max(delay, oldest + 60 - now)
        return delay

    def _totals(self, cutoff):
        return self.conn.execute(
            """
            SELECT count(*), coalesce(sum(coalesce(used_input,reserved_input)),0),
              coalesce(sum(coalesce(used_output,reserved_output)),0), min(started)
            FROM attempts WHERE started>?
        """,
            (cutoff,),
        ).fetchone()

    async def before_case(self, model, in_tokens, out_tokens):
        # Wait outside the agent deadline. Leave capacity for a typical two-call case.
        request_slots = min(self.limits.rpm, 4)
        estimate_in = min(
            2 * in_tokens,
            self.limits.input_tpm or self.limits.tpm,
            max(1, self.limits.tpm - out_tokens),
        )
        estimate_out = min(
            2 * out_tokens,
            self.limits.output_tpm or self.limits.tpm,
            max(1, self.limits.tpm - estimate_in),
        )
        while True:
            delay = self._wait(model, estimate_in, estimate_out, request_slots)
            if not delay:
                return
            if delay > 61:
                raise QuotaStop("upstream_minute_wait_for_reset")
            await asyncio.sleep(delay + 0.1)

    async def reserve(self, in_tokens, out_tokens):
        if (
            self.identity[0] == "qwen_recheck"
            and self.conn.execute(
                "SELECT count(*) FROM attempts WHERE stage='qwen_recheck'"
            ).fetchone()[0]
            >= 2
        ):
            raise QuotaStop("qwen_diagnostic_attempt_limit")
        model = self.identity[1]
        if self._wait(model, in_tokens, out_tokens):
            raise QuotaStop("quota_during_case")
        # Commit before sending. A crashed in-flight request stays reserved.
        with self.conn:
            return self.conn.execute(
                """
                INSERT INTO attempts(stage,model,case_id,started,reserved_input,reserved_output)
                VALUES(?,?,?,?,?,?)
            """,
                (*self.identity, time(), in_tokens, out_tokens),
            ).lastrowid

    def settle(self, attempt, used_input, used_output):
        if used_input is None or used_output is None:
            return
        with self.conn:
            self.conn.execute(
                "UPDATE attempts SET used_input=?, used_output=? WHERE id=?",
                (used_input, used_output, attempt),
            )

    def observe(self, response, model):
        now = time()
        headers = response.headers
        entries = []
        for kind, suffix, fallback in (
            ("requests", "day", 86400),
            ("tokens", "minute", 60),
        ):
            remaining = headers.get("x-ratelimit-remaining-" + kind, "")
            if re.fullmatch(r"\d{1,9}", remaining):
                seconds = duration(headers.get("x-ratelimit-reset-" + kind))
                entries.append(
                    (model + "/" + suffix, int(remaining), now + (seconds or fallback))
                )
        if response.status_code == 429:
            retry = duration(headers.get("retry-after"))
            entries.append(("retry_after", 0, now + (retry or 60)))
        with self.conn:
            self.conn.executemany(
                "INSERT OR REPLACE INTO signals VALUES(?,?,?)", entries
            )

    def result(self, identity):
        item = self.conn.execute(
            "SELECT result FROM results WHERE stage=? AND model=? AND case_id=?",
            identity,
        ).fetchone()
        return json.loads(item[0]) if item else None

    def save(self, identity, row, reason):
        with self.conn:
            if reason:
                self.conn.execute(
                    "INSERT INTO interruptions VALUES(?,?,?,?,?)",
                    (*identity, reason, json.dumps(row, allow_nan=False)),
                )
            else:
                self.conn.execute(
                    "INSERT INTO results VALUES(?,?,?,?)",
                    (*identity, json.dumps(row, allow_nan=False)),
                )

    def rows(self):
        rows = {"smoke": {}, "panel": {}, "qwen_recheck": {}, "oss_panel": {}}
        for stage, model, result in self.conn.execute(
            "SELECT stage,model,result FROM results ORDER BY rowid"
        ):
            rows[stage].setdefault(model, []).append(json.loads(result))
        return rows

    def interruptions(self):
        return [
            {
                "stage": stage,
                "model": model,
                "id": case,
                "reason": reason,
                "row": json.loads(row),
            }
            for stage, model, case, reason, row in self.conn.execute(
                "SELECT * FROM interruptions"
            )
        ]

    def attempts(self):
        cursor = self.conn.execute("SELECT * FROM attempts ORDER BY id")
        fields = [item[0] for item in cursor.description]
        return [dict(zip(fields, row)) for row in cursor]

    def revisions(self):
        return [
            {"from": old, "to": new, "unix_seconds": changed_at}
            for old, new, changed_at in self.conn.execute(
                "SELECT * FROM revision_history ORDER BY rowid"
            )
        ]
