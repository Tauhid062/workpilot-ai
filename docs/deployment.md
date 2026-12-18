# Deploying WorkPilot AI

This guide runs the production stack on one Linux server with Docker. The same images work on any container platform.

## What runs

`docker-compose.prod.yml` starts:

| Service | What it does |
|---|---|
| `web` | nginx: serves the built React app, proxies `/api/` and `/ws/` to the backend, adds security headers. The only published port. |
| `migrate` | Runs the database migrations once, then exits. The backend, worker and beat wait for it. |
| `backend` | Django + DRF + Channels under uvicorn (`WEB_CONCURRENCY` workers). |
| `worker` | Celery: emails, workflow runs, AI jobs, notifications. |
| `beat` | Celery beat: the workflow tick every minute (schedules, overdue tasks, approval expiry). |
| `db` | PostgreSQL 16, data in the `pgdata` volume. Not published. |
| `redis` | Redis 7 with append-only file, data in `redisdata`. Not published. |

Uploaded files live in the `media` volume.

## 1. Put TLS in front

nginx in the stack listens on plain http (`HTTP_PORT`, default 80). Terminate HTTPS in front of it: a load balancer, Cloudflare, or Caddy/Traefik/nginx on the host. Example with Caddy on the host and `HTTP_PORT=8080`:

```
app.example.com {
    reverse_proxy 127.0.0.1:8080
}
```

The proxy must pass `X-Forwarded-Proto` (all of the above do), so Django knows the request was https. Keep the stack's port closed to the internet if the proxy runs on the same host.

## 2. Configure

```bash
cp .env.prod.example .env.prod
chmod 600 .env.prod
```

Fill in every value. `.env.prod` is git-ignored and never baked into an image (`.dockerignore` excludes `.env.*`).

- `FRONTEND_URL`, `PUBLIC_API_URL`: your https address. The API is served from the same address under `/api/`.
- `ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS`, `CSRF_TRUSTED_ORIGINS`: the same host.
- `DJANGO_SECRET_KEY`, `POSTGRES_PASSWORD`: new random values (`python -c "import secrets; print(secrets.token_urlsafe(50))"`).
- `INTEGRATIONS_ENCRYPTION_KEY`: a Fernet key, kept separate from the secret key so you can rotate one without losing the other.
- `SECURE_COOKIES=true`. Leave `SECURE_SSL_REDIRECT=false` if your proxy already redirects http to https.
- Email: SMTP settings. Without them sign-up verification and password reset mails are not delivered.
- `PAYMENTS_MODE`: `off` or `stripe` in production. `simulated` records labelled test payments and is meant for demos.
- `ANTHROPIC_API_KEY`: optional. Without it the AI features run in a labelled demo mode.
- `API_DOCS=false` and `DJANGO_ADMIN` unset keep `/api/docs/`, `/api/schema/` and Django's admin switched off. nginx also returns 404 for `/django-admin/`.

## 3. Start

```bash
docker compose -f docker-compose.prod.yml --env-file .env.prod up -d --build
docker compose -f docker-compose.prod.yml --env-file .env.prod ps
```

Check the deployment settings; fix every warning that applies to you:

```bash
docker compose -f docker-compose.prod.yml --env-file .env.prod exec backend python manage.py check --deploy
```

Besides Django's own checks it reports WorkPilot ones: cookies without `Secure` (W001), simulated payments (W002), console email (W003), http origins (W004, W005), a missing integrations key (W006) and a short secret key (E001). These Django warnings are expected unless you choose otherwise: W005 (HSTS for subdomains), W021 (HSTS preload), and W008 when your proxy does the http to https redirect and `SECURE_SSL_REDIRECT` stays off.

Health: `curl https://app.example.com/api/v1/health/` returns `{"status": "ok", "database": true}`, or 503 when the database is unreachable.

## 4. First users

Open the site and register. The first person to register creates their workspace and is its owner; they invite everyone else from Settings → Team. A platform super admin (the `/app/admin` overview across all workspaces) is created on the server:

```bash
docker compose -f docker-compose.prod.yml --env-file .env.prod exec backend python manage.py createsuperuser
```

Don't run `seed_demo` on a production database. It refuses to run with `DEBUG` off unless forced.

## 5. HSTS

`SECURE_HSTS_SECONDS=300` to start. Once every page and the API work over https, raise it to `31536000`. Browsers remember HSTS, so a mistake is hard to undo; set `SECURE_HSTS_INCLUDE_SUBDOMAINS=true` only if every subdomain serves https.

## 6. Integrations

Same steps as in the README, with your public address:

- GitHub OAuth callback: `https://app.example.com/api/v1/integrations/github/callback/`
- GitHub webhooks (when `GITHUB_WEBHOOKS=true`): created per repository, pointing at `/api/v1/integrations/github/webhook/`
- Stripe webhook endpoint: `https://app.example.com/api/v1/integrations/stripe/webhook/`, with the four `checkout.session.*` events listed in the README

## 7. Backups

Database, every night, kept off the server:

```bash
docker compose -f docker-compose.prod.yml --env-file .env.prod exec -T db \
  pg_dump -U workpilot -Fc workpilot > backup-$(date +%F).dump
```

Uploaded files:

```bash
docker run --rm -v workpilot-ai_media:/media -v "$PWD":/out alpine tar czf /out/media-$(date +%F).tgz -C /media .
```

(The volume name is `<project>_media`; `docker volume ls` shows it.) Back up `.env.prod` separately and securely: without `INTEGRATIONS_ENCRYPTION_KEY` the stored integration tokens can't be read, and users would have to reconnect.

Restore: `pg_restore -U workpilot -d workpilot --clean --if-exists < backup.dump` inside the `db` container, then untar the media archive into the volume.

## 8. Upgrades

```bash
git pull
docker compose -f docker-compose.prod.yml --env-file .env.prod up -d --build
```

`migrate` runs before the new backend starts. Take a database backup first. To roll back, check out the previous version and run the same command; migrations that removed data can't be reversed, so restore the backup in that case.

## 9. Logs and scaling

- `docker compose -f docker-compose.prod.yml --env-file .env.prod logs -f backend worker`
- `LOG_LEVEL` sets verbosity. Logs go to stdout for your log collector.
- `WEB_CONCURRENCY` (uvicorn workers) and `CELERY_CONCURRENCY` scale with CPU cores. For websockets across several backend containers, they already share Redis as the Channels layer.
