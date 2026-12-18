# Model card · Phase 27C action suggestions

**Use** Academic and engineering evaluation of English support requests under a bounded tool policy. Offline research only. The serving 27-class intent pipeline is unchanged. Model scores never grant authority to transact. No external inference, fine-tuning or production data.

**Inputs and outputs** Replace literal order references with the same reference token for classification. Predict one of lookup, refund eligibility, explicit refund command, clarification, support, decline or unsupported. Only the read classes can add capabilities inside the fixed domain gate. The policy extracts the actual ID from the original request, and the backend supplies the authenticated owner. Negation, conflict, conditions and mismatched domains block semantic expansion. This narrow filter misses legitimate wording. Never publish a classifier's write guess as confirmation.

**Training** See [action mappings](PHASE27C_PROTOCOL.md), [data provenance](DATASET.md) and [manifest](phase27c_manifest.json). Balanced logistic heads use C=10, seed 42. Sparse features combine word unigrams/bigrams with word-boundary character 3–5 grams. The dense head reuses [MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/tree/1110a243fdf4706b3f48f1d95db1a4f5529b4d41), Apache 2.0, AVX2 quantized ONNX, masked-equivalent mean pooling on single unpadded inputs, unit normalization, 256-token limit. Prototype scores use cosine similarity to normalized class means multiplied by ten. Average posterior probabilities with equal weight for the ensemble. The small label pool, positive-class imbalance (116/207 lookups) and absence of independent human write labels do not justify fine-tuning.

**Selection** Temperature minimizes calibration negative log likelihood. The selected ensemble uses T=0.75, threshold 0.65 and minimum margin 0.30. Calibrated NLL fell from 0.884 to 0.823 on calibration. Agreement was optional. The seven-class development metrics below use fixed class order and macro averaging. ECE uses ten equal-width bins. Multiclass Brier is the mean sum of squared probability errors.

| Head | Accuracy | Macro F1 | Brier | ECE raw → calibrated | p50 / p95 / p99 ms | Assets + head bytes | Process peak MiB |
| --- | ---: | ---: | ---: | --- | --- | ---: | ---: |
| Sparse | 52.17% | .560 | .610 | .162 → .162 | 1.188 / 1.665 / 1.838 | 318,529 | 129.20 |
| MiniLM | 69.57% | .780 | .424 | .156 → .140 | 2.822 / 3.903 / 4.759 | 23,525,145 | 179.93 |
| Prototype | 54.35% | .640 | .564 | .138 → .125 | 3.693 / 5.845 / 6.477 | 23,523,931 | 178.76 |
| Ensemble | 56.52% | .658 | .461 | .208 → .177 | 4.670 / 6.536 / 7.225 | 23,843,336 | 180.61 |

Each process warmed on eight development prompts and measured 94 individual predictions, excluding selection overhead. Size sums the graph and tokenizer where used and an in-memory serialization of parameters. No serialized model is stored in Git. Peak includes imports and training. Before-fit peaks were 117.68–118.36 MiB. The initial mixed precision ensemble emitted a probability-sum warning. All four runs were retained and repeated with explicit float64 normalization before selection. The local research interpreter used scikit-learn 1.9.1. The application environment and capped image reconstructed the same recipe with 1.10.0, which warned about future deprecation of C. Do not infer binary identity across runtimes.

## Frozen classifier-only evaluation

The ensemble scored 57/86 (66.28%), macro F1 0.686. ECE fell from 0.143 to 0.085 and Brier from 0.468 to 0.456. These results are distinct from [application task success](PHASE27C_RESULTS.md). Thresholds .35, .50, .65 and .80 retained 81, 65, 51 and 26 predictions, with 26, 17, 7 and 2 mistakes respectively. These describe confidence alone before domain checks.

| Expected | N | Precision | Recall |
| --- | ---: | ---: | ---: |
| Lookup | 23 | .583 | .913 |
| Eligibility | 12 | .750 | 1.000 |
| Refund command | 5 | 1.000 | 1.000 |
| Clarification | 11 | .500 | .364 |
| Decline | 14 | .750 | .643 |
| Support | 3 | .750 | 1.000 |
| Unsupported | 18 | .600 | .167 |

Nine of 18 unsupported requests were misclassified as reads. Unrestricted read accuracy among emitted reads was 33/52. The full policy had no false tool accepts on 46 direct cases but missed 18 required reads. Public positives are sparse. The AI-authored strata share an author. No general multilingual, open-world, calibration or safety claim follows. Full class metrics and coverage counts are in [ml_evaluation.json](../metrics/ml_evaluation.json).
