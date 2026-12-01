# Inference API

Phase 3 exposes the Phase 2 intent classifier through FastAPI. The API loads the serialized scikit-learn Pipeline and its metadata once during application lifespan; it never retrains during startup or on a request.

## Ensure the model exists

From `backend/` with `.venv` active, prepare or regenerate the ignored local model artifacts if necessary:

```powershell
reliable-ai-download-data
reliable-ai-prepare-data --seed 42
reliable-ai-train --seed 42
```

The default paths are `models/intent_classifier.joblib` and `models/metadata.json` at the repository root. Override them with `RELIABLEAI_MODEL_PATH` and `RELIABLEAI_MODEL_METADATA_PATH`. Model and dataset artifacts are ignored by Git.

## Start the API

```powershell
cd backend
uvicorn reliable_ai.main:app --reload --env-file ../.env
```

The API defaults to `http://127.0.0.1:8000`. Interactive OpenAPI/Swagger UI is available at `/docs`; the machine-readable schema is `/openapi.json`. Uvicorn reads optional settings from the repository `.env` using `--env-file ../.env`; copy `.env.example` first if using this option.

## `POST /api/v1/predict`

Request:

```json
{
  "text": "I nerd to check the ETA of the purchase {{Order Number}}"
}
```

Response shape:

```json
{
  "predicted_intent": "track_order",
  "confidence": 0.9480418068337295,
  "confidence_threshold": 0.65,
  "requires_fallback": false,
  "model_version": "34e4cfa7f2616199"
}
```

The example values are from the locally verified model artifact; confidence and model version can change when the artifact changes. `confidence` is the `predict_proba` value for the model's predicted class. `model_version` is the metadata version if present, otherwise the first 16 hex characters of the artifact SHA-256.

`RELIABLEAI_CONFIDENCE_THRESHOLD` configures the threshold from 0 through 1. It defaults to `0.65`. If confidence is lower, `requires_fallback` becomes true while `predicted_intent` remains the model's prediction. The API does not choose a substitute intent. Consumers should treat `requires_fallback` as an uncertainty signal.

`text` is trimmed at the edges, then whitespace-only strings are rejected. Maximum accepted length is 2,000 characters. Invalid JSON fields, empty messages, and overlong messages return HTTP 422. Validation responses omit submitted values, and the API handler does not log message text.

## Health and availability

- `GET /health` returns HTTP 200 with `{"status":"ok"}` while the process can serve requests.
- `GET /ready` returns HTTP 200 with `{"status":"ready","ready":true}` after the model and metadata pass startup validation. If either artifact is missing or incompatible, it returns HTTP 503 with `{"status":"not_ready","ready":false}`.
- `POST /api/v1/predict` returns HTTP 503 with `{"detail":"Intent prediction model is unavailable"}` while the model is unavailable. Internal paths and loader errors are not returned to clients.
