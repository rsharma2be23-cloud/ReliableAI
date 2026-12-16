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
