# WorkPilot AI — Implementation Plan

Status: all seven phases implemented: 1 (Foundation), 2 (Core business), 3 (AI), 4 (Workflows), 5 (Business operations), 6 (Integrations) and 7 (Quality & deployment).

## 1. System architecture

A modular monolith. One Django project, one React SPA, shared Postgres and Redis.

```
                ┌──────────────────────────────┐
 Browser ──────▶│ React SPA (Vite, TS)         │
                │ TanStack Query · Zustand     │
                └──────────────┬───────────────┘
                               │ HTTPS  /api/v1/*  (JWT access in memory,
                               │                  refresh in httpOnly cookie)
                ┌──────────────▼───────────────┐
                │ Django + DRF (ASGI)          │
                │  views → services → models   │
                │  RBAC + org isolation        │
                │  Channels (websockets, P5)   │
                └───┬───────────┬──────────┬───┘
                    │           │          │
             ┌──────▼───┐ ┌─────▼────┐ ┌───▼──────────────┐
             │PostgreSQL│ │  Redis   │ │ Celery workers   │
             │ (data)   │ │ broker,  │ │ emails, workflow │
             └──────────┘ │ cache,   │ │ engine, AI jobs  │
                          │ channels │ └───┬──────────────┘
                          └──────────┘     │
                                     ┌─────▼──────────────┐
                                     │ AI provider layer  │
                                     │ Anthropic (primary)│
                                     │ Demo (no key)      │
                                     └────────────────────┘
```

Key decisions

- **Modular monolith.** Each business area is a Django app under `backend/apps/`. Apps talk through service functions, not through each other's views.
- **Thin views, service layer.** Views validate input with serializers and call `services.py`. Business rules live in services so Celery tasks, the workflow engine and the AI tools can reuse them.
- **Tenant isolation by organization.** Every business row carries `organization_id`. The active workspace comes from the `X-Organization-ID` header and is checked against an active membership on every request. Querysets are filtered by organization in a shared base viewset, so a missing filter is the exception, not the rule.
- **RBAC in the database, enforced on the backend.** `Permission` and `Role` tables, seeded from one source of truth (`apps/core/rbac.py`). DRF permission classes check permission codenames. The frontend only uses the same codenames to hide what the user can't do.
- **Auth.** SimpleJWT. Short-lived access token kept in memory by the SPA; refresh token in an httpOnly, SameSite=Strict cookie scoped to `/api/v1/auth/`, rotated and blacklisted on logout.
- **AI behind an interface.** `AIProvider` with `AnthropicProvider` and `DemoProvider`. All AI output is validated against JSON schemas; demo output is labelled. AI never writes data without a human confirmation step.
- **Workflows as JSON graphs.** Saved by React Flow, validated server-side against a node registry (no user code ever runs), executed by Celery with idempotency keys, retries and step logs.

## 2. Module breakdown

| # | Module | Backend app | Phase |
|---|--------|-------------|-------|
| 1 | Auth & onboarding | `accounts`, `organizations` | 1 |
| 2 | Dashboards (company, freelancer, client) | `analytics` | 2 |
| 3 | Projects (list, kanban, calendar, timeline) | `projects` | 2 |
| 4 | Tasks (kanban, subtasks, comments, history) | `tasks` | 2 |
| 5 | AI requirement analyzer | `ai_assistant` | 3 |
| 6 | AI project manager | `ai_assistant` | 3 |
| 7 | AI client communication | `ai_assistant` (drafts) | 3 |
| 8 | Workflow builder + engine | `workflows` | 4 |
| 9 | Bugs & QA | `qa` | 5 |
| 10 | Proposals & invoices | `finance` | 5 |
| 11 | Client portal | `projects` + role scoping | 2 |
| 12 | Team management | `organizations` | 1 (members, roles, invites) → 2 (skills, workload) |
| 13 | GitHub | `integrations` | 6 ✅ |
| 14 | Notifications & realtime | `notifications` | 5 |
| 15 | Analytics & reports | `analytics` | 5 |
| 16 | AI business assistant | `ai_assistant` | 3 |
| — | Admin panel | `core` admin API | 1 (stats, users, orgs, audit) → 7 |
| — | Subscriptions & usage | `subscriptions` | 5 |
| — | Landing page | frontend `pages/marketing` | 2 |

## 3. Database relationship plan

All primary keys are UUIDs. All tables have `created_at`/`updated_at`. Soft delete (`deleted_at`) on user-facing business objects (organizations, projects, tasks, clients, invoices, proposals, workflows). Phase 1 tables are marked ✅.

```
User ✅ ─┬─< OrganizationMembership ✅ >── Organization ✅
         │            │                       │
         │            └── Role ✅ >──< Permission ✅ (RolePermission)
         │                                    │
         ├─< Invitation ✅ (invited_by) ──────┤ (organization, role, email, token hash)
         ├─< AuditLog ✅ (actor) ─────────────┤
         │                                    ├─< Client ✅ ──< portal Users ✅, ClientRequest ✅
         │                                    ├─< Project ✅ ─┬─< ProjectMember ✅ >── User
         │                                    │            ├─< Milestone ✅
         │                                    │            ├─< ProjectRequirement (AI output)
         │                                    │            ├─< Task ✅ ─┬─< SubTask ✅
         │                                    │            │         ├─< TaskComment ✅
         │                                    │            │         ├─< TaskAttachment
         │                                    │            │         └─ ActivityLog ✅
         │                                    │            ├─< BugReport
         │                                    │            └─< GitHubRepository ✅ (via Integration) ─< GitHubActivity ✅ >──< Task
         │                                    ├─< Proposal ── Client
         │                                    ├─< Invoice ─┬─< InvoiceItem
         │                                    │            └─< Payment
         │                                    ├─< Workflow ✅ ─< WorkflowExecution ✅ ─┬─< WorkflowExecutionLog ✅
         │                                    │                                   └─< WorkflowApproval ✅
         │                                    ├─< Integration ✅ (encrypted tokens), CalendarFeed ✅, EmailDelivery ✅, StripeCheckout ✅, MessageThread ✅ ─< Message ✅
         │                                    ├── Subscription (1:1) ── plan config
         │                                    └─< UsageRecord (AI tokens, seats)
         ├─< Notification
         └─< AIConversation ─< AIMessage
```

Constraints and indexes

- `OrganizationMembership`: unique `(organization, user)`; index `(user, status)`.
- `Invitation`: unique pending invite per `(organization, email)` via partial unique index; token stored hashed.
- `Role`: system roles have `organization = NULL` and unique `key`; custom org roles later get unique `(organization, key)`.
- Business tables: composite index `(organization_id, status)` and `(organization_id, created_at)`.
- Money: `Decimal(12,2)`, totals computed in services inside `transaction.atomic`, never trusted from the client.

## 4. Frontend page structure

```
/                         Landing ✅
/login /register /forgot-password /reset-password /verify-email     ✅
/invite/:token            Accept invitation ✅
/onboarding               Wizard: account type → work → team size → goals → workspace ✅
/app                      App shell (sidebar, topbar, ⌘K, notifications, profile) ✅
  /app                    Role-aware dashboard from real data; clients get their portal here ✅
  /app/projects[/:id]     Overview · Board · List · Timeline · Calendar · Milestones · Team · Activity ✅
  /app/tasks              My tasks / all tasks, list or board ✅
  /app/clients[/:id]      Clients, portal access, requests ✅
  /app/ai/requirements    (P3)   /app/ai/planner (P3)   /app/ai/assistant (P3)
  /app/communication      (P3)
  /app/workflows[/:id]    Builder + executions ✅
  /app/bugs ✅   /app/proposals[/:id] ✅   /app/invoices[/:id] ✅
  /app/analytics ✅   /app/billing ✅   /app/settings/notifications ✅   /app/integrations ✅   /app/messages ✅
  /app/team               Members, roles, invitations ✅; skills and workload ✅
  /app/settings/profile   ✅     /app/settings/workspace ✅   /app/settings/audit-log ✅
/admin                    Platform admin (super admin only): overview, users, orgs, audit ✅
```

Frontend layout: `src/features/<module>/` holds the API hooks, components and pages for one module; `src/components/ui/` holds shadcn primitives; `src/components/` holds shared app components.

## 5. Design system

- **Type:** Inter Variable (bundled, no external font CDN). Scale: 12 / 13 / 14 (body) / 16 / 20 / 24 / 30. Headings `font-semibold tracking-tight`.
- **Color tokens** (CSS variables, shadcn naming), light / dark:
  - background `#F8FAFC` / `#0B1020`
  - card/surface `#FFFFFF` / `#111827`; elevated `#FFFFFF` / `#1E293B`
  - primary `#635BFF` (both), primary-foreground `#FFFFFF`
  - foreground `#111827` / `#F8FAFC`; muted-foreground `#64748B` / `#94A3B8`
  - border `#E2E8F0` / `#1E293B`
  - status: success `#16A34A`, warning `#D97706`, danger `#DC2626`, info `#2563EB`
- **Radius:** 10px cards, 8px inputs/buttons, full for avatars and pills.
- **Elevation:** one subtle shadow for cards, a stronger one for popovers and dialogs. No gradients except the brand mark and one hero accent.
- **Spacing:** 4px grid; page padding 24px desktop / 16px mobile; card padding 20–24px.
- **Motion:** 150–200ms ease-out for menus and dialogs; Framer Motion only for onboarding steps and page-level fades.
- **Patterns:** every list has a skeleton, an empty state with one clear action, and an error state with retry. Destructive actions go through a confirm dialog. Every mutation ends in a success or error toast based on the real API result.

## 6. Development phases

1. **Foundation ✅** — repo, Docker, design system, core models, JWT auth with email verification and password reset, RBAC, organizations, invitations, onboarding, app shell, team settings, audit log, admin overview, tests.
2. **Core business ✅** — landing page, projects (4 views), tasks (kanban with drag and drop, subtasks, comments, history), clients, client portal, role dashboards from real data, team skills and workload.
3. **AI ✅** — provider abstraction, requirement analyzer, project planner, communication agent, business assistant with permission-aware tool calling, token usage tracking, demo mode.
4. **Automation engine ✅** — React Flow builder, node registry, JSON validation, Celery executor, approvals, retries, idempotency, execution logs.
5. **Business operations ✅** — bugs & QA, proposals, invoices with PDF, simulated payments, notifications (in-app + email + websockets), analytics with CSV/PDF export, subscriptions and usage limits.
6. **Integrations** ✅ — GitHub OAuth + webhooks, email provider, calendar, real payment provider (configurable). See [07-phase-6-report.md](07-phase-6-report.md).
7. **Quality & deployment ✅** — Playwright end-to-end suite, security review, performance pass, production Docker images, deployment docs. See [08-phase-7-report.md](08-phase-7-report.md) and [deployment.md](deployment.md).
