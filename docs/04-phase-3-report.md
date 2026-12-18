# Phase 3 report — AI

Date: 2026-12-17

## What works

All AI features go through one provider layer (`apps/ai_assistant/providers/`). With `ANTHROPIC_API_KEY` set it uses the official Anthropic SDK; without one it runs a deterministic **demo mode** that is labelled "Demo mode" everywhere its output appears. Demo output is never presented as real AI output, and a failed call is shown as a failure, never replaced with demo data.

**Requirement analyzer** (`/app/ai/requirements`, Module 5)
- Paste a client brief (20 to 20,000 characters), optionally link a client, and get back a structured analysis: overview, features, user roles, modules, milestones, tasks with estimates, risks, assumptions, questions for the client and a rough budget and timeline.
- Every item can be accepted or rejected, every section can be edited by hand or regenerated with extra instructions.
- Budgets, durations and estimates are always marked "est." with a note that they are estimates.
- Share sends a read-only copy to the linked client after a confirm dialog.
- **Convert to project** opens a dialog (name, key, client, dates, which milestones and tasks to keep). Nothing is created until the user presses Create project; the API refuses the call without `confirm: true`.

**AI project manager** (`/app/ai/planner`, Module 6)
- Build a plan from a description, an existing analysis or an existing project, with team size, skills, budget and deadline.
- The plan shows a summary, a week-by-week roadmap, tasks with estimates and suggested assignees taken from real skills and workload, roles needed, risks and assumptions. Timeline and budget are labelled estimates.
- **Apply plan** lets the user change the name, key, client, start date and each assignee before anything is created, and also needs `confirm: true`.

**Communication drafts** (`/app/ai/communication`, Module 7)
- Draft an email, client update, progress summary, meeting agenda, meeting notes summary, follow-up or a rewrite of a message, in one of several tones, using real project facts. The facts used are listed under the draft.
- The user edits the subject and body, then approves. Copy and "Open in email app" appear only after approval. Nothing is sent by the app yet; sending arrives with the email integration in Phase 6.
- The code lives in `ai_assistant` (the plan listed a separate `communication` app); it shares the provider, usage and permission code.

**Business assistant** (`/app/ai`, Module 16)
- Chat with history, suggested prompts, a loading state, markdown answers and source links to the projects, tasks and people an answer used.
- The model can only call backend tools that run as the signed-in user with their permissions: `list_projects`, `list_tasks`, `team_workload`, `project_status`, `weekly_summary`, `list_invoices`. It never reads another workspace or data the user can't see.
- Changes (`propose_create_task`, `propose_update_task_status`) are only proposed. The chat shows a card with Confirm and Cancel, and the change happens only when the user confirms. A failed change says "Nothing was changed."

**AI usage** (`/app/ai/usage`) and the platform admin overview
- Every call records feature, user, model, input and output tokens, demo or live, and success or failure. The usage page (owner and freelancer) shows calls, failures, tokens, the monthly limit, tokens by feature and a per-person table. The admin overview adds AI calls this month and a project count.

## Model and settings

| Setting | Default | Notes |
| --- | --- | --- |
| `ANTHROPIC_API_KEY` | empty | Empty means demo mode. Set it in `.env` only. |
| `AI_MODEL` | `claude-opus-5-5` | |
| `AI_EFFORT` | `medium` | low, medium, high, xhigh or max |
| `AI_MAX_TOKENS` | 16000 | |
| `AI_TIMEOUT_SECONDS` | 120 | |
| `AI_REFUSAL_FALLBACKS` | `default` | Server-side fallback when the model declines; set empty to turn it off. |
| `AI_MONTHLY_TOKEN_LIMIT` | 0 | Per workspace; 0 means no limit. |

Structured results use JSON schemas (`output_config.format`) and are validated again with `jsonschema` on the server. Tools use strict schemas. Rate limits (429), overload, timeouts, refusals and invalid output each return a clear error code. AI endpoints have their own throttle.

## Permissions added

| Permission | Roles |
| --- | --- |
| `ai.use` (assistant, planner, drafts) | Owner, freelancer, project manager, developer |
| `ai.requirements` | Owner, freelancer, project manager, client (clients analyze and see their own only) |
| `ai.usage.view` | Owner, freelancer |

Creating projects from an analysis or plan also needs `projects.create`, checked on the server.

## New API endpoints

Under `/api/v1/organizations/<org>/ai/`: `status/`, `usage/`, `requirements/` (+ `analyze/`, `regenerate/`, `decisions/`, `sections/`, `share/`, `convert/`), `plans/` (+ `generate/`, `apply/`, `discard/`), `communication/` (+ `generate/`, `approve/`), `assistant/chat/`, `assistant/conversations/`, `assistant/actions/<id>/<confirm|cancel>/`. All are in Swagger at `/api/docs/`.

## Checks run

| Check | Result |
| --- | --- |
| Backend tests (pytest, PostgreSQL) | 105 passed, 39 of them new AI tests (demo mode, schema validation, confirm-only creation, permissions, clients isolated, tool loop with a mocked SDK, usage records, error handling) |
| `manage.py check`, `makemigrations --check`, OpenAPI schema | No issues |
| Frontend type check, lint | Passed; 0 lint errors |
| Frontend tests (Vitest) | 45 passed (13 new) |
| Production build | Passed; AI pages load as separate chunks |
| Docker Compose | All services up, migrations applied, health 200; analyze, chat and usage worked in demo mode inside the container |
| Live Anthropic API | **Not run.** No key is set here; the SDK path is tested with a mocked client. |
| Playwright | **Not run.** The browser download is blocked in this environment. |

## Known limits

- The live model path needs a real key to be checked end to end.
- Drafts are copied or opened in the user's email app; sending from WorkPilot comes in Phase 6.
- Invoices in the assistant read whatever invoice data exists; the invoice module itself is Phase 5.
