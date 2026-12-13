# Build the installable API and its pinned Phase 2 model artifact. The dataset
# download and training happen at image build time, never when the API starts.
FROM python:3.12-slim-bookworm AS model-builder

ENV PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1 \
    PATH="/opt/venv/bin:$PATH"
WORKDIR /build

RUN python -m venv /opt/venv
COPY backend/pyproject.toml backend/requirements.lock ./
COPY backend/src ./src
RUN pip install -c requirements.lock .

RUN mkdir -p /tmp/reliableai/data/raw /tmp/reliableai/data/processed /tmp/reliableai/models \
    && reliable-ai-download-data --output /tmp/reliableai/data/raw/Bitext_Sample_Customer_Support_Training_Dataset_27K_responses-v11.csv \
    && reliable-ai-prepare-data \
        --input /tmp/reliableai/data/raw/Bitext_Sample_Customer_Support_Training_Dataset_27K_responses-v11.csv \
        --output-dir /tmp/reliableai/data/processed \
        --seed 42 \
    && reliable-ai-train \
        --data-dir /tmp/reliableai/data/processed \
        --output-dir /tmp/reliableai/models \
        --seed 42

ARG WITH_POSTGRES=false
RUN if [ "$WITH_POSTGRES" = true ]; then pip install -c requirements.lock ".[postgres]"; fi

FROM python:3.12-slim-bookworm AS runtime

ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    API_PORT=8000 \
    RELIABLEAI_MODEL_PATH=/app/models/intent_classifier.joblib \
    RELIABLEAI_MODEL_METADATA_PATH=/app/models/metadata.json \
    RELIABLEAI_DATABASE_PATH=/var/lib/reliableai/reliable_ai_demo.sqlite3

WORKDIR /app
RUN useradd --create-home --uid 10001 --shell /usr/sbin/nologin reliableai \
    && mkdir -p /app/models /var/lib/reliableai \
    && chown -R reliableai:reliableai /var/lib/reliableai
COPY --from=model-builder /opt/venv /opt/venv
COPY --from=model-builder /tmp/reliableai/models/ /app/models/
COPY backend/docker-entrypoint.sh /app/docker-entrypoint.sh

USER reliableai
EXPOSE 8000
VOLUME ["/var/lib/reliableai"]
HEALTHCHECK --interval=20s --timeout=5s --start-period=90s --retries=5 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/ready', timeout=3)" || exit 1

ENTRYPOINT ["sh", "/app/docker-entrypoint.sh"]
