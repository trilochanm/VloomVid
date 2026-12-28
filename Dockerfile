# TRELON backend image: used by the API, the video worker and the migration job.
FROM python:3.11-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# ffmpeg: mock/audio composition; libasound2 + libssl: Azure Speech SDK runtime.
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg libasound2 libssl3 ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements-prod.txt .
RUN pip install -r requirements-prod.txt

COPY alembic.ini ./
COPY alembic ./alembic
COPY backend ./backend
COPY scripts ./scripts

RUN useradd --create-home --uid 10001 trelon \
    && mkdir -p /data/outputs \
    && chown -R trelon:trelon /data

USER trelon

ENV OUTPUT_DIR=/data/outputs

EXPOSE 8000

# Only Caddy (inside the private Docker network) can reach this port, so
# trusting its X-Forwarded-* headers is safe.
CMD ["uvicorn", "backend.api.app:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
