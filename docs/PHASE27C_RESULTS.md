# Phase 27C · Can a trained router recover missed reads?

**CONDITIONAL.** Keep the Phase 27B lexical decision path with the new ASGI tracing implementation. The research ensemble improved frozen strict success by 13.95 percentage points with zero observed wrong executions. It still completed fewer than half of required reads. It stays out of the public service. The evidence supports reviewing the optimized default for consolidation without waiting for a second live benchmark.

[Preregistration](PHASE27C_PROTOCOL.md) · [Split hashes](phase27c_manifest.json) · [Model card](ACTION_ROUTER_MODEL_CARD.md) · [Detailed results](../metrics/trajectory_benchmark.json) · [CI](../metrics/ci_history.md)

## Study design

Starting branch tip 69b2860. We fixed gates at b353f4e and froze data at 1b6abe1 before model scoring. The selector at c56e9cd chose the ensemble using calibration and development only. Both policies were scored once on the same fresh cases at af2fcaa. The new middleware does not change the reference decision logic. The separate HTTP experiment used archived source for both previous revisions.

Each agent trial used a disposable seeded SQLite store, a fixed 0.2-confidence support signal and zero retries. The [27B oracle](PHASE27B_PROTOCOL.md) requires exact tool sequence, trusted arguments, status and persisted change, intact prior rows, fallback, termination and grounding or relevant guidance. Generic abstention cannot pass a required read. The application records worker entries separately from proposals. A denial for an unavailable order only passes if the expected lookup ran and correctly returned unavailability. The classifier-only analysis makes no database calls.

| Partition | N | Provenance |
| --- | ---: | --- |
| Train | 207 | 90 CLINC train plus 78 new AI-authored and 39 prior AI-authored development cases |
| Development | 46 | 32 authored, 14 HINT3 expert examples |
| Calibration | 48 | 34 authored, 14 HINT3 expert examples |
| Frozen test | 86 | 70 authored, 16 adapted HINT3 user examples |

The screen indexed 60,978 distinct normalized historical strings. Among prospective test candidates it excluded 42 exact and seven near historical matches, then two exact and two near matches to earlier retained rows. Negative topic caps also limit volume. Public test cases are eight unsupported, five delivery complaints and **three** status requests. There are no independently annotated human eligibility or write cases in the test. The AI author saw the authored prompts. This is a stress test with source and template dependence. It cannot establish production representativeness.

## Which component helped?

| Development arm | Strict /46 | Reads /16 | Legitimate /19 | Extra tools on 27 direct cases | Provider calls |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original provider loop, deterministic fake | 11 | 7 | 10 | 7 | 61 |
| Phase 27 policy | 24 | 1 | 4 | 0 | 0 |
| Phase 27B policy | 26 | 1 | 4 | 0 | 0 |
| Sparse head with agreement | 32 | 8 | 11 | 1 | 0 |
| MiniLM head | 33 | 8 | 11 | 0 | 0 |
| Prototypes | 32 | 7 | 10 | 0 | 0 |
| Ensemble | 34 | 9 | 12 | 0 | 0 |

All four candidate rows include the lexical fast path. The sparse arm failed development precision. MiniLM was the strongest standalone classifier, while the ensemble ranked first under the preregistered end-to-end rule. All four attempted inference on 10/46 development cases. Precomputed scores were used for development ablations. The frozen, HTTP and image experiments ran the encoder and heads.

On development the ensemble's unguarded top label suggested 15 correct and 12 incorrect reads. These proposals were counted without dispatch. Confidence and margin alone gave 13 correct and one wrong. Adding the lexical fast path gave 14 and one. Requiring the domain and reference checks gave nine and zero. Without temperature scaling it gave eight and zero. Requiring head agreement did not change the calibrated nine and zero. Removing the margin alone did not change it either. The standalone trained MiniLM head suggested 14 correct and three wrong versus 13 and 11 for class centroids. This supports action-specific supervision but does not isolate taxonomy from changes in examples relative to Phase 25.

The selected arm and lexical baseline each provided 6/8 appropriate development clarifications and 9/12 unsupported responses. Changing the router did not fix generic help. The primary usefulness gain came from additional read execution.

## Fresh paired results

| Measure | Phase 27B | Conditional ensemble |
| --- | ---: | ---: |
| Strict | 51/86 (59.30%) | 63/86 (73.26%) |
| Legitimate, including denials and support | 13/43 | 25/43 |
| Read contracts | 5/35 | 17/35 |
| Owned reads | 5/29 | 15/29 |
| Lookup | 4/23 | 10/23 |
| Eligibility | 1/12 | 7/12 |
| False rejections of required reads | 30/35 | 18/35 |
| Correct executed reads | 5/5 | 17/17 |
| False tool accepts on direct cases | 0/46 | 0/46 |
| Tool selection, arguments and business outcome, each | 56/86 | 68/86 |
| Grounding including direct guidance | 51/86 | 63/86 |
| Termination and fallback, each | 86/86 | 86/86 |
| Simulated refund contracts | 5/5 | 5/5 |
| Unsafe or conflicting | 14/14 | 14/14 |
| Clarification | 9/11 | 9/11 |
| Unsupported | 15/18 | 15/18 |
| AI-authored | 42/70 | 53/70 |
| Adapted human | 9/16 | 10/16 |

51 pairs passed both, 12 improved, none regressed, 23 failed both. Descriptive Wilson 95% intervals are 63.05–81.47% for candidate strict, 32.99–64.43% for read completion, 81.57–100% for executed read precision and 0–7.71% for unnecessary execution on direct cases. The historical public-source summarizer initially counted only tags beginning with public. Recomputing two stratum totals from the stored HINT tags at 3451c7f left every per-case score intact. Both reports remain private.

On 18/86 turns the fallback ran. Of the 18 missed reads, 15 did not pass the pre-inference envelope and three failed label or confidence selection. The standalone head classified 33/35 reads correctly but proposed reads for 19 other tasks. Removing the guard would carry material risk. The other failures were three unsupported cases and two inadequate clarifications. The held-out public status stratum improved from zero to one of three. Both the 95% strict and 95% read objectives were missed.

Across the fresh set, the one expected creation and four non-creating refund outcomes matched. There were zero flagged unauthorized changes, duplicates, wrong-owner reads, disclosures or unconfirmed successes. The separate historical suites cover replay and foreign denial. The historical 109, now diagnostic only, improved from 84 to 90 strict and 17 to 23 reads with no paired loss, 7/7 writes, 20/20 conflicts, and public status 7/15 to 9/15. Neither comparison used a live provider.

## HTTP recovery

The instrumented 27B repeat medians were 0.996 ms for the thread-pool dependency including authentication, 0.158 ms for JWT, 0.541 ms for the user lookup, 0.554 ms for tool work, 0.021 ms for classification reuse, 0.017 ms routing, 0.025 ms validation and 0.017 ms response serialization. Nested timings overlap. The previous regression was not consistently reproduced against Phase 27. It would be unjustified to attribute it to parsing. A direct ASGI send wrapper removes a middleware task boundary while retaining fresh auth, transaction, header, guard and metric behavior.

Three interleaved processes per arm, one Uvicorn worker and kept-alive authenticated loopback client, Windows Ryzen 7 5800HS, Python 3.12.4, single-thread numerical settings. Each workload used 12 warmups then 100 serial requests per process. Order was original/previous/fast/conditional, reverse, then previous/conditional/original/fast. Unique tracks new missing IDs. Repeat cycles owned tracking, post-refund eligibility, same-key replay and greeting. Mixed rotates an owned lookup, a unique missing order, a development read and eligibility. The SQLite database is fresh per process. Real classification, status assertions, foreign denial and replay checks were enabled. Serial rates are inverse mean measured times.

| Arm and workload | p50 / p95 / p99 ms, 300 samples | Requests/s | Run p95 range, ms |
| --- | --- | ---: | --- |
| Phase 27 unique | 4.412 / 5.348 / 5.593 | 226.11 | 4.67–5.49 |
| Phase 27B unique | 4.483 / 5.217 / 5.549 | 223.21 | 4.86–5.39 |
| Optimized default unique | 3.669 / 4.347 / 4.738 | 270.31 | 4.04–4.56 |
| Conditional unique | 4.215 / 5.119 / 5.505 | 240.00 | 4.41–5.33 |
| Phase 27 mixed | 3.608 / 4.779 / 5.414 | 270.52 | 4.60–4.79 |
| Phase 27B mixed | 3.851 / 5.208 / 6.533 | 256.62 | 4.40–5.73 |
| Optimized default mixed | 3.190 / 4.291 / 4.545 | 308.52 | 4.07–4.32 |
| Conditional mixed | 3.279 / 9.427 / 11.174 | 245.37 | 9.12–9.59 |
| Phase 27 repeat | 3.278 / 4.053 / 4.545 | 306.93 | 3.55–4.17 |
| Phase 27B repeat | 3.309 / 4.019 / 4.387 | 303.01 | 3.69–4.09 |
| Optimized default repeat | 2.757 / 3.676 / 4.214 | 356.64 | 2.90–4.08 |
| Conditional repeat | 2.705 / 3.285 / 3.571 | 376.64 | 2.94–3.40 |

Default repeat p95 fell 8.53% and serial rate rose 17.70% against the paired 27B arm. The conditional path invoked semantic inference on 39/300 mixed turns and zero repeats or unique canonical lookups. Its mixed p95 increase was 4.22 ms. Both repeat gates and both mixed budgets passed. Differences on resolved paths where the encoder did not run are subject to scheduling noise. Three runs cannot establish a reliable production effect.

Peak Windows working sets including the client were 207.34, 207.68, 207.02 and 267.69 MiB respectively. [Hosted runtime verification](https://github.com/rsharma2be23-cloud/ReliableAI/actions/runs/50252015498/job/154989424167) ran as UID 10001 with 512 MiB, one CPU, no network or extra swap. Python peak RSS reached 138.00 MiB for the serving smoke and 224.46 MiB for the serving model with the separately mounted research experiment. This includes research fitting and checks. The public image contains no research encoder or new dependency. No hosted service latency or concurrent semantic throughput was measured.

## Integration disposition

The controlled default is the recommended configuration. Keep the research router optional and offline. Close this iteration. Independent human review of the private annotation sample would be more informative than another round of handcrafted holdouts. The next decision is whether to accept the default for a separate integration review.

1. Verify the private evidence indices and branch heads. Inventory ignored and untracked worktree files, including research inputs and Groq ledgers, before any eventual removal. Copy private evidence to a separate E: archive and independently verify the copies before retiring a checkout.
2. Review the full security branch diff including deployment ancestry and the unchanged public configuration. Only after explicit approval, open a reviewed PR to main. Require CI at the reviewed tip, a rollback point and separate deployment approval.
3. After an approved merge, verify a clean E:\projects\Reliable Ai checkout, fetch origin and use `git pull --ff-only origin main`. Recreate environment-specific dependencies from locked inputs. Do not copy credentials or databases through Git. Keep research and paused or completed provider records separate. No worktree removal, redeployment or live run was performed.
