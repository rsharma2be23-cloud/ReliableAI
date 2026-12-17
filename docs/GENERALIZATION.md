# When more confident predictions are less reliable

## Phase 27 promotion decision

Keep the TF-IDF logistic serving pipeline. Phase 25 research at 7a34a91ceb62261bc181e25deb0204ad4ec8bb88 did not pass the reliability criteria. The audited live cases supplied fixed low-confidence context. Neither their pre-check sequence nor same-key replay failure establishes a classifier problem. No threshold tuning or new training occurred. A future semantic suggestion may guide clarification only after independent all-intent and near-domain evaluation, leakage checks, calibration, false accept and false reject gates. It must never grant write authority. [Failure analysis](PHASE27_BASELINE.md)

**Decision** — Keep the shipped word TF-IDF logistic model and 0.65 threshold. The offline candidate improves top-label accuracy, but makes more high-confidence errors on unfamiliar language. Classifier confidence is advisory and never grants permission for a tool.

## Repeat the comparison

Prepare the pinned data and the original artifact with seed 42 as described in the README. Use the editable locked Python environment from the repository root. In PowerShell on the E: workspace run

```powershell
. .\scripts\dev-storage.ps1
$env:OPENBLAS_NUM_THREADS = '1'
$env:MKL_NUM_THREADS = '1'
$env:OMP_NUM_THREADS = '1'
backend\.venv\Scripts\python.exe -m reliable_ai.ml.robustness --output "E:/Temp/intent-$([guid]::NewGuid()).json"
```

The CLI refuses existing output files. It loads only the trusted local baseline and fits the experimental models in memory. The report includes per-class precision, recall, F1 and support for every scored class and each model. Never load an untrusted joblib artifact.

```mermaid
flowchart LR
  A[Bitext training split] --> B[Remove reserved overlaps]
  V[Validation split] --> D[Development]
  V --> C[Calibration]
  B --> W[Word TF-IDF + logistic]
  B --> H[Word and character TF-IDF + linear SVM]
  W --> S[Select by development macro F1]
  H --> S
  D --> S
  S --> T[Fit one temperature]
  C --> T
  T --> E[Frozen comparison]
  L[Unchanged serving model] --> E
  X[Synthetic holdout and manual suites] --> E
```

## Experiment design

- Historical model trained on 16,991 training and 3,641 validation cases. Historical splitting removed normalized duplicates but can retain similar templates. Re-evaluate it unchanged as the deployment comparator.
- Reserve all 3,642 test cases and both manually written sets. Split original validation in half by intent with seed 42. In order of priority, reserve evaluation, calibration, development and then training. Discard lower-priority overlaps after case and punctuation normalization or cosine similarity ≥0.88 on binary character four-grams. The experimental split retains 14,726 training, 1,622 development and 1,685 calibration examples. No manual case matched historical fit data by this test. This filter catches close lexical copies, not every semantic paraphrase.
- Fit a fresh original word logistic model and a linear SVM combining word unigrams and bigrams with within-word character 3–5 grams. Subword features can retain evidence after a misspelling. Select on development macro F1 only (0.9863 vs 0.9994). Fit a single positive softmax temperature on calibration log loss (0.17870). No held-out labels are used for selection, calibration or training. The independent questions stay out of the training vocabulary. The evaluation threshold remains fixed.
- Field-v1 includes three examples for each of eight classes and is an existing diagnostic. Shift-v2 adds two separately authored examples per class across all 27 intents. Neither is a sample of production traffic. Rejection checks combine four ambiguous questions and 12 unrelated messages, including unrelated uses of support vocabulary. Confidence-based rejection is a limited proxy for out-of-domain detection.

## Results

Accuracy, macro F1 and support-weighted F1 include all labeled cases. Macro averages over true classes, including zero-recall classes. ECE is the ten-bin top-label diagnostic in [Measurements](MEASUREMENTS.md). Coverage is the fraction at or above 0.65. Accuracy among accepted cases has a different denominator for each model.

| Set | Model | Correct | Macro F1 | Weighted F1 | ECE | Fallback | Coverage | Accepted accuracy |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Synthetic | Serving | 3610/3642 | .9903 | .9912 | .1166 | 331 | 90.91% | 99.94% |
| Synthetic | Clean word | 3594/3642 | .9851 | .9868 | .1387 | 423 | 88.39% | 99.88% |
| Synthetic | SVM | 3638/3642 | .9989 | .9989 | .0011 | 6 | 99.84% | 99.94% |
| Field-v1 | Serving | 8/24 | .3250 | .3250 | .1983 | 22 | 8.33% | 50.00% |
| Field-v1 | Clean word | 7/24 | .2875 | .2875 | .1663 | 21 | 12.50% | 33.33% |
| Field-v1 | SVM | 11/24 | .5173 | .5173 | .2551 | 12 | 50.00% | 66.67% |
| Shift-v2 | Serving | 26/54 | .4526 | .4526 | .2489 | 49 | 9.26% | 40.00% |
| Shift-v2 | Clean word | 25/54 | .4205 | .4205 | .2475 | 50 | 7.41% | 50.00% |
| Shift-v2 | SVM | 29/54 | .4940 | .4940 | .2587 | 21 | 61.11% | 60.61% |

| Model | Ambiguous rejected | Unrelated rejected | Serialized bytes | p50 / p95 / p99 ms |
|---|---:|---:|---:|---:|
| Serving | 4/4 | 11/12 | 3,002,951 | 0.500 / 0.625 / 0.732 |
| Clean word | 4/4 | 11/12 | 2,602,343 | 0.492 / 0.665 / 0.921 |
| SVM | 4/4 | 9/12 | 4,759,579 | 1.255 / 1.886 / 1.989 |

First local run, single-thread CPU settings above. In-process single-example probabilities include vectorization and calibration. Warm up once across 54 cases then time five passes (270 samples). Sizes use uncompressed joblib serialization of the model and temperature pair for each variant. These are separate from API timings.

The SVM accepted 13 incorrect Shift-v2 labels versus three for the serving baseline. Its excellent calibration on matched synthetic text failed to transfer. Three additional top-label matches on each small manual set are insufficient evidence to switch. Before another selection cycle collect diverse independently labeled support messages with consent, include short and misspelled queries in a new development sample, calibrate using representative data, and reserve new blind tests. A semantic encoder would introduce download, latency and supply-chain costs before we have sufficient representative evaluation data.
