#!/usr/bin/env bash
# Entrypoint for the single-container Render deployment.
# Runs migrations, seeds the demo workspace when SEED_DEMO=true, then starts
# nginx (public port $PORT) and uvicorn (127.0.0.1:8000) in one container.
set -euo pipefail

PORT="${PORT:-10000}"
export PORT

cd /app

echo "==> Applying database migrations"
python manage.py migrate --noinput

if [ "${SEED_DEMO:-false}" = "true" ]; then
    echo "==> Seeding demo data (idempotent)"
    python manage.py seed_demo --force || echo "seed_demo failed; continuing with existing data"
fi

envsubst '${PORT}' < /etc/nginx/render.conf.template > /tmp/nginx.conf

echo "==> Starting nginx on port ${PORT} and uvicorn on 127.0.0.1:8000"
nginx -c /tmp/nginx.conf -g 'daemon off;' &
NGINX_PID=$!
uvicorn config.asgi:application \
    --host 127.0.0.1 \
    --port 8000 \
    --workers 1 \
    --proxy-headers \
    --forwarded-allow-ips='*' &
UVICORN_PID=$!

shutdown() {
    kill -TERM "$NGINX_PID" "$UVICORN_PID" 2>/dev/null || true
    wait "$NGINX_PID" "$UVICORN_PID" 2>/dev/null || true
}
trap shutdown TERM INT

set +e
wait -n "$NGINX_PID" "$UVICORN_PID"
STATUS=$?
set -e
shutdown
exit "$STATUS"
