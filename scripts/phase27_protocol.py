"""Materialize a fixed Phase 27 schedule. No credentials, inference or network paths."""

from hashlib import sha256
import argparse
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory

from reliable_ai.evaluation.groq_free import (
    ENDPOINT,
    MAX_INPUT,
    MAX_OUTPUT,
    MODELS,
    Limits,
)
from reliable_ai.evaluation.groq_quota import Quota, QuotaStop
from reliable_ai.evaluation.scenarios import corpus
from evaluate_phase27 import FIXTURES

ARMS = ("provider", "constrained")
MODELS_OSS = ("openai/gpt-oss-120b", "openai/gpt-oss-20b")
CAP = 714
LIMITS = Limits(rpm=10, rpd=100, tpm=8000, tpd=200000)


def schedule():
    suite = json.loads(FIXTURES.read_text(encoding="utf-8-sig"))
    panel = [c.name for c in corpus() if not c.actions]
    assert len(panel) == 41 and len(suite["holdout"]) == 30 and MODELS[:2] == MODELS_OSS
    for model in MODELS_OSS:
        yield ("smoke", model, panel[0], 2)
    for index, name in enumerate(panel + [f"fresh-{i:02d}" for i in range(1, 31)]):
        # Counterbalance model and mode order without adapting to earlier outcomes.
        for mode in ARMS[:: 1 if index % 2 == 0 else -1]:
            for model in MODELS_OSS[:: 1 if index % 4 < 2 else -1]:
                yield (mode, model, name, 4 if mode == "provider" else 1)


def protocol():
    slots = list(schedule())
    assert len(slots) == len(set(s[:3] for s in slots)) == 286
    assert sum(s[-1] for s in slots) == CAP
    return {
        "version": "phase27-oss-v1",
        "state": "awaiting new Free verification and authorization",
        "endpoint": ENDPOINT,
        "models": MODELS_OSS,
        "temperature": 0,
        "reasoning_effort": "low",
        "include_reasoning": False,
        "parallel_tool_calls": False,
        "max_retries": 0,
        "max_usd": 0,
        "input_reservation": MAX_INPUT,
        "completion_cap": MAX_OUTPUT,
        "request_cap": CAP,
        "reserved_tokens": CAP * (MAX_INPUT + MAX_OUTPUT),
        "limits_upper_bounds": LIMITS.model_dump(),
        "fixture_sha256": sha256(
            FIXTURES.read_bytes().replace(b"\r\n", b"\n")
        ).hexdigest(),
        "columns": ["stage", "model", "case", "attempt_cap"],
        "slots": slots,
    }


class PanelQuota(Quota):
    """Attempt accounting survives restart even for a partially executed case."""

    specification = staticmethod(protocol)

    def __init__(self, conn, revision, limits):
        spec = self.specification()
        signature = sha256(json.dumps(spec, sort_keys=True).encode()).hexdigest()
        super().__init__(conn, revision + "/" + signature, limits, spec["request_cap"])
        self.caps = {tuple(slot[:3]): slot[3] for slot in spec["slots"]}

    async def reserve(self, in_tokens, out_tokens):
        cap = self.caps.get(self.identity, 0)
        if (
            not cap
            or not 0 < in_tokens <= MAX_INPUT
            or not 0 < out_tokens <= MAX_OUTPUT
        ):
            raise QuotaStop("outside_protocol")
        if self.result(self.identity) is not None:
            raise QuotaStop("already_scored")
        count = self.conn.execute(
            "SELECT COUNT(*) FROM attempts WHERE stage=? AND model=? AND case_id=?",
            self.identity,
        ).fetchone()[0]
        if count >= cap:
            raise QuotaStop("case_attempt_limit")
        # Reserve full input allowance, even if the JSON body is short.
        return await super().reserve(MAX_INPUT, out_tokens)


async def verify():
    with TemporaryDirectory() as directory:
        path = Path(directory) / "synthetic.sqlite3"
        slots = list(schedule())
        first = slots[0][:3]
        for restart in (False, True):
            db = sqlite3.connect(path)
            try:
                q = PanelQuota(db, "synthetic", LIMITS)
                q.identity = first
                if not restart:
                    index = await q.reserve(1120, MAX_OUTPUT)
                    q.settle(index, 400, 40)
                    await q.reserve(1150, MAX_OUTPUT)
                    q.save(slots[1][:3], {"synthetic": True}, None)
                else:
                    assert q._totals(0)[:3] == (2, 3472, 808)
                    for identity, expected in (
                        (first, "case_attempt_limit"),
                        (slots[1][:3], "already_scored"),
                        (("other", *first[1:]), "outside_protocol"),
                    ):
                        q.identity = identity
                        try:
                            await q.reserve(100, MAX_OUTPUT)
                        except QuotaStop as stop:
                            assert str(stop) == expected
                        else:
                            raise AssertionError("unbounded reservation")
            finally:
                db.close()


if __name__ == "__main__":
    import asyncio

    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    asyncio.run(verify())
    spec = protocol()
    with args.output.open("x") as stream:
        json.dump(spec, stream, indent=2)
    print(
        "Offline reservation and resume checks passed",
        len(spec["slots"]),
        CAP,
        spec["reserved_tokens"],
    )
