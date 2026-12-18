"""Business events that can start workflows.

Services call `emit(...)` after they change something. The event is handed to
Celery only after the database transaction commits, so a rolled-back change
never starts a workflow. Each event carries a key; a workflow runs at most
once per key, which protects against duplicate events.

Workflows can start other workflows (a created task is a "Task created"
event), but never themselves, and never more than MAX_DEPTH levels deep.
"""
import contextvars
import logging
from dataclasses import dataclass
from decimal import Decimal

from django.db import transaction

log = logging.getLogger(__name__)
MAX_DEPTH = 3


@dataclass(frozen=True)
class RunScope:
    execution_id: str
    workflow_id: str
    depth: int
    dry_run: bool = False


current_run: contextvars.ContextVar[RunScope | None] = contextvars.ContextVar("workflow_run", default=None)


def _val(value):
    if value is None:
        return None
    if isinstance(value, Decimal):
        return float(value)
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return value


def snap_project(p):
    return {
        "id": str(p.pk), "name": p.name, "key": p.key, "status": p.status, "priority": p.priority,
        "budget": _val(p.budget), "currency": p.currency, "start_date": _val(p.start_date), "due_date": _val(p.due_date),
        "client_id": str(p.client_id) if p.client_id else None, "client_name": p.client.name if p.client_id else "",
        "lead_id": str(p.lead_id) if p.lead_id else None, "lead_name": p.lead.full_name if p.lead_id else "",
    }


def snap_task(t):
    return {
        "id": str(t.pk), "code": t.code, "title": t.title, "status": t.status, "priority": t.priority,
        "assignee_id": str(t.assignee_id) if t.assignee_id else None,
        "assignee_name": t.assignee.full_name if t.assignee_id else "", "due_date": _val(t.due_date),
        "estimate_hours": _val(t.estimate_hours), "labels": ", ".join(t.labels or []), "project_id": str(t.project_id),
    }


def snap_client(c):
    return {"id": str(c.pk), "name": c.name, "company": c.company, "email": c.email, "status": c.status}


def snap_request(r):
    return {"id": str(r.pk), "kind": r.kind, "title": r.title, "description": r.description[:4000], "status": r.status}


def snap_milestone(m):
    return {"id": str(m.pk), "title": m.title, "status": m.status, "due_date": _val(m.due_date)}


def snap_invoice(i):
    return {
        "id": str(i.pk), "number": i.number, "status": i.status, "currency": i.currency, "total": _val(i.total),
        "amount_paid": _val(i.amount_paid), "balance_due": _val(i.balance_due), "issue_date": _val(i.issue_date),
        "due_date": _val(i.due_date), "client_id": str(i.client_id), "project_id": str(i.project_id) if i.project_id else None,
    }


def snap_payment(p):
    return {"id": str(p.pk), "amount": _val(p.amount), "method": p.method, "is_simulated": p.is_simulated,
            "paid_at": _val(p.paid_at)}


def snap_github(a):
    return {"event": getattr(a, "event_name", ""), "action": getattr(a, "event_action", ""), "kind": a.kind,
            "repository": a.repository.full_name, "title": a.title, "url": a.url, "author": a.author, "state": a.state,
            "number": a.number}


SNAPSHOTS = {
    "github": snap_github,
    "project": snap_project, "task": snap_task, "client": snap_client, "client_request": snap_request,
    "milestone": snap_milestone, "invoice": snap_invoice, "payment": snap_payment,
}


def build_payload(objects, actor=None):
    payload = {name: SNAPSHOTS[name](obj) for name, obj in objects.items() if obj is not None}
    if actor is not None:
        payload["actor"] = {"id": str(actor.pk), "name": actor.full_name}
    return payload


def emit(event, *, organization_id, objects, actor=None, key=None):
    """Queue `event` for the workflows of a workspace. Never raises."""
    try:
        from .models import Workflow

        if not Workflow.objects.filter(organization_id=organization_id, trigger_type=event, is_active=True).exists():
            return
        scope = current_run.get()
        if scope is not None and scope.dry_run:
            return
        depth = scope.depth + 1 if scope else 0
        if depth > MAX_DEPTH:
            log.warning("workflow event %s dropped: chain deeper than %s", event, MAX_DEPTH)
            return
        payload = build_payload(objects, actor)
        primary = next(obj for obj in objects.values() if obj is not None)
        event_key = (key or f"{event}:{primary.pk}")[:200]
        args = (str(organization_id), event, payload, event_key, depth, scope.workflow_id if scope else None)

        def send():
            from . import tasks

            try:
                tasks.dispatch_event.delay(*args)
            except Exception:  # broker down: the business change still stands
                log.exception("could not queue workflow event %s", event)

        transaction.on_commit(send)
    except Exception:
        log.exception("workflow event %s not emitted", event)
