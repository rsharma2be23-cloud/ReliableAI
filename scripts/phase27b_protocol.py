"""Stage estimates and a synthetic replay test only. No live client or key access."""

import argparse
import asyncio
from contextlib import closing
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory

from phase27_protocol import (
    LIMITS,
    MAX_INPUT,
    MAX_OUTPUT,
    MODELS_OSS,
    PanelQuota,
    QuotaStop,
    protocol as previous,
)
from reliable_ai.evaluation.scenarios import corpus

# Zero-based IDs in the frozen development partition. Only fictional authored rows.
SMOKE = (93,)
PILOT = (4, 37, 63, 57, 77, 100)
STAGES = ("A-smoke", "B-pilot", "C-provider")


def protocol():
    manifest = json.loads(
        (Path(__file__).parents[1] / "docs/phase27b_manifest.json").read_bytes()
    )
    panel = [case.name for case in corpus() if not case.actions]
    assert len(panel) == 41
    spec = previous()
    spec.pop("fixture_sha256")
    slots = []
    estimates = {}
    for stage, ids, cap in zip(STAGES, (SMOKE, PILOT, panel), (2, 2, 4), strict=True):
        for index, case in enumerate(ids):
            for model in MODELS_OSS[:: 1 if index % 2 == 0 else -1]:
                slots.append(
                    (
                        stage,
                        model,
                        case if isinstance(case, str) else f"dev-{case}",
                        cap,
                    )
                )
        n = len(ids) * len(MODELS_OSS)
        estimates[stage] = dict(
            cases=n, requests=n * cap, tokens=n * cap * (MAX_INPUT + MAX_OUTPUT)
        )
    assert len(slots) == len({s[:3] for s in slots}) == 96
    total = sum(s[-1] for s in slots)
    assert total == 356
    holdout = manifest["splits"]["holdout"]
    estimates["D-local"] = dict(cases=holdout["n"], requests=0, tokens=0)
    return dict(
        spec,
        version="phase27b-staged-v1",
        slots=slots,
        request_cap=total,
        reserved_tokens=total * (MAX_INPUT + MAX_OUTPUT),
        estimates=estimates,
        splits=manifest["splits"],
        route="provider A-C, local policy D",
        scoring="A-B compatibility only, C unchanged v2, D reuse frozen paired evidence",
    )


class StagedQuota(PanelQuota):
    """One sequential ledger. A stage cannot implicitly unlock the next."""

    specification = staticmethod(protocol)
    released = None

    async def reserve(self, in_tokens, out_tokens):
        if self.identity not in self.caps:
            raise QuotaStop("outside_protocol")
        stage = self.identity[0]
        if self.released != stage:
            raise QuotaStop("stage_not_released")
        prior = STAGES[: STAGES.index(stage)]
        if any(self.result(key) is None for key in self.caps if key[0] in prior):
            raise QuotaStop("prior_stage_incomplete")
        return await super().reserve(in_tokens, out_tokens)


async def verify(spec):
    first, second, pilot = [slot[:3] for slot in spec["slots"][:3]]

    async def blocked(q, identity, error):
        q.identity = identity
        try:
            await q.reserve(100, MAX_OUTPUT)
        except QuotaStop as stop:
            assert str(stop) == error
        else:
            raise AssertionError("unbounded synthetic request")

    with TemporaryDirectory() as temp:
        file = Path(temp) / "synthetic.db"
        with closing(sqlite3.connect(file)) as conn:
            q = StagedQuota(conn, "synthetic", LIMITS)
            await blocked(q, first, "stage_not_released")
            q.released = pilot[0]
            await blocked(q, pilot, "prior_stage_incomplete")
            q.released = first[0]
            q.identity = first
            for _ in range(2):
                await q.reserve(100, MAX_OUTPUT)
        with closing(sqlite3.connect(file)) as conn:
            q = StagedQuota(conn, "synthetic", LIMITS)
            q.released = first[0]
            await blocked(q, first, "case_attempt_limit")
            for slot in (first, second):
                q.save(slot, {"synthetic": True}, None)
            await blocked(q, second, "already_scored")
            await blocked(q, ("D-local", *first[1:]), "outside_protocol")
            q.released = pilot[0]
            # Unsettled smoke reservations are still charged against the pilot.
            await blocked(q, pilot, "quota_during_case")
            assert sum(q._totals(0)[1:3]) == 2 * (MAX_INPUT + MAX_OUTPUT)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    spec = protocol()
    asyncio.run(verify(spec))
    with args.output.open("x") as stream:
        json.dump(spec, stream, indent=2)
    print("Offline staged checks passed", spec["estimates"])
