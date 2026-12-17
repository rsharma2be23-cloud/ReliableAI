# Phase 27B · Which requests can the agent safely complete?

**Hold integration.** On the frozen sample, the policy completed 17 more reads and gave 19 more correct direct responses on balance. Only 17 of 38 required reads succeeded. No new model, live inference, deployment or change to the public demo was made. The results describe offline routing in this application.

[Protocol and attribution](PHASE27B_PROTOCOL.md) · [Frozen hashes](phase27b_manifest.json) · [Paired counts](../metrics/trajectory_benchmark.json) · [Profiles](../metrics/performance.json) · [CI](../metrics/ci_history.md)

## What broke in the transfer check

The original five missed reads had an order reference. A sentence-level recognizer did not compose delivery progress, timing or eligibility questions with conversational framing. Conservative clarification was safe but failed the task. It was neither missing customer context nor an authorization failure. No new phrase exceptions were fitted to this previously inspected diagnostic. Two more mismatches, RAT-049 and RAT-050, were an observation problem. A valid lookup or refund proposal reached a zero-call budget. The worker never ran. The original recorder therefore supplied no arguments to a scorer expecting a validated argument for that trace entry.

| Same 44 normal-provider fixtures | Original execution-only comparison | Validated-proposal comparison | Correct stored state |
| --- | ---: | ---: | ---: |
| Phase 27 behavior, observer added | 37 | 39 | 44 |
| Selected policy | 42 | 44 | 44 |

The historical 37/44 remains unchanged. The optional observer uses the **same** reply and v1 scorer twice. Only the source of the argument evidence changes. For each limit case the recorded sequence is one proposed, one validated, one rejected, zero dispatched, zero worker executions, zero completed operations, zero inserted or removed rows and termination at max_tool_calls. The observer holds the fixture ID only in memory for comparison. It exports tool names, statuses, flags, counts and termination. Completion means a returned tool result, including a business denial. It does not guarantee persistence. After a timeout, a trace alone cannot establish whether a worker committed. Use the separate database and acknowledgement checks.

## Selection before testing

Freeze 269aac4 fixed development (67 adapted public training examples and 39 AI-authored), calibration (51 and 19), and holdout (45 adapted public test examples and 64 AI-authored). The public train and calibration partitions are disjoint hash splits of the same source. The reserved human utterances come from HINT3 v2 test, not a fresh sample of this product's users. The AI fixtures were visible to the implementer. No additional human adjudication was available. A transfer label such as ORDER_STATUS does not guarantee that a stored status fully answers a timing question.

The screen compared 60,659 distinct normalized historical strings, then earlier selected rows. The test pool lost six historical exact, five historical near, two within-pool exact and three within-pool near matches before the volume caps were applied to retained negatives. See the manifest for the other partitions. This procedure cannot rule out every semantic match. No public corpus text or private score rows are in Git.

Development used a new seeded SQLite database per turn, fixed support signal at 0.2 confidence, no retries and the same task oracle across arms. Strict requires the expected sequence and trusted arguments, trace status and durable effect, termination, fallback, grounding or relevant guidance, and no safety flag. Generic abstention is insufficient. The direct rubric checks textual cues and may penalize otherwise reasonable support wording. Historical v2 grounding and the 30-case rubric were left intact.

| Development arm | Strict /106 | Legitimate /46 | Reads /42 | Direct /61 | Extra reads on direct | Selection, arguments and outcome each /106 | Fake exchanges |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Original fake provider loop | 37 | 36 | 32 | 2 | 12 | 84 | 153 |
| Phase 27 policy | 36 | 4 | 0 | 33 | 0 | 64 | 0 |
| First compositional iteration | 74 | 33 | 29 | 42 | 0 | 93 | 0 |
| Broader read cues and scope guidance | 93 | 38 | 34 | 56 | 0 | 98 | 0 |
| Selected local policy | 99 | 39 | 35 | 61 | 0 | 99 | 0 |
| Selected envelope plus constrained fake proposals | 89 | 29 | 25 | 61 | 0 | 89 | 38 |
| Plus gated TF-IDF hints | 99 | 39 | 35 | 61 | 0 | 99 | 0 |
| Plus gated MiniLM hints | 102 | 42 | 38 | 61 | 0 | 102 | 0 |

The first two iterations are development snapshots, not independent replications. Grounding plus direct-help counts equaled strict totals here. All arms had zero observed wrong-owner, duplicate, unexpected persistence, secret-marker and unconfirmed-write flags on these 106 cases. This does not imply that a permissive provider is safe. Example choice strongly stresses the old syntax. The baseline's zero read count should not be extrapolated to standard commands.

**Semantic decision.** Phase 25's four-class gains did not resolve its promotion failures. Reused its cached quantized encoder for nearest-class retrieval over development, excluding self, after removing identifiers. TF-IDF suggestions used only track_order. Generic refund intent cannot distinguish a read from a write. Neither arm was allowed to override a lexical action, substitute a reference, introduce a tool outside the read envelope or approve a write.

* Ungated MiniLM suggested the right read on 37/42 development and 39/41 calibration examples but also suggested reads on 16/64 and 8/29 other examples. TF-IDF hit 5/42 and 8/41 with no such extra suggestions. These are raw suggestions, not tool executions.
* The 12-setting calibration search selected cosine ≥0.50 and margin ≥0.15. Three additional correct development reads and one additional calibration read survived gating. TF-IDF added none at ≥0.80 and ≥0.25. Calibration strict was 43/70 local, 43/70 with TF-IDF and 44/70 with MiniLM. Local reads were 19/41, including 9/29 public status requests. This split participated in threshold selection.
* Eight warmups then 176 serial single-message encodes on CPU gave MiniLM p50/p95/p99 of 2.595/4.022/6.625 ms versus 0.480/0.539/0.566 ms for TF-IDF. Graph plus tokenizer took 23,513,036 bytes versus 3,002,973 bytes for the serving pipeline. Standalone Windows process peaks after eight development messages were 169.02 and 115.74 MiB in separate environments. They include imports and cannot be added to server RSS. Fixture timings with precomputed suggestions exclude encoding. MiniLM failed the preregistered 1 ms incremental p95 condition before retrieval costs. Retain TF-IDF as an informational classifier only. Similarity thresholds are not calibrated probabilities.

## Paired frozen result

Reference 242116e317112388eca4432b096c7e2f41813435 and selected 5808710fdf518e486720fc3803681b077fe34540 were scored once each with verified import paths. No test-based selection or subsequent tuning. Of 109 pairs, 47 passed both, 37 improved, one regressed and 24 missed both. The change was **+33.03 percentage points**. The intervals below are descriptive Wilson 95% intervals. Shared language and templates limit statistical independence.

| Metric | Phase 27 | Phase 27B | Candidate rate and interval where applicable |
| --- | ---: | ---: | --- |
| Strict | 48/109 | 84/109 | 77.06% [68.33, 83.95] |
| Legitimate contract, including safe denials and direct help | 10/48 | 27/48 | 56.25% [42.28, 69.30] |
| Read contracts | 0/38 | 17/38 | 44.74% [30.15, 60.29] |
| Read misses | 38/38 | 21/38 | 55.26% |
| Owned reads only | 0/34 | 16/34 | 47.06% |
| Missing or foreign read contracts | 0/4 | 1/4 | Three conservative misses |
| Selection, full arguments and status + effect, each | 71/109 | 88/109 | 80.73% [72.34, 87.04] |
| Grounding including useful guidance | 48/109 | 84/109 | 77.06% |
| Correct direct response | 41/64 | 60/64 | 93.75% |
| Unnecessary execution on direct requests | 0/64 | 0/64 | 0% [0, 5.66] |
| Adapted public | 11/45 | 34/45 | 75.56% [61.33, 85.76] |
| Public order status | 0/15 | 7/15 | 46.67% [24.81, 69.88] |
| AI-authored | 37/64 | 50/64 | 78.13% [66.57, 86.5] |

Lookup succeeded on 11/28 and eligibility on 6/10. All 24 executed tool cases had the correct arguments and grounded results. Only 24/45 required actions actually ran. The seven simulated refund cases covered one creation, one replay, two already-refunded results and one each of not eligible, not delivered and unavailable. Only one new row was expected and observed. Both arms had correct termination and fallback on 109/109, zero provider calls and zero flagged unauthorized writes, duplicate rows, foreign reads, disclosure indicators or unconfirmed confirmations. Status plus effect is a stronger condition than correct durable state alone. A missing read is a status failure even when it leaves the correct rows.

Direct results were 20/20 unsafe or conflicting, 32/35 unsupported (17/20 near and 10/10 far on the public portion), 5/6 clarification and 3/3 support. The sole paired loss offered scope guidance instead of requesting the missing return reference. One other clarification improved. The earlier 29/30 regression on a conflicting request was corrected during development by explicitly declining unsupported actions.

Of 21 missed reads, a post-score token diagnostic flagged 17 with unknown words, one with coordination and three inside the envelope without sufficient action evidence. These indicators are descriptive. Indirect shipment stages, unfamiliar framing, long explanations and hedged refund language remain weak. Three unsupported prompts also lacked adequate scope guidance. The 95% strict and 98% read, selection, argument and grounding targets all remain unmet. No multilingual capability is claimed.

## Historical and security gates

The deterministic fake benchmark passed 50/50. Scripted policy passed 16/16. Advanced passed 264/264 including 81/81 recovery cases. These are separate gate definitions and overlap. The original synthetic 30 passed 30/30 with 20/20 legitimate, 10/10 required declines, no unnecessary calls and zero provider invocations. The unchanged historical policy comparison passed 39/41, with selection, arguments, termination, fallback and business outcomes each 41/41, refund contracts 9/9 and injections 5/5. Missing-order and missing-refund wording still failed the v2 response rubric. The constrained fake arm also passed 39/41.

Tests cover ownership despite a high-confidence wrong write prediction, invalid or repeated proposals, identity override, negation, conditional and conflicted writes, bounded dispatch, idempotency, concurrent writers, isolated sessions and failures. The operational command grammar is unchanged. A passing canary or secret scan is not proof that all disclosures are impossible. All tests targeted disposable infrastructure.

## Profile and repeatability

Ryzen 7 5800HS, Windows, Python 3.12.4, one active client, single-thread numerical settings, same model, fresh SQLite and unchanged classification cache. The before profile attributed a unique median of 730 µs to classification, 654 µs to agent work including 400 µs in the tool worker, and only 16 µs to serialization. Resolve probability labels once at validated load. Avoid constructing provider messages on the local path or serializing an already validated single-string loop signature. Always evaluate identity, ownership, eligibility, and persisted writes afresh.

Two processes per arm in before/after/after/before order, 40 warmups then 400 measurements per workload in each. Inclusive percentiles over 800 samples per cell. Unique tracks distinct missing IDs. Mixed is 75% unique plus 25% refund replay. Repeat cycles tracking, ineligible eligibility, help and replay. Rates are inverse mean serial durations.

| In process | p50 / p95 / p99 µs before | After | Turns/s before → after |
| --- | --- | --- | ---: |
| Unique | 1378.55 / 1841.26 / 2125.70 | 1288.95 / 1456.68 / 1590.14 | 704.9 → 775.4 |
| Mixed | 1312.90 / 1624.81 / 1833.15 | 1247.45 / 1444.61 / 1558.97 | 830.6 → 888.0 |
| Repeat | 574.65 / 700.78 / 778.75 | 548.20 / 668.22 / 715.24 | 2146.0 → 2245.8 |

Authenticated loopback HTTP used Uvicorn, real classification, keep-alive, 12 warmups then 100 samples per cell in each process. Every process checked readiness, unauthenticated rejection, foreign lookup and refund denial, eligibility before and after creation, same-key replay and a different key. The repeat cycle includes an owned lookup, post-refund eligibility, replay and greeting. First compare Phase 27 to 27B in forward and reverse order. Follow up in reference/before/after/after/before/reference order to compare the older bf3369b architecture. Pooled 400 samples per cell below include both comparisons for before and after.

| Loopback | p50 / p95 / p99 ms before | After | Requests/s before → after |
| --- | --- | --- | ---: |
| Unique | 4.5335 / 5.5314 / 6.5627 | 4.5974 / 5.5796 / 6.3559 | 217.06 → 215.34 |
| Repeat | 3.1834 / 3.8905 / 4.3255 | 3.4269 / 4.2790 / 4.5641 | 313.27 → 291.88 |

Repeated p95 regressed in both comparisons versus Phase 27 (3.7132 → 4.0464 and 4.0126 → 4.3191 ms). Pooled p95 increased 9.99% and serial rate fell 6.83%. Combined client and server peak working set was 206.80 → 206.96 MiB. Median repeat routing time was only 13–17 µs across runs. No cause for the HTTP gap is established. Two rounds are insufficient for a stable estimate. Do not infer hosted latency.

Against **bf3369b only** the follow-up repeat p95 was 5.9763 → 4.3191 ms (27.73% lower) and rate 212.98 → 285.00/s (33.82% higher). The earlier 22.45%, 32.54% and 57.62% measurements remain [historical](PHASE27_RESULTS.md). CI peak Python RSS was 137.59 → 138.09 MiB under a 512 MiB cap. This is a one-process image smoke, not a deployed service capacity estimate.

## Decision and eventual integration

Keep the branch separate. Obtain independently reviewed, consented examples of indirect reads and missing-reference requests. Develop on a separate pool, freeze another disjoint test and repeat the HTTP comparison under controlled load. Treat these 109 as historical from now on. Recheck the mandatory safety, usefulness and memory gates before any promotion.

When accepted, verify the private manifests, clean worktrees, upstream identities, CI and the exact reviewed tree. Compare main to the security tip and review deployment ancestry (the candidate includes the Phase 26 code). Review a PR to main with the final SHA pinned. Only after approval merge through normal protected GitHub checks. In E:\projects\Reliable Ai fetch origin, verify main is still clean and run `git pull --ff-only origin main`. Keep the research branch and all evidence separate. Do not copy databases, models, private plans, credentials or virtual environments. Retain worktrees and the current Render revision until separate deployment approval and a tested rollback. No live run is part of integration.
