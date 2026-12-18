# Phase 6 report: Integrations

Status: done. Everything in this phase is optional and switched off until its settings are in `.env`; with nothing configured the app behaves as before and says plainly what isn't set up.

## What was built

### GitHub (Module 13) — `apps.integrations`
- **Connect:** owners and admins (`integrations.manage`) start OAuth from `/app/integrations`. The `state` value is signed, tied to the member and workspace, and single use (10-minute nonce in the cache). The callback checks it, swaps the code for a token, reads `/user` and redirects back to the app.
- **Token storage:** the access token and each webhook secret are encrypted with Fernet (`INTEGRATIONS_ENCRYPTION_KEY`, or a key derived from `SECRET_KEY`). No serializer returns them. A 401 from GitHub marks the integration "Needs attention" instead of failing silently.
- **Repositories:** pick from the account's repositories, link each to a project, change the project, sync, unlink. Disconnecting removes the webhooks and revokes the grant where GitHub allows.
- **Activity:** the last 30 commits, pull requests and issues per repository are stored as `GitHubActivity`. Text like `WEB-12` in a commit message or title links the item to that task. The project's Activity tab shows a "Development activity" card (team only; clients never see it).
- **Webhooks:** with `GITHUB_WEBHOOKS=true`, linked repositories get a webhook. `push`, `pull_request`, `issues` and `ping` are handled; the `X-Hub-Signature-256` HMAC must match or the request gets 401. Events update activity and fire "GitHub event" workflows (which can notify people).
- **Workflows:** the "GitHub event" trigger is now available, with filters for event type, PR or issue state, and project. Its fields (`github.event`, `github.title`, `github.author`, …) can be used in conditions and messages.

### Stripe (real payment provider)
- `PAYMENTS_MODE` is now `simulated`, `stripe` or `off`. Stripe mode refuses to start without both keys.
- "Pay by card" on an open invoice (team or client) creates a Stripe Checkout session for the balance due and sends the browser to Stripe's hosted page. WorkPilot never sees card details.
- A payment is recorded only from Stripe's signed webhook (`t=…,v1=…`, 5-minute tolerance), never from the browser returning. The webhook is idempotent. If Stripe took more than the balance (for example after a manual payment in between), the balance is applied and the finance team is notified to refund the rest. Returning with `?checkout=done` shows "It shows here once Stripe confirms it", not "Paid".
- Simulated mode is unchanged and still labelled "no money moved".

### Email
- Approved AI drafts can be sent from the Drafts page by members with the new `email.send` permission (owners, admins, project managers).
- Recipients are limited, on the server, to the draft's client: its contact email and its portal users. `Reply-To` is the sender. Every attempt, sent or failed, is logged (`EmailDelivery`) and shown under the draft.
- When the server uses the console or test backend, the page says nothing is delivered and the success message says "Logged on the server. Nothing was delivered." A refused send returns an error, not a success.

### Calendar
- Each member can create a private ICS feed URL (Settings → Notifications, and the Integrations page). It holds project due dates, milestones, the member's own tasks (not for clients) and open invoices for those who can see invoices. Only a hash of the token is stored; rotating or turning it off kills the old link.

### Messages — `apps.messaging`
- Project conversations between the team and the client's portal users at `/app/messages`, with unread counts, a project filter and a new-conversation dialog. Visibility follows project access, so a client sees only their own projects' threads. New messages notify the other participants.
- New permission `messages.use` for every role, including client.

## Endpoints (all under `/api/v1/`)

| Method | Path | Who |
|---|---|---|
| GET | `organizations/{org}/integrations/` | integrations.manage |
| POST | `…/integrations/github/connect/`, `…/github/disconnect/` | integrations.manage |
| GET | `…/integrations/github/available/` | integrations.manage |
| GET, POST | `…/integrations/github/repositories/` | integrations.manage |
| PATCH, DELETE | `…/integrations/github/repositories/{id}/` | integrations.manage |
| POST | `…/integrations/github/repositories/{id}/sync/` | integrations.manage |
| GET | `…/github-activity/?project=&task=&kind=` | tasks.view (clients get none) |
| GET, POST | `…/calendar-feed/`, POST `…/calendar-feed/revoke/` | any member |
| GET | `…/email/drafts/{id}/recipients/`, `…/email/deliveries/` | email.send |
| POST | `…/email/drafts/{id}/send/` | email.send |
| POST | `…/payments/invoices/{id}/checkout/` | invoices.view |
| GET, POST | `…/message-threads/`, `…/message-threads/{id}/messages/` | messages.use |
| GET | `…/message-threads/unread/` | messages.use |
| GET | `integrations/github/callback/` | GitHub redirect |
| POST | `integrations/github/webhook/`, `integrations/stripe/webhook/` | signed webhooks |
| GET | `calendar/{token}.ics` | anyone with the private link |

## Settings added

`PUBLIC_API_URL`, `INTEGRATIONS_ENCRYPTION_KEY`, `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET`, `GITHUB_WEBHOOKS`, `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET` and the `stripe` value of `PAYMENTS_MODE`. All are placeholders in `.env.example`. Setup steps are in the README under "Integrations". New dependency: `cryptography`.

## Tests

- Backend: 16 new tests (14 integrations, 2 messaging); full suite green. GitHub and Stripe calls are mocked at the HTTP layer. They cover the OAuth state check, encrypted storage and no token in responses, repository linking and task-code matching, webhook signatures (good, bad, unlinked repository), the workflow trigger, Stripe checkout and signed webhook (including idempotency and overpayment), email recipient limits and failure logging, the ICS feed, and message visibility across clients.
- Frontend: 5 new tests (integrations not set up, GitHub connect redirect, sending a message, Stripe checkout redirect, the return message).
- Not tested against the real GitHub or Stripe APIs: there are no credentials here. Playwright end-to-end tests still can't run in this environment.
