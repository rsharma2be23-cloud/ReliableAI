# Phase 25 • transfer protocol v1

Frozen before inference. Study base `7803c87200c3362f759c32fb3e63742b5fd9969c`. The SHA-256 of the canonical private protocol.json is `f72c2e51dd5ae254775c31068e49e694c67e43d35120c3d93c47128533ff141a`. It binds all input files, ordered partition fingerprints and counts. Stop on mismatch. The existing diagnostics were previously inspected. Only the external test is new.

## Dataset card and intent crosswalk

Use the [existing Bitext preparation](DATASET.md) under CDLA-Sharing 1.0. The 24,274 cleaned examples are generated and class counts range from 436 to 997. Reuse the three processed splits and trusted artifact with Phase 21 hashes. Do not train on any authored diagnostic or augmentation. Reserve all historical tests, filter calibration then development then training using the [previous method](GENERALIZATION.md), and exclude all v3 study prompts. The new heads use 14,726 synthetic training rows, 1,622 development and 1,685 calibration. Serving used the historical unfiltered train and validation, so this compares complete pipelines.

External data for local research and evaluation only. Credit the authors, link the licenses and identify filtering and remapping. Distribute aggregate findings only. Keep the original text, private fingerprints and fitted weights out of Git.

* [BANKING77](https://huggingface.co/datasets/PolyAI/banking77), [Casanueva et al. 2020](https://aclanthology.org/2020.nlp4convai-1.5/), PolyAI, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). [Original CSVs](https://github.com/PolyAI-LDN/task-specific-datasets/tree/57ec275d8078af65b7731c2a98be812d844a6d6b/banking_data). 10,003 train rows with 35–187 per class and 3,080 test rows with 40 each. Annotated banking queries. Individual authorship and real traffic provenance are unverified.
* [CLINC150](https://github.com/clinc/oos-eval/tree/828f8093932c8fe6ca7936c3d2e52903b1c523de), Larson et al. 2019, [CC BY 3.0](https://github.com/clinc/oos-eval/blob/828f8093932c8fe6ca7936c3d2e52903b1c523de/LICENSE). Crowd workers responded to scenarios or paraphrased seeds. Use only in-scope train and test from data_full. Its own out-of-scope label does not establish incompatibility with our taxonomy.

| Original label | Evidence required | Remapped intent | Test n |
|---|---|---|---:|
| terminate_account | account | delete_account | 38 |
| edit_personal_details | details, name, information or profile | edit_account | 27 |
| Refund_not_showing_up | refund | track_refund | 35 |
| CLINC order_status | order, package, shipment or parcel | track_order | 26 |

Respect source labels and require whole-word evidence. Exclude address, password, PIN and cancellation conflicts. Training spot checks found mixed cancellation and timing questions under request_refund. Reject this entire label, card-specific operations, generic order and every other unsupported mapping. Hold out exchange rates from both sources, bank withdrawal fees and CLINC weather and recipes as OOD. Skip possible emails, URLs and long digit sequences. These heuristics cannot ensure anonymization or remove every label error. Keyword selection, domain and possible encoder pretraining overlap limit inference. No production accuracy claims.

Compare against all historical splits and probes using normalized equality or ≥0.88 cosine on binary character four-grams. Of 431 mapped train and 297 test candidates, discard one historical exact hit and 19 external exact/near repeats, giving official test rows priority. Stratify remaining train 60/20/20 with seed 42, giving 247/83/83. Training counts are 57/49/90/51 in table order. Test contains 126 mapped and 169 rejection probes. No official test rows enter fitting or selection. The legacy synthetic test can still share templates with historical serving training.

For wider coverage collect consented de-identified support requests from independent contributors. Split by contributor and template before labeling. Sample short, misspelled, multi-intent and unsupported requests. Have two blind reviewers assign one of 27 labels, ambiguous or unsupported, adjudicate differences with a third reviewer, report agreement and exclusions, then seal an untouched test by hash. Target at least 50 independent test items per class and report class intervals. Keep the four-label transfer score separate.

## Preregistered model card and decision

* CPU AVX2 [all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/tree/1110a243fdf4706b3f48f1d95db1a4f5529b4d41), Apache 2.0. Frozen 23,046,789-byte quantized ONNX plus 466,247-byte tokenizer. Single input, at most 256 tokens, no padding, masked mean pooling and unit normalization. No custom remote code. Two 27-way logistic heads (C=10, max_iter=1000, seed 42) use identical embeddings, first synthetic only then adding the 247 mapped examples. This isolates data contribution. No threshold tuning on test.
* Choose one head by mean of synthetic and external development macro F1 with ties favoring synthetic only. Also evaluate its selective policy using the lowest threshold in 0.65 to 1 by .01 with zero external calibration wrong accepts and at most 0.5% error among accepted synthetic calibration predictions. Require nonzero coverage on both, otherwise abstain everywhere. No probability scaling. Report fixed 0.65 on every model including serving and report the selective variant separately.
* One scoring pass. Primary endpoint is external macro F1 across true labels with all 27 possible predictions. Give paired accuracy deltas with 95% percentile intervals from 10,000 paired row bootstrap samples, seed 42. Secondary outcomes cover all prior suites, per-class metrics, ten equal-width top-confidence ECE, top-label and multiclass Brier (sum across classes), risk versus coverage, incorrect accepts, rejection and coverage. Abstention never counts as a correct classification. Include warm single-message CPU latencies over ten passes of frozen v3 after one warm pass, training time, process memory and bytes of required files. Report statistical limitations from correlated examples and few intents.
* Advance only the development winner with the calibration policy if external macro F1 improves, paired external accuracy interval excludes zero in favor of the candidate, synthetic accuracy drops ≤0.5 percentage points, Shift-v2 and v3 accuracy do not fall, and wrong accepts and OOD accepts never increase on any respective suite while labeled coverage never falls. No automatic deployment. Even a passing model requires independent full-taxonomy data, resource review and a separate serving safety review. Confidence never confers tool permissions.

## Reproduce in an empty isolated checkout

The study [results and decision](../metrics/MASTER_METRICS.md#phase-25--does-semantic-transfer-improve-safe-coverage) are offline research only. The adapted model failed four gates. Serving still uses the original TF-IDF pipeline and threshold. Do not install these dependencies into the app or load research heads in the agent.

Use a fresh checkout of the study code on E: and CPython 3.12.4 x64 with AVX2. Supply the three trusted Phase 21 CSVs at `data/processed/{train,validation,test}.csv` and the original `models/intent_classifier.joblib` from a known local archive. The input digests in `transfer_data.py` are mandatory. Historical artifacts can differ across library releases. Never substitute an untrusted pickle. The study pins scikit-learn 1.9.1 for historical compatibility separately from the service lock. No API credential is needed.

```powershell
. .\scripts\dev-storage.ps1
$env:OPENBLAS_NUM_THREADS = $env:MKL_NUM_THREADS = $env:OMP_NUM_THREADS = '1'
$env:PYTHONUTF8 = '1'
$env:PYTHONPATH = "$PWD\backend\src"
uv venv --python 3.12 .venv
$py = "$PWD\.venv\Scripts\python.exe"
uv pip install --python $py --only-binary :all: -r scripts/phase25-requirements.txt
& $py -m pytest -q backend/tests/test_transfer_data.py backend/tests/test_semantic_study.py backend/tests/test_robustness.py backend/tests/test_ml_dataset.py backend/tests/test_ml_training.py
& $py -m reliable_ai.ml.transfer_data --fetch
& $py -m reliable_ai.ml.semantic_study
```

The first module fetches only missing pinned assets. Omit `--fetch` if these are already present. The second module is offline and verifies the hashes before deserialization. The private directory `artifacts/phase25/` holds the source files and `protocol.json`. The study creates `run-v1/` exclusively. Use a separate fresh workspace for replication. Preserve prior runs.

* `selection.json` records the winner before test inference. Each head archive contains coefficients, intercept and ordered labels. Nine suite archives store probabilities, class order and targets without prompts. Read NumPy archives with `allow_pickle=False`.
* `results.json` includes all thresholds, per-class results, timings, calibration diagnostics, resource measurements and promotion failures. `checksums.json` covers all 13 other run files. The local audit independently recomputed counts, macro F1, false accepts and rejection from the saved probabilities.
* The combined exchange-rate probes came from both datasets. A separate post hoc breakdown joins the original labels to the retained OOD rows and counts accepted top predictions using the stored probabilities. No second scoring pass was used. Future experiments need fresh rejection calibration and independent blind tests.

## Phase 25B • domain rejection protocol v1

Research base `5fa3f2f4e34c24ecba0ee9e96b311a9ea0bb21bd`. Freeze the manifest, scoring and decision below before model selection or scoring. Canonical manifest digest `43f807d38610e6bced76370efaee85d1c2b6706fcbf6a810ae8a6db94129ca41` (Python json.dumps with default separators). Previous test suites are historical diagnostics. No fitting or evaluation on those rows in this study.

### Corpus and leakage controls

Use the same licensed files and attribution above. BANKING77 contains public annotated banking queries of uncertain authorship. CLINC150 is crowdsourced. No additional downloads. Local screening skips email markers, URLs and long digit strings in new topic pools. Raw text stays private except for new AI-authored fictional probes in domain_probes.py.

| Fold | Supported | Near | Far | Ambiguous | Total |
|---|---:|---:|---:|---:|---:|
| Gate training | 1630 | 360 | 312 | 24 | 2326 |
| Development | 59 | 128 | 108 | 15 | 310 |
| Calibration | 59 | 126 | 107 | 15 | 307 |
| New test | 106 | 324 | 237 | 29 | 696 |

* Gate training alone reuses 48 historical fit examples per Bitext class and all 247 transfer fit examples. The heads remain frozen. Screen every new row against historical Bitext, authored sets and all previous transfer pools by canonical equality or binary four-gram cosine ≥.88. Keep first representatives among new rows, prioritizing official test. Across 2,149 new candidates, zero historical matches and 53 internal matches. This does not guarantee paraphrase or encoder-pretraining independence.
* Use previously unused topics. Review individual BANKING77 request_refund rows for purchase cancellation, policy or refund requests, skipping doubtful cases. CLINC order requires purchase language and excludes product searches. Evaluate intent of the request independent of the ability to execute it. Public test positives span three labels (27 orders, 20 refunds, five cancellations). Remaining 54 positives are two simulated probes per label, including overlapping payment, fee and refund vocabulary. No independent human labels across all 27 were available. The same author designed probes across splits. Text was inspected for mapping, so the holdout is sealed against model selection rather than blind to the author.
* Near negatives include banking transfers, fees, transaction history, account freezing, reservation cancellation and simulated non-store refunds. Far negatives include music, directions and translation. Generic assistant cancellation with insufficient shop context and simulated underspecified instructions require abstention. Four topics occur only in test (transfer timing, PIN changes, oil changes and next song). Cap source topics at 90 by deterministic text hash. Partition unused source training rows within topic and label by repeating dev, calibration, train, train, train after hash sorting. Use official test only for final assessment. All labels and row indices are in domain_data.py. Test contains 618 public and 78 simulated examples.
* Compare TF-IDF at .65 and adapted MiniLM at .68 with four selective policies. Use a top-two margin, maximum cosine to normalized supported class means, balanced binary logistic on normalized embeddings (C=10), and the mean of binary and balanced word unigram/bigram TF-IDF logistic support probabilities (C=10). No examples or labels encoded as inference rules. Require both gate score ≥ cutoff and maximum semantic probability ≥.68. Rejection is advisory and cannot authorize a tool. Domain and intent share the frozen encoder. Selective calibration avoids conformal guarantees under deliberate topic shift.

### Locked selection and evaluation

1. Search gate cutoffs 0 through 1 in .01 steps. Require coverage at least 80% of adapted coverage. Among eligible cutoffs minimize the sum of positive rate excesses over 5% near accepts, 2% far accepts, 10% ambiguous accepts and 5% supported wrong accepts (denominator all supported). Break ties by more correct accepts, fewer total errors including unsupported accepts, then higher cutoff. Choose family on development only, with remaining ties in the order binary, hybrid, prototype, margin. Refit each family's cutoff on calibration for reporting. Only the development winner can advance. Lock choices before test scoring.
2. Score the final fold once. On supported rows report pre-rejection top-label accuracy, per-class results, macro F1 over present true labels, ECE10, top-label and multiclass Brier, coverage, false rejection, accepted accuracy, incorrect accepts and threshold risk curves. Domain AUROC, average precision (step AUPRC) and FPR at the first ROC point reaching 95% supported recall use raw gate scores or comparator top confidence. Supported is positive, all abstention targets are negative. Report the actual two-stage FPR separately. Pair 10,000 bootstrap resamples of rows with seed 42 for percentage-point differences, conditional on the chosen mixture. Measure warmed single-thread CPU p50/p95/p99 on the same 270 simulated queries per arm, file sizes excluding runtimes, and process memory. Keep all predictions and unfavorable arms.
3. Require top accuracy and macro F1 above serving, at least baseline coverage, ≥80% of adapted coverage overall and ≥75% of adapted coverage separately on public and simulated positives. Require accepted accuracy ≥95% and no more supported wrong accepts than serving. Require overall unsupported acceptance ≤ serving +1 point and ≤ half adapted, near ≤ serving +2 points, far ≤ serving +1 point, ambiguous wrong count ≤ serving. Paired 95% intervals must favor the candidate over serving on correct supported accepts and over adapted on unsupported rejection (lower endpoint >0). Require p95 ≤10 ms and artifact bytes ≤35 MB. Failure retains serving. Passing permits an optional research configuration only. No second selection on test.

### Reproduce Phase 25B

Use the environment and pinned assets from Phase 25 above, including the existing verified `artifacts/phase25/run-v1/adapted.npz` with SHA-256 `c92be9894630e9c90d4972c18a25436cd1cf23c395f465dde07be4a77c662c8b`. No acquisition, intent refit or Phase 25 scoring is required. Run in a fresh isolated replica on E: with the original `protocol.json` and trusted baseline. Keep the original research outputs intact.

```powershell
. .\scripts\dev-storage.ps1
$env:OPENBLAS_NUM_THREADS = $env:MKL_NUM_THREADS = $env:OMP_NUM_THREADS = '1'
$env:PYTHONUTF8 = '1'
$env:PYTHONPATH = "$PWD\backend\src"
$py = "$PWD\.venv\Scripts\python.exe"
& $py -m pytest -q backend/tests/test_domain_study.py
& $py -m reliable_ai.ml.domain_data
& $py -m reliable_ai.ml.domain_study
```

The builder verifies historical inputs and rebuilds partition membership without any inference. The original archive retained probabilities and heads, with no vector cache. Phase 25B encodes only its four folds and writes hash-checked NumPy caches. The binary and hybrid gates use balanced logistic regression with a 1,000-iteration cap and random state 42. A single encoder supplies both the domain score and the 27-way distribution. The reference implementation evaluates both for measurement, without early exit. The margin is the difference between the two highest intent probabilities.

Keep `artifacts/phase25b/` private. It holds manifest, ordered folds, embedding cache, gate diagnostics, environment, tests and the evidence index. The exclusive `run-v1/` directory holds selection.json written before opening the test fold, original probabilities, gate scores, acceptance masks, models, latency samples, full risk curves, results and checksums. Read numerical predictions with pickle disabled. The gate joblib files are research outputs only. Never load untrusted serialized models.

[Results, error analysis and decision](../metrics/MASTER_METRICS.md#phase-25b-domain-rejection) and [aggregate scores](../metrics/ml_evaluation.json) preserve every arm. In the private labels section the inherited diagnostic helper also emits legacy .65 acceptance fields. Use the scores section for actual gates. The public archive omits those legacy fields and samples risk curves every .10. Overall risk metrics depend on the prevalence of supported requests. No exchangeability guarantee or production estimate is implied.
