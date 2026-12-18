# Phase 1 report — Foundation

Date: 2026-12-17

## What works

**Accounts and sessions**
- Register, sign in, sign out, "remember where I was going" redirects (same-app paths only).
- JWT access token in memory; refresh token in an httpOnly `SameSite=Strict` cookie, rotated and blacklisted.
- Email verification (signed link, 72 h), resend, password reset (single use; signs out other sessions), password change.
- Rate limits on auth endpoints; one error shape for every API failure.

**Roles and permissions**
- Six roles: Super Admin (platform flag), Company Owner, Project Manager, Developer, Freelancer, Client.
- One permission matrix in `apps/core/rbac.py`, seeded into the database by migration and `manage.py sync_rbac`.
- Every workspace endpoint checks membership and permission on the server. Other workspaces return 404.
- Who can assign which role is enforced; the last owner can't be removed or demoted.

**Workspaces and team**
- Company and freelancer workspaces, workspace switcher, create, edit, leave, delete (soft delete).
- Invitations by email with role and note: hashed tokens, 7-day expiry, resend, revoke, accept by link or from "Invitations for you". The invite must match the signed-in email.
- Team page: search, role filter, change role, remove, pending invitations.
- Audit log for sign-ins, invitations, role changes and workspace changes, with secrets stripped.

**Onboarding**
- Account type (freelancer, company owner, team member, client), type of work, team size, goals, workspace name.
- Freelancers and owners get a workspace; team members and clients see their pending invitations.

**App shell and design system**
- Light and dark themes with the specified tokens, Inter, shadcn-style components on Radix.
- Collapsible sidebar with role-aware navigation; later modules show as "Soon" with their phase.
- Topbar with breadcrumbs, ⌘K command palette, notifications placeholder, theme toggle and account menu; mobile drawer.
- Dashboard from real data only (members, pending invitations, getting-started checklist).
- Settings: profile, password, appearance, workspace, audit log.
- Platform admin: overview with sign-up chart, users (deactivate/reactivate), organizations, audit log. Figures without a source yet (projects, AI usage, revenue) are shown as not tracked rather than invented.

**Dev tooling**
- Docker Compose: PostgreSQL, Redis, backend (uvicorn, ASGI), Celery worker, Vite.
- `seed_demo` for development data (refuses to run with `DEBUG` off).
- Swagger at `/api/docs/`.

## Test results

| Check | Result |
| --- | --- |
| Backend pytest on PostgreSQL | 50 passed (locally and inside the Docker backend container) |
| Frontend Vitest + Testing Library | 21 passed |
| TypeScript (`tsc -b`) | no errors |
| Production build (`vite build`) | succeeds; admin area is code-split |
| Lint (oxlint) | no errors (style warnings only) |
| Docker Compose stack | all five services up; health check, sign-in through the frontend proxy, demo seed and the Celery email task all worked |
| Playwright end-to-end | written (`frontend/e2e`), **not run**: the browser download was blocked in the build environment |

## Known limits

- Mail uses the console backend until SMTP settings are filled in.
- No public landing page yet (Phase 2); `/` goes to the app.
- The main bundle is about 290 kB gzipped; route-level splitting comes with Phase 2's larger pages.

## Next: Phase 2 — core business

Landing page, projects (list, board, timeline, calendar views), milestones, tasks with Kanban drag and drop, subtasks, comments and history, clients and the client portal, role dashboards from real project data, team skills and workload.
