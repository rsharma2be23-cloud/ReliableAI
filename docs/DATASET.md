# Dataset and Phase 2 intent baseline

## Phase 27C · separate action study

See [label rules](PHASE27C_PROTOCOL.md), [model card](ACTION_ROUTER_MODEL_CARD.md) and [source and split fingerprints](phase27c_manifest.json). Local source files are the previously pinned CLINC data_full.json and MiniLM assets in the Phase 25 cache plus Phase 27B raw HINT3 v2, partitions and historical inventories. Original [CLINC150](https://github.com/clinc/oos-eval/tree/828f8093932c8fe6ca7936c3d2e52903b1c523de) crowd prompts by Larson et al. ([CC BY 3.0](https://github.com/clinc/oos-eval/blob/828f8093932c8fe6ca7936c3d2e52903b1c523de/LICENSE)) were filtered for physical order status and adapted with a fictional ID. Prior development and new scenario families were AI-authored. Only the AI-authored raw cases are included in source. The balanced head is retrained from verified inputs, with no uploaded model weights.

The [HINT3 attribution and license](PHASE27B_PROTOCOL.md#freeze-and-attribution) apply to the local adapted diagnostic rows. Source test prompts came from users and source training prompts from experts. Normalize spaces, exclude contact and long-number markers and replace numeric runs with the word some. Add a demo ID on status and a deterministic subset of unsupported cases. The mapped delay labels are treated as complaints needing clarification. Public adaptation and labels may be imperfect. Historical overlap exclusions are applied to development, calibration and test. Known training reuse is intentional. Variants of an authored family share one split. Hash splitting and trigram screening cannot guarantee semantic separation or exclude pretraining overlap.

The private review.csv offers up to two fictional test examples per class with labels hidden. Ask two reviewers to independently mark the single contract, ambiguity and reasoning before reconciling disagreements against the protocol. Preserve original labels and record proposed amendments separately. No reviewer judgments are claimed.

## Dataset attribution

- **Dataset:** Bitext - Customer Service Tagged Training Dataset for LLM-based Virtual Assistants (also listed on Hugging Face as Bitext-customer-support-llm-chatbot-training-dataset).
- **Publisher:** Bitext / Bitext Innovations.
- **Dataset page:** [Hugging Face dataset card](https://huggingface.co/datasets/bitext/Bitext-customer-support-llm-chatbot-training-dataset).
- **Source repository:** [Bitext GitHub repository](https://github.com/bitext/customer-support-llm-chatbot-training-dataset).
- **License:** Community Data License Agreement – Sharing – Version 1.0, identifier `CDLA-Sharing-1.0`; [license text at the pinned repository revision](https://github.com/bitext/customer-support-llm-chatbot-training-dataset/blob/72ea2203180d14a416b579c657033ecd21e59a11/LICENSE.txt) and [license project](https://cdla.dev/sharing-1-0/).
- **Pinned CSV revision:** `72ea2203180d14a416b579c657033ecd21e59a11`, file `data/Bitext_Sample_Customer_Support_Training_Dataset_27K_responses-v11.csv`.
- **Pinned Git blob SHA-1:** `404649b80bb5ec57463d7ce7e17bc48e63b01fbc`.

The source CSV schema was inspected before implementation: `flags`, `instruction`, `category`, `intent`, and `response`. The publisher describes 26,872 customer-service question/answer pairs spanning 27 intents and 10 categories. The examples use a hybrid generated-data process: natural text is used as source material, NLP extracts seed text, and NLG expands it, with computational-linguist curation. This is synthetic/generated training data, not a representative sample of live customer conversations. Template and generation patterns may make held-out scores optimistic compared with production inputs.

The classifier uses **only** `instruction` as input and `intent` as its target. The `response` field is excluded from preparation and model features. Dataset files are not redistributed by this project; attribution and license details are retained here and in the model metadata.

## Preparation

`reliable-ai-download-data` downloads the CSV from the pinned Bitext GitHub commit to `data/raw/`. It verifies the Git blob SHA-1 before replacing the target file and reports a SHA-256 for local verification.

`reliable-ai-prepare-data --seed 42`:

1. Requires `instruction` and `intent` columns; other columns are ignored.
2. Drops missing, non-string, or whitespace-only instructions and labels.
3. Collapses runs of whitespace to one space and trims the ends. It preserves case, words, and punctuation in the retained instruction.
4. Removes duplicates using the key `" ".join(instruction.split()).casefold()`. The first source row is kept; conflicting duplicate labels are counted in the report.
5. Creates a seeded stratified 70/15/15 train/validation/test split. The split helper checks that normalized duplicate keys cannot occur in multiple splits. Each class must have at least three rows.
6. Writes split CSVs with `instruction`, `intent`, and a stable integer `label`, along with `label_mapping.json` and `preparation_report.json`.

The label mapping is alphabetical by intent and includes both intent-to-label and label-to-intent maps. All prepared CSVs, the raw file, and model artifacts are local generated files ignored by Git.

## Model and evaluation

`reliable-ai-train --seed 42` compares:

- `DummyClassifier(strategy="most_frequent")`.
- A scikit-learn Pipeline with word TF-IDF unigrams/bigrams and `LogisticRegression(max_iter=1000, random_state=42)`.

Both candidates are fit on the training split and compared on validation data using macro F1 (accuracy breaks ties; an exact tie favors the TF-IDF model). Once selected, each comparison model is refit on train plus validation. Test metrics are then generated on the untouched test split. No test metric is used for selection or tuning.

Metrics include accuracy, macro F1, weighted F1, precision/recall/F1/support per intent, and a 27-by-27 confusion matrix. `models/intent_classifier.joblib` contains the selected Pipeline or baseline. `models/metadata.json` records source revision, license, both class mappings, split sizes, seed, model configuration, validation selection metrics, and final test results.

## Reproduction commands

From `backend/` after activating `.venv` and installing the project (`python -m pip install -e ".[dev]"`):

```powershell
reliable-ai-download-data
reliable-ai-prepare-data --seed 42
reliable-ai-train --seed 42
pytest
```

You can also invoke the scripts as modules with `python -m reliable_ai.ml.download`, `python -m reliable_ai.ml.prepare`, and `python -m reliable_ai.ml.train`.

## Observed run

The verified run used the pinned CSV above and seed 42:

- Source rows: 26,872; invalid rows removed: 0; normalized duplicate instructions removed: 2,598; conflicting duplicate labels among those duplicates: 0.
- Final rows: 24,274 across 27 intents.
- Split sizes: train 16,991; validation 3,641; test 3,642.
- Validation selected: TF-IDF/logistic regression (validation macro F1 0.9903; dummy macro F1 0.0029).
- Held-out test comparison:

| Model | Accuracy | Macro F1 | Weighted F1 |
| --- | ---: | ---: | ---: |
| Most-frequent DummyClassifier | 0.0412 | 0.0029 | 0.0033 |
| TF-IDF + Logistic Regression | 0.9912 | 0.9903 | 0.9912 |

The saved joblib artifact was loaded successfully and predicted an intent for a held-out example. Per-intent metrics and the full confusion matrix are in the ignored local `models/metadata.json`; they are not committed. These scores describe this generated dataset and split, not expected production performance.

## Confidence diagnostic

From the editable backend environment run `python -m reliable_ai.ml.calibration` after training.
On the existing 3,642-row held-out test split the saved pipeline had 99.12% accuracy,
87.47% mean top probability, 0.1166 top-label expected calibration error (ten equal-width
bins, weighted by count), and 0.03565 binary Brier score for top-label correctness.
At 0.65, 3,311 accepted rows had 99.94% accuracy and 331 flagged rows had 90.94%.

“Where is my order?” activated seven mostly generic unigram/bigram features, including
“my order” and “where is”. Tracking led delivery period by only 11.70% to 10.02%.
This suggests weak evidence for ranking the 27 classes despite a correct top label.
Only ten test rows fell in the 10–20% bin and six were correct. The aggregate model
is underconfident here, but this bin is too small to set a new operating point.
Keep 0.65 and the fallback flag. Fit any future calibration on separate validation
predictions and reserve fresh data for evaluation. These figures describe synthetic data.
