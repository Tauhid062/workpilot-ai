# Phase 4 report — Workflow builder and engine

Date: 2026-12-17

## What works

**Builder** (`/app/workflows/<id>`, Module 8)
- A React Flow canvas with a step palette (drag a step onto the canvas or click to add it), connection lines with Yes and No branches for conditions, and a config panel for the selected step.
- The header has the workflow name, Save, Test workflow and an On/Off switch. A workflow can't be switched on while it has errors, and unsaved changes are saved first.
- The server checks the graph as you edit (one trigger, no loops, required fields, field types, steps that can't be reached, sensitive steps not behind an approval) and the problems show on the steps and in the header. The same check runs again on save, on activate and before every run.
- Templated fields (titles, messages, email bodies) can insert `{{placeholders}}` from the trigger's record and the run. Placeholders are only substituted as text; nothing a user types is ever run as code.
- Steps that arrive later (invoices, payments, proposals, GitHub) are in the palette but switched off, with a note saying which phase brings them.
- Runs and Errors tabs show the execution history and failed runs, each with its step-by-step log, approvals, retry and cancel.

**Steps available now**
- Triggers: new project, new client, task created, task completed, task overdue, milestone completed, new client request, on a schedule.
- Conditions: project status, task priority, person's role, deadline passed, budget above, compare a field.
- Control: wait for approval.
- Actions: create task, assign task, update project status, create milestone, create notification, send email, AI summary, draft client update, analyze requirements with AI, create project from analysis.

**Engine** (`apps/workflows/engine.py`, Celery)
- Workflows are stored as JSON graphs with a version number. Each run keeps the graph version it started with.
- Events are emitted by the project, task, client and request services after the database commit. The `workflows.tick` beat task (every minute) handles schedules, overdue tasks, expired approvals and stuck runs.
- Duplicate events are dropped by a unique key per workflow and event.
- Runs act as the person who switched the workflow on (`run_as`), with that person's permissions checked again at each step. A run stops if that person has lost access.
- Failed steps retry up to the workflow's limit (1 to 5 tries) with a delay; every step writes a log line. A failure shows the step and the real error, never a fake success.
- **Human approval is enforced on the server.** Sending email to a client and creating a project always need a "Wait for approval" step before them, or the workflow can't be saved as valid or switched on. Approvals go to approvers, the project lead or the owners, expire after a set number of days, and a rejection stops the run with nothing after it done.
- Test runs are dry runs: they walk the graph with sample or real data and log what each step would do, without writing anything, sending email or calling the AI.

**Approvals and notifications**
- `/app/workflows/approvals` lists waiting and decided approvals. People who can decide add an optional note and press Approve or Reject. Clients can't see approvals at all (the API answers 403).
- A notification bell in the top bar shows unread notifications from workflows, approvals and the system, with "Mark all read".

**Demo data**: `seed_demo` adds four sample workflows (three switched on: client request to project, urgent task alert, overdue reminder; the weekly client update is off), one test run and a welcome notification.

## Permissions added

| Permission | Roles |
| --- | --- |
| `workflows.view` | Owner, freelancer, project manager |
| `workflows.manage` (create, edit, switch on, retry) | Owner, freelancer |
| `workflows.approve` | Owner, freelancer, project manager |

## New API endpoints

Under `/api/v1/organizations/<org>/`: `workflows/` (+ `registry/`, `templates/`, `from-template/`, `validate/`, `records/`, and per workflow `test/`, `activate/`, `deactivate/`, `duplicate/`, `executions/`), `workflow-runs/` (+ `retry/`, `cancel/`), `workflow-approvals/` (+ `approve/`, `reject/`), `notifications/` (+ `unread_count/`, `read/`, `read_all/`). All are in Swagger at `/api/docs/`.

Docker Compose has a new `beat` service for the scheduled tick.

## Checks run

| Check | Result |
| --- | --- |
| Backend tests (pytest, PostgreSQL) | 131 passed, 26 of them new workflow tests (validation, approval rules, duplicate events, retries, permissions, other workspaces kept out, dry runs, schedules, expiry, private notifications) |
| `makemigrations --check`, OpenAPI schema with `--fail-on-warn` | No issues |
| Frontend type check, lint | Passed; 0 lint errors |
| Frontend tests (Vitest) | 55 passed (10 new: graph rules, template and new workflow, builder palette and save, approve with a note, clients see no approvals) |
| Production build | Passed; the builder and React Flow load as their own chunk |
| Live flow with a real Celery worker and Redis | A client request ran the sample workflow, waited for approval, and after the owner approved it created the project and sent notifications. Run locally and again inside Docker. |
| Docker Compose | All services up including `beat`; the tick ran every minute in the worker; health and the frontend answered 200 |
| Playwright | **Not run.** The browser download is blocked here. `e2e/workflows.spec.ts` covers making a workflow from a template and approving a client request. |

## Known limits

- Invoice, payment, proposal and GitHub steps are switched off until Phases 5 and 6.
- Emails from workflows go through the same mail setup as the rest of the app; in development they are printed in the worker log.
- The schedule trigger runs on the minute tick, so a run can start up to a minute late.
