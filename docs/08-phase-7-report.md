# Phase 7 report: quality and deployment

Phase 7 closes the plan. It adds a security review with fixes, a performance pass, a wider browser test suite with CI, and a production stack with a deployment guide.

## Security review

| Check | Result |
|---|---|
| `npm audit` (all and production) | 0 vulnerabilities |
| `pip-audit -r requirements/base.txt` | no known vulnerabilities |
| `bandit -r apps config` | 1 medium issue found and fixed; 0 medium or high left |
| `manage.py check --deploy` (production settings) | only the expected HSTS choices left (see the deployment guide) |
| Route sweep test | every API route checked as an outsider and as an anonymous caller |

Fixes and additions:

- **Outgoing requests**: `integrations/http.py` refuses any address that isn't http or https before calling `urlopen` (bandit B310), so a stored URL can't read local files.
- **Repository names** are validated as `owner/name` with safe characters, and `.` or `..` segments are refused, before they go into a GitHub API path.
- **Route sweep** (`tests/test_security_sweep.py`): walks every `api/v1` route. Someone from another workspace gets only 404 or 405 for GET, POST, PATCH and DELETE on every workspace route. An anonymous caller gets 401, 403 or 405 everywhere except the public list (health, sign-in and sign-up flows, invite preview, signed webhooks, OAuth callback, the tokenised calendar feed, public plans).
- **Production settings**: HSTS for subdomains and the https redirect are settings (off by default), with the health check exempt from the redirect. The API docs and Django's admin are off when `DEBUG` is off unless `API_DOCS=true` or `DJANGO_ADMIN=true`; nginx also answers 404 for `/django-admin/`.
- **Deploy checks** (`apps/core/checks.py`), shown by `manage.py check --deploy`: insecure cookies (W001), simulated payments (W002), console email (W003), http origins (W004, W005), no separate integrations key (W006), short secret key (E001).
- **Security headers** from nginx on every response: a strict Content-Security-Policy (`script-src 'self'`, no inline scripts; the theme script moved to `/theme-init.js` for this), `X-Frame-Options: DENY`, `nosniff`, a referrer policy, a permissions policy and `Cross-Origin-Opener-Policy`. `server_tokens off`, 10 MB request limit.

## Performance pass

- Query counts measured on the demo data for every main list. All lists cost 2 to 5 queries whatever the number of rows.
- **Fixed**: the message thread list ran one query per thread for its last message. It now gets the last message in the same query (`with_last_message`).
- `tests/test_performance.py` keeps it that way: 24 endpoints each stay within 12 queries (the analytics dashboard, a fixed set of aggregate figures, within 45), and three tests check that the task list, the thread list and the dashboard don't cost more as rows are added.
- **Frontend**: libraries are split into three cacheable chunks (React, data, UI), so a deploy re-downloads only app code. The entry chunk is 33 KB gzipped; charts and the workflow builder load only on the pages that use them. Built assets are cached for a year (their names carry a hash); `index.html` is never cached.

## Browser tests and CI

- Playwright specs, 15 tests in 6 files: sign-up and onboarding, session refresh, projects in every view, the client portal, workflows and approvals (from earlier phases), and new specs for invoices (open, draft, client isolation), messages (team and client in one conversation, another client sees nothing) and integrations (honest setup state, developers have no access).
- `.github/workflows/ci.yml`: backend job (ruff, checks, migrations, schema, pytest, pip-audit) with Postgres and Redis, frontend job (type checks, lint, unit tests, build, npm audit), and an e2e job that seeds demo data, starts the backend and runs Playwright. It is a file in the repo; nothing was pushed.

## Production stack

- `docker-compose.prod.yml`: nginx (built app, `/api/` and `/ws/` proxy, headers) as the only published port; uvicorn with `WEB_CONCURRENCY` workers and proxy headers; Celery worker and beat; Postgres and Redis on private volumes; a one-off `migrate` service the app waits for; a `media` volume for uploads.
- `.env.prod.example` with placeholders only. `.env.prod` is git-ignored and excluded from images.
- [deployment.md](deployment.md): TLS in front, every setting, first users and super admin, HSTS ramp, webhook addresses, backups and restore, upgrades and rollback, logs and scaling.

## Verification

| Check | Result |
|---|---|
| Backend `pytest` | 229 passed |
| `makemigrations --check`, `spectacular --fail-on-warn`, `ruff`, `manage.py check` | clean |
| Frontend `tsc` (app and node configs), `oxlint` (2 old warnings), `vitest` | 68 passed |
| `npm run build` | OK, no chunk-size warning |
| Production images built and the prod stack started | migrate exited 0; backend, web, db, redis healthy; worker and beat running |
| Through nginx | `/` 200 with all headers, SPA routes 200, `/api/v1/health/` ok, `/django-admin/`, `/api/docs/`, `/api/schema/` 404, unknown host 400, sign-in 200 with a `Secure; HttpOnly; SameSite=Strict` refresh cookie, websocket 101 with a ticket and 403 without |
| `check --deploy` inside the container | only HSTS subdomain/preload, the https redirect left to the proxy, and the separate-key reminder |

Not run here:

- **Playwright**: browser downloads are blocked in this environment, so the e2e suite was written and type-checked (`playwright test --list` shows all 15) but not run. The CI workflow runs it.
- **AI** was tested in demo mode only (no Anthropic key). **GitHub and Stripe** are tested with mocked responses; no real account was connected.
