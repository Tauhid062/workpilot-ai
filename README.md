<div align="center">

# WorkPilot AI

**Run client projects without the spreadsheet chase.**

Projects, tasks, clients, invoices, workflow automation and an AI planner in one workspace for freelancers, agencies and software teams.

[![CI](https://github.com/Tauhid062/workpilot-ai/actions/workflows/ci.yml/badge.svg)](https://github.com/Tauhid062/workpilot-ai/actions/workflows/ci.yml)
![License: MIT](https://img.shields.io/badge/License-MIT-635bff.svg)
![Python](https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white)
![Django](https://img.shields.io/badge/Django-5.2-092E20?logo=django&logoColor=white)
![React](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)
![TypeScript](https://img.shields.io/badge/TypeScript-7-3178C6?logo=typescript&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)
![Redis](https://img.shields.io/badge/Redis-7-DC382D?logo=redis&logoColor=white)

[Deploy Live Demo](https://dashboard.render.com/blueprint/new?repo=https://github.com/Tauhid062/workpilot-ai) · [Deployment Guide](docs/deployment.md) · [Phase Reports](docs/)

</div>

![WorkPilot AI landing page](docs/screenshots/landing.jpg)

## Live Demo

The whole stack deploys to Render's free tier from [`render.yaml`](render.yaml): one Docker web service (nginx + React SPA + Django/uvicorn), Render Postgres 16 and Render Key Value (Redis). No secrets need to be entered — Render generates the Django secret key and the demo data seeds itself on boot.

[**Deploy the live demo on Render →**](https://dashboard.render.com/blueprint/new?repo=https://github.com/Tauhid062/workpilot-ai)

1. Sign in at [dashboard.render.com](https://dashboard.render.com) (GitHub sign-in, no credit card needed).
2. Open the Blueprint link above, confirm the repo `Tauhid062/workpilot-ai` and click **Apply**.
3. After the first build (about 5 minutes) Render shows the app URL. Swap it in for the links below:
   - App: `https://<your-service>.onrender.com`
   - Swagger API docs: `https://<your-service>.onrender.com/api/docs/`
   - Health check: `https://<your-service>.onrender.com/api/v1/health/`

The first request after 15 minutes of inactivity wakes the service (about a minute). Demo accounts are created automatically on boot with the password `WorkPilot!Demo1`:

| Role | Email |
| --- | --- |
| Company owner | `owner@demo.workpilot.dev` |
| Project manager | `pm.rahim@demo.workpilot.dev` |
| Developer | `dev.nadia@demo.workpilot.dev` |
| Client (portal) | `client.greenleaf@demo.workpilot.dev` |
| Freelancer | `freelancer@demo.workpilot.dev` |
| Super admin | `admin@demo.workpilot.dev` |

All addresses end in `@demo.workpilot.dev`. On the free demo host: AI features run in a clearly labelled **Demo mode** (no Anthropic key), payments use **simulated test mode** (no money moves), emails print to the server log, and Celery tasks run inline so scheduled background ticks do not fire. Free Render Postgres databases expire 30 days after creation — re-apply the Blueprint to recreate the demo.

## Screenshots

| Role-aware dashboard | Project board |
| --- | --- |
| ![Dashboard](docs/screenshots/dashboard.jpg) | ![Project board](docs/screenshots/project-board.jpg) |

## Features

- **Accounts, workspaces & RBAC** — custom user model, email verification, password reset, onboarding wizard, organizations, invitations, database-driven roles and permissions, audit log, platform admin area.
- **Projects & tasks** — list, Kanban with drag and drop, timeline, calendar and milestone views; subtasks, comments, attachments, activity history, team workload and skills; role-aware dashboards built from live data.
- **Client portal** — clients see only projects linked to their client account; budgets, internal comments and internal history are stripped on the server.
- **AI assistant** — requirement analyzer, project planner, communication drafts and a permission-aware business assistant. An `AIProvider` interface wraps Anthropic Claude; without a key the app runs in a labelled demo mode. AI output is schema-validated and writes only after human confirmation.
- **Workflow automation** — visual React Flow builder saved as JSON, validated against a fixed node registry (no user code runs), with conditions, retries, idempotency keys, dry runs, step logs and an approval gate for sensitive actions.
- **Business operations** — proposals and invoices with PDF export, simulated/Stripe payments, bugs & QA, analytics with CSV/PDF export, subscriptions, plan limits and AI usage tracking.
- **Realtime & integrations** — websocket notifications with one-use tickets, daily reminders, GitHub OAuth + webhooks, email (SMTP/Gmail), private ICS calendar feeds and project messages.
- **Production hardening** — strict nginx CSP and security headers, `manage.py check --deploy` checks, rate-limited auth endpoints, encrypted integration tokens, signed webhooks, tenant-scoped querysets and query-budget tests.

## Architecture

A modular monolith: one Django project, one React SPA, shared PostgreSQL and Redis.

```
Browser ──▶ React SPA (Vite, TypeScript)
                │  /api/v1/*  (JWT access in memory, refresh in httpOnly cookie)
                ▼
        Django + DRF (ASGI via uvicorn)
          views → services → models
          RBAC · organization isolation · Channels
                │
        ┌───────┼────────────┬──────────────────┐
        ▼       ▼            ▼                  ▼
   PostgreSQL  Redis    Celery worker/beat   AI provider layer
   (data)     (cache,   (emails, workflows,  Anthropic (primary)
               broker,   reminders)           Demo (no key)
               channels)
```

Key decisions:

- **Modular monolith** — each business area is a Django app under `backend/apps/`; apps talk through service functions, not each other's views.
- **Tenant isolation** — every business row carries `organization_id`; the active workspace comes from `X-Organization-ID` and is verified against an active membership on every request. Cross-workspace access returns 404.
- **Thin views, service layer** — business rules live in `services.py` so REST views, Celery tasks, the workflow engine and AI tools reuse the same code.
- **Auth** — SimpleJWT: short-lived access token kept in memory by the SPA; refresh token in an httpOnly, `SameSite=Strict` cookie scoped to `/api/v1/auth/`, rotated and blacklisted on logout/password change.
- **AI behind an interface** — `AnthropicProvider` and `DemoProvider`; all AI output is validated against JSON schemas.
- **Workflows as JSON graphs** — saved by React Flow, validated server-side, executed by Celery with idempotency, retries, logs and approvals.

## Tech Stack

| Layer | Tools |
| --- | --- |
| Frontend | React 19, TypeScript, Vite, Tailwind CSS v4, shadcn-style components on Radix, Lucide, React Router, TanStack Query, Zustand, React Hook Form, Zod, Recharts, Framer Motion, React Flow |
| Backend | Django 5.2, Django REST Framework, SimpleJWT, drf-spectacular, Channels, Celery |
| Data | PostgreSQL 16, Redis 7 |
| AI | Anthropic SDK behind a provider interface, with a labelled demo mode when no key is set |
| Tests | Pytest, Vitest, React Testing Library, Playwright |
| Deployment | Docker Compose (dev & prod), nginx, uvicorn, Render Blueprint |

## Run Locally

### Option A — Docker (recommended)

```bash
cp .env.example .env          # local defaults; set DJANGO_SECRET_KEY to a random value
docker compose up --build
docker compose exec backend python manage.py seed_demo   # optional demo data
```

- App: <http://localhost:5173>
- API docs (Swagger): <http://localhost:8000/api/docs/>
- Emails are printed in the worker logs: `docker compose logs -f worker`
- `beat` runs workflow ticks and reminders every minute/hour.

### Option B — without Docker

You need Python 3.12+, Node 20+, PostgreSQL 16 and Redis 7 running locally.

```bash
cp .env.example .env

# Backend
python -m venv .venv && source .venv/bin/activate
pip install -r backend/requirements/dev.txt
cd backend
python manage.py migrate
python manage.py seed_demo           # optional
python manage.py runserver           # http://localhost:8000
celery -A config worker -l info      # second terminal (or set CELERY_TASK_ALWAYS_EAGER=true)
celery -A config beat -l info        # optional: scheduled and overdue workflow triggers

# Frontend (third terminal)
cd frontend
npm install
npm run dev                          # http://localhost:5173, proxies /api to :8000
```

## Deploy

### Render (one-click Blueprint)

[`render.yaml`](render.yaml) defines the full demo stack: one Docker web service (`docker/render.Dockerfile` bundles the built SPA behind nginx with Django/uvicorn on one origin), a free Postgres 16 database and a free Key Value (Redis) instance.

[**Deploy the live demo on Render →**](https://dashboard.render.com/blueprint/new?repo=https://github.com/Tauhid062/workpilot-ai)

Or in the Render dashboard: **New → Blueprint → connect `Tauhid062/workpilot-ai` → Apply**. No secrets need to be entered; Django's secret key is generated by Render, and the demo data seeds itself on boot (`SEED_DEMO=true`). The `PORT` Render injects is honoured by nginx, and `RENDER_EXTERNAL_URL` / `RENDER_EXTERNAL_HOSTNAME` automatically populate `ALLOWED_HOSTS` and the public origins in `backend/config/settings.py`.

### Production with Docker Compose

`docker-compose.prod.yml` builds the production images (nginx serving the built app with security headers, uvicorn, Celery worker and beat, Postgres, Redis) and runs migrations before the app starts:

```bash
cp .env.prod.example .env.prod   # fill in every value, never commit it
docker compose -f docker-compose.prod.yml --env-file .env.prod up -d --build
docker compose -f docker-compose.prod.yml --env-file .env.prod exec backend python manage.py check --deploy
```

Put TLS in front of it. [docs/deployment.md](docs/deployment.md) covers TLS, every setting, the first users, HSTS, webhooks, backups and upgrades.

## Configuration

Every secret and environment-specific value comes from `.env` (see [`.env.example`](.env.example)); nothing real is hardcoded. On Render, `RENDER_EXTERNAL_URL` / `RENDER_EXTERNAL_HOSTNAME` automatically populate the allowed hosts and public origins.

**AI** — AI features work without a key in **demo mode**. To use Claude:

```bash
ANTHROPIC_API_KEY=your-key-here
AI_MODEL=claude-opus-5-5
AI_EFFORT=medium
```

**Payments** — `PAYMENTS_MODE=simulated` (default when `DEBUG` is on) records labelled test payments; `stripe` enables real Stripe Checkout; `off` hides online payment. Card details never reach WorkPilot.

**Integrations** — everything is optional and off until configured in `.env`. The Integrations page (`/app/integrations`, owners/admins) shows what is set up. Setup steps for GitHub, Stripe, email/Gmail, calendar feeds and messages are in the sections below.

## Demo Data

`python manage.py seed_demo` creates the company workspace **Northwind Digital** and a freelancer workspace with clients (Greenleaf, MediSync, Orbit Labs), projects, milestones, tasks, subtasks, comments, history, a client request, invoices, workflows and AI records. It refuses to run when `DEBUG` is off unless `--force` is given. Run `seed_demo --reset` to rebuild.

| Role | Email |
| --- | --- |
| Super admin | `admin@demo.workpilot.dev` |
| Company owner | `owner@demo.workpilot.dev` |
| Project managers | `pm.rahim@demo.workpilot.dev`, `pm.sofia@demo.workpilot.dev` |
| Developers | `dev.nadia@demo.workpilot.dev`, `dev.marco@demo.workpilot.dev`, `dev.kenji@demo.workpilot.dev`, `dev.leah@demo.workpilot.dev` |
| Clients | `client.greenleaf@demo.workpilot.dev`, `client.medisync@demo.workpilot.dev`, `client.orbit@demo.workpilot.dev` |
| Freelancer | `freelancer@demo.workpilot.dev` |

Password for every demo account: `WorkPilot!Demo1`.

## Tests

```bash
# Backend (needs PostgreSQL and Redis)
cd backend && python -m pytest

# Frontend unit and component tests
cd frontend && npm test

# Type check, lint and production build
cd frontend && npm run typecheck && npm run lint && npm run build

# End-to-end (needs the backend running with demo data, and a Playwright browser)
cd frontend && npx playwright install chromium && npm run e2e
```

The backend suite (229 tests) includes a sweep of every API route (an outsider gets only 404s, an anonymous caller only 401/403 outside public endpoints) and query budgets for the main lists, so an N+1 query fails a test. The Playwright suite covers sign-up and onboarding, projects and the client portal, workflows and approvals, invoices, messages and integrations. [`.github/workflows/ci.yml`](.github/workflows/ci.yml) runs backend tests and audits, frontend checks and the browser suite with Postgres and Redis.

## Project Structure

```
backend/
  config/            settings, URLs, ASGI/WSGI, Celery
  apps/core/         base models, RBAC matrix, tenancy, permissions, audit log, admin API, demo seed
  apps/accounts/     custom user, registration, JWT sessions, email verification, password reset, onboarding
  apps/organizations/ workspaces, roles, memberships, invitations, skills and capacity
  apps/clients/      clients, portal users, client requests, client portal API
  apps/projects/     projects, members, milestones, tasks, subtasks, comments, activity, dashboards, workload
  apps/ai_assistant/ provider interface, requirement analyzer, planner, drafts, business assistant, usage
  apps/workflows/    workflow graphs, node registry, engine, approvals, schedules, execution logs
  apps/qa/           bug reports and QA workflows
  apps/finance/      proposals, invoices, payments, PDF generation
  apps/analytics/    dashboards, CSV/PDF reports
  apps/billing/      plans, subscriptions, usage limits, billing history
  apps/integrations/ GitHub, Stripe, email, calendar feeds, encryption
  apps/messaging/    project conversations between team and client portal users
  apps/notifications/ in-app notifications, websocket consumer, reminders
  tests/             API, security sweep, performance and workflow tests
frontend/
  src/components/    ui (design system), app (shared pieces), shell (sidebar, topbar, ⌘K)
  src/features/      API hooks and pages per domain
  src/pages/         route components
  src/store/         auth, workspace and theme state
  e2e/               Playwright tests
docker/              Dockerfiles, nginx config and the Render single-container image
docs/                plan, phase reports, deployment guide and screenshots
render.yaml          Render Blueprint (web service + Postgres + Key Value)
```

## Workflows

Build automations at `/app/workflows`: a trigger, optional conditions and actions, drawn on a React Flow canvas and saved as JSON. The server checks every graph against a fixed list of step types, so no user code ever runs. Sending email to a client and creating a project must sit behind a "Wait for approval" step; approvals are at `/app/workflows/approvals`. "Test workflow" is a dry run that changes nothing. Details in [docs/05-phase-4-report.md](docs/05-phase-4-report.md).

## Integrations

Everything here is optional and off until you add its settings to `.env`. Details in [docs/07-phase-6-report.md](docs/07-phase-6-report.md).

**GitHub** — create an OAuth App with callback `{PUBLIC_API_URL}/api/v1/integrations/github/callback/`, set `GITHUB_CLIENT_ID` and `GITHUB_CLIENT_SECRET`, restart, then connect from Integrations and link repositories to projects. Commits, PRs and issues show on the project Activity tab; a task code like `WEB-12` in a commit/PR links to that task. Tokens are stored encrypted and never sent to the browser. Set `GITHUB_WEBHOOKS=true` when GitHub can reach `PUBLIC_API_URL`, otherwise use "Sync now".

**Stripe** — put a secret key in `STRIPE_SECRET_KEY`, add a webhook endpoint `{PUBLIC_API_URL}/api/v1/integrations/stripe/webhook/` for `checkout.session.completed`, `checkout.session.async_payment_succeeded`, `checkout.session.async_payment_failed` and `checkout.session.expired`, copy the signing secret to `STRIPE_WEBHOOK_SECRET`, set `PAYMENTS_MODE=stripe` and restart. Payments are recorded only from signed webhooks.

**Email (including Gmail)** — set `EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend` and the SMTP settings. For Gmail: `EMAIL_HOST=smtp.gmail.com`, `EMAIL_PORT=587`, `EMAIL_USE_TLS=true`, your address as `EMAIL_HOST_USER`, and a Google App Password as `EMAIL_HOST_PASSWORD`. Approved AI drafts then get "Send email" (owners, admins, project managers), limited to the client's own contacts, with replies going to the sender.

**Calendar** — Settings → Notifications → Calendar feed gives each member a private ICS link. Turning it off or making a new link stops the old one.

**Messages** — `/app/messages` holds project conversations between the team and the client's portal users. Each person sees only conversations on projects they can see.

## Security Notes

- Secrets come from `.env`, which is git-ignored. `.env.example` holds placeholders only.
- The access token lives in memory; the refresh token is httpOnly, `SameSite=Strict`, scoped to `/api/v1/auth/`, rotated on use and blacklisted on logout and password change.
- Every workspace request is checked on the server: active membership + role permission. Requests for another workspace return 404 so its existence isn't revealed.
- Clients only see projects linked to their client account. Budgets, internal comments and internal history are removed; they can't create or edit tasks.
- Developers can change only the status, description, estimate and start date of tasks assigned to them; the server enforces this on every write.
- AI tools run as the signed-in user with their permissions; AI changes happen only after confirmation. `ANTHROPIC_API_KEY` stays on the server.
- Integration tokens are encrypted at rest. GitHub and Stripe webhooks are rejected unless signature checks pass; the GitHub sign-in state is signed and single use.
- Auth endpoints are rate limited; audit log entries never store passwords or tokens.
- With `DEBUG` off, API docs and Django admin are off unless `API_DOCS=true` or `DJANGO_ADMIN=true`; nginx also returns 404 for `/django-admin/`.
- nginx sends a strict Content-Security-Policy, `X-Frame-Options: DENY`, `nosniff`, a referrer policy and a permissions policy. `manage.py check --deploy` adds WorkPilot checks for insecure cookies, simulated payments, console email, http origins and weak keys.
- Outgoing integration requests only go to http(s) addresses, and repository names are validated before use in GitHub API paths.

## Documentation

- [Implementation plan](docs/01-implementation-plan.md)
- Phase reports: [1](docs/02-phase-1-report.md) · [2](docs/03-phase-2-report.md) · [3](docs/04-phase-3-report.md) · [4](docs/05-phase-4-report.md) · [5](docs/06-phase-5-report.md) · [6](docs/07-phase-6-report.md) · [7](docs/08-phase-7-report.md)
- [Deployment guide](docs/deployment.md)

## License

[MIT](LICENSE) © 2026 Md Tauhidul Islam
