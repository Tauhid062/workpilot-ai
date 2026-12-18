# Phase 2 report — Core business

Date: 2026-12-17

## What works

**Public landing page** (`/`)
- Hero with a themed board preview, features, a section per role, security promises and a sign-up call to action.
- Modules not built yet (AI planner, automation, proposals and invoices, analytics) are labelled "Coming soon". There are no invented customers, reviews or numbers.
- Signed-in visitors get "Open the app" instead of sign-up buttons.

**Projects** (`/app/projects`, `/app/projects/:id`)
- Card grid with search, status filter and pagination. Progress, overdue count and lead come from real tasks.
- Create and edit with key (suggested from the name, unique per workspace), client, lead, members, dates, budget, colour, status and priority. Delete goes through a confirm dialog and soft-deletes the project's tasks too.
- Views: Overview, Board, List, Timeline, Calendar, Milestones, Team and Activity. The view is kept in the URL.
  - Board: drag and drop between and within columns with the mouse or keyboard (Space to pick up and drop). Positions are fractional; the column renumbers itself when gaps get too small. A failed move puts the card back and shows the server's message.
  - Timeline: bars from start to due date, milestones as diamonds, a line for today. Tasks without dates are listed under the chart instead of disappearing.
  - Calendar: month grid with tasks on their due day; the + on a day creates a task due then.
- Milestones: add, edit, complete, reopen and delete, with progress from their tasks.
- Team: add teammates (never clients) and remove members; the lead can't be removed.

**Tasks** (`/app/tasks` and the task panel)
- Assigned to me / all tasks, list or board, search, status, priority and project filters.
- Task panel (opens with `?task=` so it can be linked): every field the caller may edit, subtasks, comments with an internal-only option for the team, and the full history.
- Keys like `GS-14` are numbered per project inside a row lock, so two people creating tasks at once can't get the same number.

**Clients and the portal** (`/app/clients`, `/app/clients/:id`, client dashboard)
- Client list with search and status, a detail page with contact details, portal users, requests and projects.
- Portal access can only be given to people who joined the workspace with the Client role.
- Clients land on their portal: their projects with progress, upcoming milestones, their requests and recent updates. They can send change, feature, support or new-project requests; the team accepts or declines them with a note.

**Dashboards and workload**
- The dashboard is built from the API for the caller's role: project, task and overdue counts, an 8-week created/completed chart, where tasks stand, the caller's next tasks, upcoming milestones, project progress, recent activity, and team workload for people who manage work.
- Team page has a Skills and workload tab: skills, weekly capacity, open tasks and hours, overdue, done in the last 14 days, and load against capacity. Managers edit anyone's; others edit their own.

## Permission rules added

| Who | Can see | Can change |
| --- | --- | --- |
| Owner, freelancer | All projects, tasks, clients | Everything |
| Project manager | Projects they lead or belong to; all clients | Projects they manage, milestones, any task on their projects |
| Developer | Projects they belong to | Status, description, estimate and start date of tasks assigned to them; their own comments and subtasks on those tasks |
| Client | Projects of client accounts they belong to; no budget, internal comments or internal history | Comments (always public), requests |

All of these are enforced in the API. The interface only hides what the API would refuse.

## New API endpoints

Under `/api/v1/organizations/<org>/`:
`projects/` (+ `members/`, `members/<user>/`, `activity/`), `milestones/`, `tasks/` (+ `move/`, `subtasks/`, `comments/`, `activity/`), `subtasks/<id>/`, `comments/<id>/`, `activity/`, `clients/`, `client-requests/` (+ `answer/`), `dashboard/`, `workload/`, `workload/<membership>/`, `portal/`. All are listed in Swagger at `/api/docs/`.

## Checks run

| Check | Result |
| --- | --- |
| Backend tests (pytest, PostgreSQL) | 66 passed (50 from Phase 1, 16 new) |
| `manage.py check`, OpenAPI schema | No issues, 0 errors |
| Frontend type check (`tsc -b`) | Passed |
| Frontend lint (oxlint) | 0 errors; warnings only |
| Frontend tests (Vitest) | 32 passed |
| Production build | Passed; heavy pages are code-split |
| Docker Compose (5 services) | All up; migrate, seed, 66 tests in the container, login through nginx |
| API smoke test with demo logins | Owner, PM, developer and client each got the data and the 403s expected |
| Playwright (`e2e/auth.spec.ts`, new `e2e/work.spec.ts`) | **Not run.** The browser download is blocked in this environment. |

The Docker check found that the Celery worker crashed on start because a newer `kombu` no longer installs `packaging`. It's now listed in `requirements/base.txt`.

## Known limits

- Playwright tests are written but haven't run here.
- The main bundle is about 960 kB before gzip (300 kB gzipped). Phase 7 covers a performance pass.
- Task attachments wait for file storage in Phase 5. Real-time updates over websockets come with notifications in Phase 5; until then, pages refresh their data after each change.
- The board loads up to 500 tasks per view; the tasks page says so when there are more.
