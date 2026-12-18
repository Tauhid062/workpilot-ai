# Phase 5 report — Business operations

Date: 2026-12-18

## What works

**Bugs and QA** (`/app/bugs`, Module 9)
- Report a bug against a project with steps to reproduce, expected and actual result, environment, severity and priority, plus screenshots (the server checks they are real images and limits their size and number).
- Bugs move through Open, Assigned, In progress, Fixed, Retesting, Closed and Reopened. The server only allows the moves that make sense from the current status, and the page shows only those. A note can be saved as the resolution.
- "Improve with AI" in the report form suggests a clearer write-up, a severity with its reason, what's missing and test cases, and lists bugs that look the same. Nothing is saved until you press Report bug. "QA summary" writes a short read on one project's bugs from the stored numbers. Both are labelled Demo mode when no API key is set.
- Each bug keeps its own history and can hold up to 10 test cases (title, steps, expected result). The reporter hears when it is fixed or closed, and the assignee when it is reopened. Filters: search, status, severity, priority, project, assignee, "open" and "mine".

**Proposals** (`/app/proposals`, Module 10)
- Draft a proposal with AI from a brief and budget, or start blank. The AI draft has scope, deliverables, a timeline, pricing rows and terms, and it stays a draft until someone sends it. Without an API key the draft is made in the labelled demo mode.
- Edit, send, withdraw, delete drafts and download a PDF. A proposal past its "valid until" date expires.
- Clients accept or decline sent proposals in their portal, with an optional note. Only the client can decide; team members get a 403.
- An accepted proposal can become an invoice draft in one click.

**Invoices and payments** (`/app/invoices`, Module 11)
- Line items, discount (percent or amount), tax, currency, issue and due dates. Totals are worked out on the server.
- Send, cancel, delete drafts, download a PDF. Invoices past their due date become overdue.
- Record manual payments (bank transfer, cash, cheque, mobile money, other). Partly paid and paid states follow the real payments.
- **Test-mode payments.** With `PAYMENTS_MODE=simulated` a "Pay (test mode)" button records a simulated payment. It is labelled "Test payment, no money moved" everywhere, it is left out of revenue in analytics, and no card is ever asked for or stored. With `PAYMENTS_MODE=off` the button is gone. No real payment provider is connected yet (Phase 6).
- Totals are kept per currency and never added across currencies.

**Client portal**
- Clients see their own invoices and proposals, with links on the portal home for proposals waiting on them and invoices with money owed. They never see another client's records (the server filters by client account).

**Notifications** (Module 13)
- In-app notifications arrive live over a websocket (`/ws/notifications/`). The browser first asks for a one-use ticket that lasts 30 seconds, so the access token never goes into a URL. Origins are checked against `ALLOWED_HOSTS`. If the socket drops, the bell still refreshes on its own.
- Email notifications for the kinds a person has switched on.
- Preferences per kind, in the app and by email, at `/app/settings/notifications`.
- Daily reminders (tasks due tomorrow, invoices due soon, overdue invoices) run from the `daily-reminders` beat task. Each reminder is sent once.

**Analytics** (`/app/analytics`, Module 12)
- Built only from stored data, for a date range: money received, owed and overdue (per currency), invoiced per month, task and project counts, bugs by severity, team workload and client totals.
- Test-mode payments are shown apart and never counted as money received.
- CSV export (summary, monthly, workload or clients) and a PDF report. Exports need a paid plan.

**Plans and limits** (`/app/billing`, Module 14)

| Plan | Price | Members | Projects | Active workflows | AI tokens a month |
| --- | --- | --- | --- | --- | --- |
| Free | $0 | 3 | 3 | 1 | 50,000 |
| Freelancer | $12 | 2 | 15 | 5 | 300,000 |
| Professional | $29 | 10 | 50 | 20 | 1,000,000 |
| Agency | $79 | 50 | Unlimited | 100 | 5,000,000 |
| Enterprise | Custom | Unlimited | Unlimited | Unlimited | Unlimited |

- Limits are checked on the server before a member is invited, a project is created, a workflow is switched on or the AI is called. The error says which limit was reached and the page links to the plan page.
- Changing plan records a billing history entry. Paid plans write a **simulated charge**, marked "Simulated, no money moved". Enterprise is set by a platform admin.
- The platform admin overview shows a count of simulated plan charges with the note that no money moved, and says no payment provider is connected.

**Workflows**: the invoice and payment triggers, the invoice status condition, and the "Create invoice draft" and "Generate proposal draft" actions are now switched on in the builder.

**Demo data**: `seed_demo` adds bugs with history, three proposals (sent, accepted, draft), invoices in several states with manual and test payments, and notification preferences.

## Permissions added

| Permission | Roles |
| --- | --- |
| `bugs.report` | Owner, freelancer, project manager, developer |
| `bugs.manage` (triage, assign, close) | Owner, freelancer, project manager |
| `proposals.view`, `invoices.view` | Owner, freelancer, project manager, client (their own only) |
| `proposals.manage`, `invoices.manage` | Owner, freelancer |
| `analytics.view` | Owner, freelancer, project manager |
| `billing.manage` | Owner, freelancer |

## New API endpoints

Under `/api/v1/organizations/<org>/`: `bugs/` (+ `status/`, `attachments/`, `assist/`, `similar/`, `qa-summary/`, `stats/`), `proposals/` (+ `generate/`, `send/`, `withdraw/`, `decide/`, `create-invoice/`, `pdf/`), `invoices/` (+ `summary/`, `send/`, `cancel/`, `payments/`, `simulate-payment/`, `pdf/`), `analytics/overview/`, `analytics/export-csv/`, `analytics/export-pdf/`, `billing/` (+ `plans/`, `change-plan/`, `history/`), `notifications/preferences/`, `notifications/socket-ticket/`. Websocket: `/ws/notifications/?ticket=`. All HTTP endpoints are in Swagger at `/api/docs/`.

## Checks run

| Check | Result |
| --- | --- |
| Backend tests (pytest, PostgreSQL) | 184 passed, 50 of them new (bug status rules, screenshot checks, proposal decide and expiry, invoice totals and payments, test-mode labels, client isolation, PDFs, websocket tickets and origins, reminders sent once, analytics from real rows, plan limits and simulated charges, demo seed) |
| `makemigrations --check`, OpenAPI schema with `--fail-on-warn`, ruff | No issues |
| Frontend type check, lint | Passed; no lint findings in the new files |
| Frontend tests (Vitest) | 63 passed (8 new: AI bug help labelled demo and copied into the form, test payment labelled and posted, no test pay when payments are off, client accepts a proposal, team can't accept, plan switch called simulated, bug moved with a note, notification preference saved) |
| Production build | Passed |
| Docker Compose | All services up (backend, worker, beat, frontend, db, redis). Health and the frontend answered 200, demo seed ran, billing, analytics, CSV, invoice PDF and bug and proposal lists answered from the container. The websocket worked through the Vite proxy; a used ticket and a foreign origin were refused with 403. Both beat tasks were scheduled. |
| Playwright end-to-end | Not run: the browser download is blocked in this environment (same as earlier phases). |

## Not in this phase

- Real payment provider, GitHub, calendar and a real email provider: Phase 6.
- Messages between team and clients: Phase 6.
