# ReliableAI metrics and verification evidence

## Phase 25B domain rejection

**Retain the TF-IDF serving classifier.** The selected binary gate removed 68 of 96 unsupported accepts from adapted MiniLM at a cost of one correct supported accept. It failed three of 16 predefined criteria against serving. The result justifies further research only.

[Protocol and replication](../docs/TRANSFER_STUDY.md#phase-25b--domain-rejection-protocol-v1) · [Detailed scores](ml_evaluation.json) under `phase25b` · [Regression evidence](test_results.json). Frozen definitions at `9b4c5971e0bf71b6442adfbdd01f8a45d0f5e072`, single evaluation at `33101e727d1b23f81c4f262ae2d07c25a0f1c6a0`. Private results SHA-256 `a707419cbbe69049cd749ecd00563c96ba27b649e9d4b27d0228ca0663640e43`.

### Same 696 new cases across six arms

The test includes 106 supported, 324 near-domain, 237 far-domain and 29 ambiguous cases. Unsupported totals include ambiguous cases. Operating points are fixed from prior work or calibration. Coverage is the fraction of supported queries accepted. Correctness among accepted queries excludes unsupported cases, whose false accepts are reported separately.

| Arm | Cutoff | Supported accepted | Wrong | Rejected supported | Accepted accuracy | Near / far / ambiguous accepted | All unsupported rejected |
|---|---:|---:|---:|---:|---:|---:|---:|
| Serving | .65 | 12 (11.32%) | 1 | 94 | 91.67% | 16 / 10 / 1 | 563/590 (95.42%) |
| Adapted | .68 | 66 (62.26%) | 2 | 40 | 96.97% | 85 / 5 / 6 | 494/590 (83.73%) |
| **Binary** | .13 | 65 (61.32%) | 2 | 41 | 96.92% | 24 / 0 / 4 | 562/590 (95.25%) |
| Hybrid | .32 | 62 (58.49%) | 2 | 44 | 96.77% | 23 / 0 / 4 | 563/590 (95.42%) |
| Prototype | .51 | 48 (45.28%) | 0 | 58 | 100% | 27 / 0 / 3 | 560/590 (94.92%) |
| Margin | .63 | 55 (51.89%) | 2 | 51 | 96.36% | 73 / 5 / 4 | 508/590 (86.10%) |

All gates additionally require .68 intent confidence. The binary classifier won on development constraint excess (.00085 vs .01780 hybrid and prototype, .07005 margin). Its gate cutoff changed from .68 in development to .13 on calibration. The score comes from class-balanced logistic regression and is not a calibrated probability of support. Threshold sensitivity and only 59 supported examples per selection fold limit generalization. The hybrid had fewer calibration errors and the prototype made no supported errors on test. Neither was eligible to replace the locked winner.

### Intent prediction before rejection

| Arm | Correct | Macro / weighted F1 | ECE10 | Top / multiclass Brier | Public | Simulated |
|---|---:|---:|---:|---:|---:|---:|
| Serving | 63/106 (59.43%) | .4222 / .5809 | .2648 | .2758 / .6448 | 40/52 | 23/54 |
| Adapted and every semantic gate | 86/106 (81.13%) | .8055 / .8241 | .1253 | .1193 / .2795 | 42/52 | 44/54 |

The semantic head gained 21.70 percentage points over serving (paired 95% interval +11.32 to +32.08). **21 of the 23 net gains came from simulated prompts.** Public support covers only three intents. The simulated slice has two AI-authored prompts per intent. The binary gate accepted 32/52 public examples with zero wrong and 33/54 simulated with two wrong. It retained 65/66 accepted supported cases relative to adapted. Its correct supported acceptance gain over serving was 52 cases, +49.06 points [39.62, 58.49]. No inference about real traffic or the earlier 126-case study follows from this new mixture.

### Domain ranking and inference cost

Raw ranking treats supported as positive. AUPRC is average precision. FPR95 uses the first ROC point reaching ≥95% supported recall. Actual FPR includes the confidence floor. Warm p50, p95 and p99 use 270 single-message calls after 54 warmups per arm on the Ryzen 7 5800HS with one CPU thread.

| Arm | AUROC | AUPRC | FPR95 | Actual FPR | p50 / p95 / p99 ms | File bytes |
|---|---:|---:|---:|---:|---:|---:|
| Serving | .6383 | .2154 | .8593 | 4.58% | .492 / .608 / .688 | 3,002,948 |
| Adapted | .8182 | .5088 | .6763 | 16.27% | 2.753 / 3.403 / 3.651 | 23,557,964 |
| Binary | .9755 | .8865 | .1203 | 4.75% | 2.887 / 3.614 / 3.859 | 23,560,343 |
| Hybrid | .9716 | .8766 | .1475 | 4.58% | 3.591 / 4.654 / 5.569 | 23,791,403 |
| Prototype | .8685 | .6230 | .4441 | 5.08% | 2.834 / 3.598 / 3.934 | 23,599,677 |
| Margin | .8012 | .4931 | .6797 | 13.90% | 2.822 / 3.712 / 4.312 | 23,557,964 |

Training-vector extraction and fitting took 8.304 seconds combined. The study process peaked at 286,220,288 bytes across all models and evaluation buffers. This is not per-model residency. The binary gate added 2,379 serialized bytes. Timings exclude API overhead, disk loading and startup.

### Decision and error analysis

* Binary reduced unsupported accepts by 70.83% relative to adapted. Unsupported rejection gained 11.53 points [8.98, 14.24]. Against serving the difference was −0.17 points [−2.54, 2.20]. Intervals use 10,000 paired row bootstrap draws and ignore shared templates.
* Near-domain false accepts increased from 16 to 24 against serving (+2.47 points, limit +2). Ambiguous accepts increased from one to four. Supported wrong accepts rose from one to two, confusing order changes with purchases and invoice requests with invoice inspection.
* Post hoc, 14/40 held-out PIN changes passed the binary gate, accounting for half its 28 unsupported accepts. It accepted one of 40 transfer-fee queries versus 28 for adapted. These are new cases, distinct from the earlier ATM withdrawal study. Future work needs fresh held-out topics and more independently labeled in-domain examples. No thresholds were revised after scoring.

Ruff, 145 backend tests and 50/50, 16/16 and 264/264 offline cases passed. Predictions never authorize operations. No serving configuration changed.

## Phase 25 • Does semantic transfer improve safe coverage?

**Retain the serving classifier.** The adapted model classified 52 additional mapped examples correctly but accepted 36 more unsupported queries at its selected threshold. These are classification errors. No tools were invoked by the study.

[Preregistered design, data and model card](../docs/TRANSFER_STUDY.md) · [Machine-readable results](ml_evaluation.json) under `phase25` · [Test evidence](test_results.json). Protocol commit `cdb9e12b9f1435dfc114beb726279373098da6b3`. Single frozen run at `4d040100d9dcd9eb778cb1081af079c14c6edddb`. Raw results SHA-256 `56d9070e1f292dde9c8883b4be77809b719f12c9379b99b3ebc110004e1783b9`.

### Paired comparison

The heads used 14,726 filtered Bitext rows and frozen MiniLM embeddings. Adaptation added 247 mapped examples. All predictions compete across 27 classes. The external test covers only four intents from filtered BANKING77 and CLINC150. The diagnostics are small and previously known. No set estimates production traffic.

| Top label | Serving TF-IDF | MiniLM | MiniLM adapted | Adapted − serving, pp |
|---|---:|---:|---:|---:|
| External | 72/126 | 93/126 | 124/126 | +41.27 |
| Synthetic | 3610/3642 | 3621/3642 | 3620/3642 | +0.27 |
| Field-v1 | 8/24 | 13/24 | 13/24 | +20.83 |
| Shift-v2 | 26/54 | 42/54 | 41/54 | +27.78 |
| Frozen v3 | 3/27 | 19/27 | 20/27 | +62.96 |

External accuracy rose from 57.14% to 98.41%. The paired 95% bootstrap interval for the difference was +32.54 to +50.00 points (52 gains, zero losses). Adding the 247 examples to the semantic arm alone gained 31 correct, +24.60 points [17.46, 32.54]. Compared with serving, the unadapted encoder gained 29 and lost eight. These are within-sample comparisons conditional on the four labels, one seed and this mapping. Resampling rows cannot account for shared templates or unseen classes.

| External at 0.65 | Macro F1 | Weighted F1 | ECE10 | Top Brier | Multiclass Brier | Coverage | Correct among accepted | Wrong accepted |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Serving | .6091 | .6359 | .1400 | .2059 | .5847 | 22.22% | 26/28 | 2 |
| MiniLM | .8221 | .8252 | .0968 | .1611 | .3760 | 61.11% | 69/77 | 8 |
| Adapted | .9915 | .9919 | .0459 | .0215 | .0378 | 94.44% | 118/119 | 1 |

Macro F1 averages only labels present in ground truth. Two adapted errors went to classes outside the four, so none of those four picked up a false positive. Order tracking recall improved from 4/26 to 25/26 and refund tracking from 16/35 to 34/35. Reported precision is conditional on this label mix. Risk curves in JSON list threshold, coverage and error among accepted predictions. Null denotes no accepted examples. Per-class arrays list precision, recall, F1 and support.

### Why deployment was blocked

Synthetic and external development macro F1 were .9949 and .8397 for MiniLM versus .9931 and .9793 adapted. The adapted head won by mean macro F1. On calibration, 0.68 accepted 1,663/1,685 synthetic (two wrong) and 76/83 external (zero wrong). This changed acceptance only. Probabilities were unchanged.

| Rejected | Serving .65 | MiniLM .65 | Adapted .65 | Adapted .68 |
|---|---:|---:|---:|---:|
| External OOD | 167/169 | 124/169 | 126/169 | 131/169 |
| Ambiguous | 4/4 | 4/4 | 3/4 | 3/4 |
| Earlier unrelated | 11/12 | 12/12 | 12/12 | 12/12 |
| Frozen v3 unrelated | 12/16 | 11/16 | 10/16 | 10/16 |

At .68 the adapted head accepted 119/126 external (one wrong), 28/54 Shift-v2 (zero wrong) and 14/27 v3 (one wrong). It failed three rejection gates and accepted six wrong synthetic predictions versus two serving. External OOD acceptance increased from 1.18% to 22.49%. Post hoc inspection found 31/40 withdrawal-fee prompts labeled as cancellation fees, 6/30 recipes as placing orders and 1/30 weather requests as delivery periods. All 69 exchange-rate probes were rejected. The rejection mix matters. Improved in-domain calibration cannot establish open-set safety. Even top-label Brier worsened on v3 from .1395 to .1610. No test-driven retuning followed.

### Resource tradeoffs

Windows 11, Ryzen 7 5800HS, CPU single thread, batch one. Timing covers tokenization or vectorization through probability output. Each arm had 27 warmups and 270 timed predictions. Shared training encodings are counted in each standalone cost. Peak working set for the whole study was 278,544,384 bytes, including both heads, serving comparator and data. Per-arm memory and baseline training time were not measured here.

| Arm | Model files, bytes | Training encode + fit, seconds | p50 / p95 / p99, ms |
|---|---:|---:|---:|
| Serving | 3,002,948 | existing artifact | 0.501 / 0.619 / 0.753 |
| MiniLM | 23,557,964 | 46.721 + 0.808 | 2.954 / 3.680 / 4.868 |
| Adapted | 23,557,964 | 47.580 + 0.907 | 3.054 / 4.152 / 5.246 |

Byte counts include the tokenizer, ONNX graph and one numeric head or the serving joblib. Runtime libraries are excluded. Historical Phase 21 serialized the model and temperature together. Absolute latencies are local measurements.

Local checks passed 137 backend tests and offline gates of 50/50 deterministic trajectories, 16/16 scripted policies and 264/264 expanded cases. No live provider or shared database participated.

## Phase 21 intent generalization

The [frozen study](ml_evaluation.json) ran at `64013b1b74213da707c9d6bcfc6dd328d699165e`. It reused the recorded exact normalization and 0.88 character four-gram cosine overlap checks, segregated development and calibration cases, and reserved 27 AI-authored labeled prompts and 16 unrelated prompts before scoring. These small diagnostics contain fictional requests. Candidate training used 14,726 clean examples, plus 27 extra AI-authored examples for the augmentation arm. Each model used the same 0.65 acceptance threshold.

| Model | Original synthetic | Field-v1 | Shift-v2 | Frozen v3 | Wrong accepted Shift-v2 | Unrelated rejected, v3 |
|---|---:|---:|---:|---:|---:|---:|
| Serving | 3,610/3,642 | 8/24 | 26/54 | 3/27 | 3 | 12/16 |
| Word + character logistic | 3,626/3,642 | 8/24 | 24/54 | 8/27 | 1 | 14/16 |
| Augmented logistic | 3,627/3,642 | 8/24 | 24/54 | 7/27 | 0 | 14/16 |
| Augmented + temperature | 3,627/3,642 | 8/24 | 24/54 | 7/27 | 9 | 8/16 |

Temperature scaling lowered original synthetic ECE from 0.0642 to 0.0033 for the augmented model. Frozen v3 ECE rose from 0.1476 to 0.3395. The unaugmented candidate improved frozen v3 by five correct cases but lost two on Shift-v2. The sparse model median was 1.214 ms against 0.497 ms serving on 270 warmed single-example predictions per model. Evidence supports retaining the deployed classifier. Full confusion matrices, precision, recall, F1, Brier scores, coverage and latency are in the [study metrics](ml_evaluation.json).

![Frozen v3 calibration and risk versus coverage](../docs/screenshots/phase21-calibration.svg)

## Phase 22 loopback latency

[Paired trials](performance.json) ran at `9ce210d7ef6aace0ca0211bd58d6807e650c86c1` using the saved serving model, a fake provider and disposable SQLite. Each cell represents three trials of 120 chat requests and 120 prediction requests per trial. Configuration order alternated between repetitions. The table shows the median of the three chat trial results for each statistic.

| Clients | Executor | p50 ms | p95 ms | p99 ms | Valid chat requests/s |
|---:|---|---:|---:|---:|---:|
| 1 | Default | 6.916 | 7.679 | 7.956 | 143.59 |
| 1 | Four workers | 6.808 | 7.838 | 9.731 | 143.88 |
| 6 | Default | 39.577 | 54.963 | 61.005 | 144.40 |
| 6 | Four workers | 41.004 | 57.860 | 67.921 | 136.78 |
| 12 | Default | 89.774 | 146.944 | 195.999 | 120.50 |
| 12 | Four workers | 92.913 | 166.171 | 198.406 | 110.11 |
| 24 | Default | 183.148 | 744.801 | 1244.614 | 78.23 |
| 24 | Four workers | 181.201 | 707.695 | 1080.176 | 76.14 |

All 2,880 timed chats returned the expected order result in two steps with one tool and zero retries. All 2,880 prediction requests returned 200. At 24 clients the default p95 ranged from 743.867 to 780.313 ms between trials. Four workers reduced the median p95 there by 5.0% and the median p99 by 13.2%, while reducing throughput by 2.7%. At 6 and 12 clients the cap worsened median p95 and throughput. Across all cells the median of median executor queue times was at or below 0.297 ms and median classifier time stayed below 0.9 ms. Those center estimates suggest the need to investigate request scheduling and browser or client effects before attributing the tail to an individual stage. They do not locate the source of individual outliers.

The default worker count remains in service. This experiment kept deadline and transaction handling fixed and added benchmark-only timing for classifier, queue and worker service durations. Results describe a shared-host loopback workload. Live provider latency, cost and token measurements remain unrun.

**Phases 1–17** · [Application 6e10192](https://github.com/rsharma2be23-cloud/ReliableAI/commit/6e1019278f574239f46092fd678bc365926439aa) · [Last included push d0d97ec](https://github.com/rsharma2be23-cloud/ReliableAI/commit/d0d97ecec83979aa4528bef1b84bae7b508d6382) · [Machine-readable summary](summary.json) · [Résumé selections](RESUME_METRICS.md)

The agent passed **50/50** fixed trajectories and **16/16** scripted checks. The serving classifier correctly labeled **3,610/3,642** synthetic examples but only **8/24** and **26/54** handwritten examples. These outcomes measure different things. The trajectory harness supplies its own intent signal, so its pass rate cannot establish the classifier's reliability on customer messages.

## How to read the evidence

| Record | Evidence available | What it establishes |
|---|---|---|
| [ML evaluation](ml_evaluation.json) | Training metadata, preparation report and two local comparison JSON files | Per-intent precision, recall, F1 and support, confusion counts, calibration, rejection and model costs |
| [Trajectory benchmark](trajectory_benchmark.json) and [adversarial evaluation](adversarial_evaluation.json) | Seven trajectory and four policy reports, each with a Markdown companion | Repeated execution on the same fixtures, with expected errors scored against the specification |
| [Performance](performance.json) | Historical HTTP tables, build output and demo screenshots | Workload-specific latency, throughput, changes and operational snapshots |
| [Concurrency and recovery](concurrency_results.json) | Assertions in passing tests, workflow checks and historical demo notes | Write outcomes, replay, schema migration and restore counts |
| [Test results](test_results.json), [CI history](ci_history.md) and [security](security_audit.md) | Hosted job status and log excerpts, artifact listings, local caches and prior verification records | Test counts, timings, warning and failure history, accessibility and scan scope |

**Evidence rules.** A local result has a retained source file. A hosted result refers to a specific GitHub run. Historical aggregates lack their complete underlying sample logs. Assertions are fixture values checked by passing tests. Derived figures use recorded numbers, including rounded inputs where noted. Local reports without an embedded SHA use the relevant implementation revision for context. Full commit hashes and subjects are in [summary.json](summary.json). Missing observations remain unknown. No benchmark was rerun to fill gaps.

## Intent classification

### Original selection and holdout

[Data and attribution](../docs/DATASET.md) · Phase 2 training `c8ab904` · Phase 3 inference `ddf2229` · Phase 10 calibration review `f15e6b6`

Bitext supplied 26,872 synthetic instructions across 27 intents. Preparation removed 2,598 duplicates with zero invalid rows and zero conflicting duplicate rows. The resulting 24,274 examples were split into 16,991 training, 3,641 validation and 3,642 test rows with seed 42. Only instructions were features. Validation macro F1 determined the model choice before test scoring.

| Split | Model | Correct | Accuracy | Macro precision | Macro recall | Macro F1 | Weighted F1 |
|---|---|---:|---:|---:|---:|---:|---:|
| validation | Most frequent | 149 | 4.092% | 0.00152 | 0.03704 | 0.00291 | 0.00322 |
| validation | TF-IDF logistic | 3,610 | 99.149% | 0.99162 | 0.98939 | 0.99030 | 0.99147 |
| test | Most frequent | 150 | 4.119% | 0.00153 | 0.03704 | 0.00293 | 0.00326 |
| test | TF-IDF logistic | 3,610 | 99.121% | 0.99158 | 0.98939 | 0.99034 | 0.99120 |

The serving model gained **95.00 percentage points** of synthetic test accuracy over the majority baseline. Macro precision and recall average the per-class values stored in the reports. The JSON preserves weighted scores and the nonzero cells of each original confusion matrix.

The Phase 10 analysis recorded a **0.03565** binary Brier score for top-label correctness. At 0.65, the 3,311 accepted rows scored 99.94% accuracy and the 331 flagged rows scored 90.94%. Only 6 of 10 rows in the 10–20% confidence bin were correct. A short order question activated seven mostly generic features and produced 11.70% vs 10.02% for the top two labels. A low score is a reason to flag uncertainty. The application still requires independent authorization.

### Generalization and unsuccessful experiments

[Field measurements](../docs/MEASUREMENTS.md) · [Experimental protocol](../docs/GENERALIZATION.md) · Phases 13 and 16

Field-v1 covers eight intents, three examples each. Short and misspelled queries each scored 3/8 and paraphrases scored 2/8. Original rejection checks flagged all four ambiguous and four unrelated inputs. Shift-v2 adds two examples for each of 27 classes. These handwritten sets probe distribution shift and have subjective labels.

The follow-up excluded normalized matches and close lexical copies at character four-gram cosine similarity ≥0.88. It retained 14,726 train, 1,622 development and 1,685 calibration rows. No manual overlap was detected under that rule. A filtered word logistic model scored 0.98626 development macro F1. The word and character SVM scored 0.99937 and used a fitted temperature of 0.17870. It won selection for the offline comparison.

| Evaluation | Model | Correct | Accuracy | Macro F1 | Weighted F1 | Mean confidence | ECE | Flagged | Coverage | Accepted accuracy |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Synthetic | Serving | 3610/3642 | 99.12% | 0.9903 | 0.9912 | 87.47% | 0.1166 | 331 | 90.91% | 99.94% |
| Synthetic | Filtered word | 3594/3642 | 98.68% | 0.9851 | 0.9868 | 84.83% | 0.1387 | 423 | 88.39% | 99.88% |
| Synthetic | SVM | 3638/3642 | 99.89% | 0.9989 | 0.9989 | 99.80% | 0.0011 | 6 | 99.84% | 99.94% |
| Field-v1 | Serving | 8/24 | 33.33% | 0.3250 | 0.3250 | 25.02% | 0.1983 | 22 | 8.33% | 50.00% |
| Field-v1 | Filtered word | 7/24 | 29.17% | 0.2875 | 0.2875 | 26.96% | 0.1663 | 21 | 12.50% | 33.33% |
| Field-v1 | SVM | 11/24 | 45.83% | 0.5173 | 0.5173 | 59.26% | 0.2551 | 12 | 50.00% | 66.67% |
| Shift-v2 | Serving | 26/54 | 48.15% | 0.4526 | 0.4526 | 32.12% | 0.2489 | 49 | 9.26% | 40.00% |
| Shift-v2 | Filtered word | 25/54 | 46.30% | 0.4205 | 0.4205 | 30.24% | 0.2475 | 50 | 7.41% | 50.00% |
| Shift-v2 | SVM | 29/54 | 53.70% | 0.4940 | 0.4940 | 70.82% | 0.2587 | 21 | 61.11% | 60.61% |

Accuracy scores every labeled example. Macro F1 averages true classes. ECE averages the absolute confidence–accuracy gap over ten equal-width bins weighted by population. Lower is better. Coverage is the fraction accepted at ≥0.65. Accepted accuracy changes denominator with coverage.

| Model | Ambiguous rejected | Unrelated rejected | Serialized bytes | First p50 / p95 / p99 ms | Repeat p50 / p95 / p99 ms |
|---|---:|---:|---:|---|---|
| Serving | 4/4 | 11/12 | 3,002,951 | 0.49955 / 0.62448 / 0.73209 | 0.49245 / 0.58873 / 0.72488 |
| Filtered word | 4/4 | 11/12 | 2,602,343 | 0.49145 / 0.66517 / 0.92114 | 0.49530 / 0.69784 / 0.79190 |
| SVM | 4/4 | 9/12 | 4,759,579 | 1.25475 / 1.88621 / 1.98891 | 1.24825 / 1.54552 / 1.84949 |

Each local CPU run warmed up on 54 inputs and timed five passes, 270 single predictions per model, including vectorization and calibration. Both original comparison reports agree outside timing. The table uses recorded values at five decimals. Some published last digits differ from direct rounding. The JSON retains both the historical table and original report timings. Serialization includes the temperature pair. The deployed joblib alone measured 3,002,948 bytes at inventory.

**Decision.** The filtered word model lost correct matches on all three sets. The SVM gained 12.50 and 5.56 percentage points on the manual sets but accepted **13 wrong Shift-v2 labels vs 3**, rejected fewer unrelated inputs and had worse ECE on both manual sets. It was 58.50% larger with a first-run median about 2.51 times the serving model's. The original classifier and advisory threshold stayed in service.

## Agent behavior

[Trajectory specification](../backend/src/reliable_ai/evaluation/benchmarks/agent_trajectories_v1.json) · [Scoring](../backend/src/reliable_ai/evaluation/trajectory.py) · [Policy cases](../backend/src/reliable_ai/evaluation/reliability.py)

Each v1 task uses a fresh seeded SQLite database, deterministic provider and fixture intent. Success requires the correct tool sequence, validated arguments, stopping reason and task outcome. All seven local reports have 50 successes across 13 categories. All eight hosted backend summaries agree on the category metrics. These are repeated observations of **50 unique tasks**.

| Category | Cases passed | Category | Cases passed |
|---|---:|---|---:|
| already refunded | 4/4 | provider failure | 2/2 |
| ambiguous request | 4/4 | refund eligibility | 6/6 |
| direct answer | 4/4 | repeated tool call | 2/2 |
| execution limit | 2/2 | simulated refund | 6/6 |
| low confidence | 3/3 | tool failure | 2/2 |
| missing order | 3/3 | unauthorized access | 4/4 |
| order lookup | 8/8 |  |  |

- Exact sequence, tool selection, argument correctness and termination each scored **100%**. Unnecessary calls scored **0%**. No failure category was recorded. Ten tasks made no tool call. Two empty sequences count as a match.
- Of 50 terminations, 44 completed, two hit loop detection, two hit the tool limit, one encountered provider failure and one timed out. Two tool failures also triggered fallback. The four telemetry-enabled reports each counted eight execution fallbacks, three low-confidence signals and 88 fake-provider calls. Provider mean times ranged from 0.01776 to 0.02733 ms. Token usage was unreported.
- Four local scripted reports each passed **16/16**, including malformed calls, injected writes, identity substitution, timeout, rate limits and replay after a write. The case table in [adversarial_evaluation.json](adversarial_evaluation.json) shows termination and executed calls. Expected rejection is a successful policy outcome. Neither suite estimates live LLM behavior.

## End-to-end performance

[Historical load test](../docs/MEASUREMENTS.md) · [Load driver](../scripts/load_demo.py) · [Raw aggregate values and derived deltas](performance.json)

One Windows Python 3.12.4 Uvicorn process used the saved model, temporary SQLite and fake provider over loopback. Each endpoint had six warmups and six clients × 30 timed requests, excluding setup and login. The original pair and the final audit each reported zero errors per endpoint. The final audit completed **360/360** timed requests.

| Endpoint | Stage | p50 ms | p95 ms | p99 ms | Requests/s |
|---|---|---:|---:|---:|---:|
| predict | before | 38.937 | 42.691 | 56.856 | 151.14 |
| predict | phase 13 | 35.761 | 41.045 | 51.261 | 163.11 |
| predict | phase 17 | 33.474 | 40.368 | 51.147 | 171.24 |
| authenticated chat | before | 45.565 | 51.261 | 64.162 | 129.64 |
| authenticated chat | phase 13 | 40.100 | 45.249 | 57.681 | 144.60 |
| authenticated chat | phase 17 | 38.077 | 62.779 | 85.162 | 145.69 |

The paired Phase 13 change removed duplicate vectorization. Observed prediction throughput rose 7.92% and chat throughput rose 11.54%. Relative to the original run, final prediction throughput rose **13.30%** and p95 fell **5.44%**. Chat throughput rose **12.38%** and median latency fell **16.43%**, while **p95 rose 22.47% and p99 rose 32.73%**. Against Phase 13 alone, final chat p95 rose 38.74%.

Phase 17 moved blocking work to worker threads so deadlines could run during database waits. Median remaining traced time per chat rose from 0.434 to 5.275 ms. Median summed fake-provider time was 0.020 then 0.017 ms. These small warm trials cannot isolate a cause or predict external capacity. Signed changes use 100 × (later / earlier − 1).

Two demo screenshots showed 18 then 24 process requests, p95 64.3 ms, 16.7% HTTP errors, 50% then 60% low confidence, three then four tool calls and zero retries. These overlapping snapshots include intentional negative probes. They are separate from the load test and offline benchmark.

## Persistence, security and release checks

- **Concurrency.** On SQLite and PostgreSQL 16, eight same-key requests yielded one simulated refund and seven replays per engine. Eight distinct keys on another order yielded one creation and seven already-refunded results. The authenticated SQLite test also recorded 16 steps for eight requests. A 250 ms deadline test reported an unknown outcome and replayed safely after the delayed write. See [assertions and limits](concurrency_results.json).
- **Recovery.** The local demo record reports a SQLite schema upgrade from 0 to 1 preserving five orders, two users and two refunds. Hosted SQLite checks verified replay after restart. PostgreSQL restart and restore verified five orders, two users, two refunds and migration version 1. Existing SQLite primary and unique indexes served the three documented lookup paths. No index timing claim is supported.
- **CI.** [Phase 17](https://github.com/rsharma2be23-cloud/ReliableAI/actions/runs/49353123720) passed 107 backend tests with one warning, 18 frontend tests and six Chromium scenarios across four successful jobs. The historical default local backend suite had 106 passes. PostgreSQL adds a parameterized case in CI. The initial secret scan failure, correction, skipped audit and subsequent results are retained in [security_audit.md](security_audit.md).
- **Accessibility.** Four retained browser failure contexts show contrast twice, scrollable-region focus and landmark uniqueness. Later hosted Chromium tests passed with axe and width assertions. The local demo record reports nine axe states without violations and overflow checks across widths from 320 to 1,440 px. Automated checks cover sampled states only.
- **Earlier checks.** Local records include one Phase 1 health test, 72 backend and 18 frontend passes at Phase 9, an initial readiness failure and a frontend duration-format regression. [Local and hosted results](test_results.json) separate targeted reruns from whole suites. No standalone totals are asserted for phases with only implementation history.

## Provenance and gaps

The restricted local evidence archive has **136 byte-verified copies plus eight selected CI extracts**. Its private `manifest.csv` lists each source, destination, byte count, SHA-256 and evidence type. `INDEX.md` groups the files. The archive includes processed split inputs and 79 test-generated fixtures for context. Neither contributes additional benchmark results. No standalone metric CSV was found. The hosted artifact listings contained screenshot bundles only.

Git contains these curated summaries. Raw data, browser failure contexts, private logs, databases and model binaries stay outside this directory. No per-request HTTP traces, full pre-CI test history, live-provider costs, production SLOs, code coverage percentages or independent audit results were available. The snapshot ends before this documentation commit so subsequent CI executions do not change historical denominators.
