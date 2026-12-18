# Single-container image for Render's free web service (or any $PORT-based host).
# Multi-stage: builds the React SPA, then bundles nginx + Django/uvicorn together
# so the app stays on one origin (refresh cookie SameSite=Strict, /api, /ws).
# For the full production stack (worker, beat, managed db/redis) use
# docker-compose.prod.yml instead.

FROM node:22-alpine AS frontend-build
WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.13-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends nginx gettext-base \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY backend/requirements/ requirements/
RUN pip install -r requirements/base.txt

COPY backend/ .
COPY --from=frontend-build /frontend/dist /usr/share/nginx/html

COPY docker/render-nginx.conf.template /etc/nginx/render.conf.template
COPY docker/security-headers.conf /etc/nginx/snippets/security-headers.conf
COPY docker/render-entrypoint.sh /usr/local/bin/render-entrypoint.sh

RUN chmod +x /usr/local/bin/render-entrypoint.sh \
    && useradd --create-home --uid 1000 app \
    && mkdir -p /app/media \
    && chown -R app:app /app

USER app

EXPOSE 10000

HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
    CMD python -c "import os,urllib.request,sys; port=os.environ.get('PORT','10000'); sys.exit(0 if urllib.request.urlopen(f'http://127.0.0.1:{port}/api/v1/health/').status == 200 else 1)"

CMD ["/usr/local/bin/render-entrypoint.sh"]
