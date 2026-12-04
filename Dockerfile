# JKU Hub for a server (Coolify or plain Docker). Setup: docs/deploy.md.
#
# Needs at run time: a volume at /data and the key file at $JKU_HUB_MASTER_KEY_FILE (never an
# environment variable), plus JKU_HUB_ALLOWED_HOSTS='["your.domain"]'. Listens on 8321.

FROM node:22-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# Ships Chromium for the background JKU login. Keep the tag equal to the playwright version below.
FROM mcr.microsoft.com/playwright/python:v1.65.2-noble
WORKDIR /app
COPY pyproject.toml README.md ./
COPY backend/ backend/
COPY tools/ tools/
RUN pip install --no-cache-dir . "playwright==1.65.2"
COPY --from=web /web/build frontend/build

ENV PYTHONUNBUFFERED=1 \
    TZ=Europe/Vienna \
    JKU_HUB_HOST=0.0.0.0 \
    JKU_HUB_PORT=8321 \
    JKU_HUB_DATA_DIR=/data \
    JKU_HUB_FILES_DIR=/data/Uni \
    JKU_HUB_FRONTEND_DIR=/app/frontend/build \
    JKU_HUB_MASTER_KEY_FILE=/run/secrets/jku_hub_master_key \
    JKU_HUB_HEADLESS=true \
    JKU_HUB_SECURE_COOKIE=true

# /data belongs to the app user, so a new volume mounted there does too
RUN mkdir -p /data && chown pwuser:pwuser /data
USER pwuser
EXPOSE 8321
HEALTHCHECK --interval=60s --timeout=10s --start-period=30s --retries=3 \
    CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8321/api/health', timeout=5)"]
CMD ["jku-hub", "serve"]
