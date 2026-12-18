# WorkPilot AI backend: Django + DRF, served by uvicorn (ASGI, ready for Channels).
FROM python:3.13-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY backend/requirements/ requirements/
ARG REQUIREMENTS=base.txt
RUN pip install -r requirements/${REQUIREMENTS}

COPY backend/ .

# media/ holds uploaded bug screenshots; production mounts a volume there.
RUN useradd --create-home --uid 1000 app && mkdir -p /app/media && chown -R app /app
USER app

EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=3s --start-period=20s \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://localhost:8000/api/v1/health/').status == 200 else 1)"

# WEB_CONCURRENCY sets the number of worker processes (2 by default).
CMD ["sh", "-c", "exec uvicorn config.asgi:application --host 0.0.0.0 --port 8000 --workers ${WEB_CONCURRENCY:-2} --proxy-headers --forwarded-allow-ips='*'"]
