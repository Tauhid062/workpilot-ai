"""Runs workflows.

A run walks the graph from the trigger. Its progress is kept in
`execution.state` ({"queue", "done", "vars", "approved"}). Each step and the
saved progress commit together, so a retry carries on from the step that
failed and never repeats one that already worked.

Steps run with the permissions of the workflow's `run_as` person, checked
again at every step. Sensitive steps run only after a person approved an
approval step before them, which the engine checks here as well as when the
workflow is saved.
"""
import logging
import uuid
from datetime import timedelta
from zoneinfo import ZoneInfo

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.core import audit, rbac
from apps.core.exceptions import ServiceError
from apps.notifications import services as notify_services
from apps.notifications.models import Notification
from apps.organizations.models import Organization, OrganizationMembership

from . import events, handlers, registry, validation
from .handlers import NodeError
from .models import Workflow, WorkflowApproval, WorkflowExecution, WorkflowExecutionLog
from .registry import ACTION, CONDITION, CONTROL, TRIGGER

log = logging.getLogger(__name__)
S = WorkflowExecution.Status
MAX_STEPS = 200  # a run never takes more steps than this, whatever the graph


def org_today(org_id):
    tz = Organization.objects.filter(pk=org_id).values_list("timezone", flat=True).first() or "UTC"
    try:
        return timezone.now().astimezone(ZoneInfo(tz)).date()
    except Exception:
        return timezone.localdate()


class RunContext:
    def __init__(self, execution, membership, *, dry_run=False):
        self.execution = execution
        self.org_id = execution.organization_id
        self.membership = membership
        self.payload = execution.payload or {}
        self.state = execution.state or {}
        self.vars = self.state.setdefault("vars", {})
        self.dry_run = dry_run
        self.workflow_name = execution.workflow.name
        self.run_as_name = membership.user.full_name if membership else "Nobody"
        self.today = org_today(self.org_id)
        self.node = None
        self.pending_logs = []

    def log(self, level, message, data=None):
        node = self.node or {}
        self.pending_logs.append(WorkflowExecutionLog(
            execution=self.execution, node_id=node.get("id", ""), node_type=node.get("type", ""), level=level,
            message=str(message)[:500], data=data or {}, attempt=max(self.execution.attempts, 1),
        ))

    def flush_logs(self):
        if self.pending_logs:
            WorkflowExecutionLog.objects.bulk_create(self.pending_logs)
            self.pending_logs = []

    def value(self, path):
        """A value from the event or from this run. Only known names resolve."""
        if path in self.vars:
            return self.vars[path]
        if path == "workflow.name":
            return self.workflow_name
        if path == "today":
            return self.today.isoformat()
        obj, _, field = path.partition(".")
        if field not in registry.OBJECT_FIELDS.get(obj, ()):
            return None
        return (self.payload.get(obj) or {}).get(field)

    def render(self, text):
        """Fill {{name}} placeholders with plain values. Nothing is evaluated."""

        def sub(match):
            name = match.group(1)
            if not validation.VAR_NAME.match(name):
                return ""
            value = self.value(name)
            return "" if value is None else str(value)

        return validation.TEMPLATE.sub(sub, text or "")


# --- starting runs -------------------------------------------------------------------
def trigger_matches(workflow, payload):
    trigger = validation.trigger_of(workflow.graph)
    if trigger is None:
        return False
    config = trigger.get("config") or {}
    wanted = config.get("project")
    if wanted and (payload.get("project") or {}).get("id") != str(wanted):
        return False
    if trigger.get("type") == "github.event":
        gh = payload.get("github") or {}
        if config.get("event") and gh.get("event") != config["event"]:
            return False
        if config.get("state") and gh.get("state") != config["state"]:
            return False
    return True


def start(workflow, *, event, payload, key, depth=0, triggered_by=None, is_test=False):
    """Create a queued run. Returns None when this event already ran."""
    graph = workflow.graph
    trigger = validation.trigger_of(graph)
    state = {"queue": validation.successors(graph, trigger["id"]) if trigger else [],
             "done": [trigger["id"]] if trigger else [], "vars": {}, "approved": {}}
    problems = validation.errors(validation.issues(graph, org_id=workflow.organization_id))
    try:
        with transaction.atomic():
            ex = WorkflowExecution.objects.create(
                organization_id=workflow.organization_id, workflow=workflow, is_test=is_test, event_type=event,
                event_key=key[:200], payload=payload, graph=graph, version=workflow.version, state=state,
                max_attempts=workflow.max_attempts, depth=depth, triggered_by=triggered_by,
            )
    except IntegrityError:
        log.info("workflow %s already ran for %s", workflow.pk, key)
        return None
    label = (registry.get(event) or registry.get("schedule")).label
    WorkflowExecutionLog.objects.create(
        execution=ex, node_id=trigger["id"] if trigger else "", node_type=event, message=f"Started by: {label}.",
        data={"event_key": ex.event_key},
    )
    if problems:
        _finish(ex, S.FAILED, "The workflow has problems to fix: " + "; ".join(p["message"] for p in problems[:3]))
        return ex
    Workflow.objects.filter(pk=workflow.pk).update(last_run_at=timezone.now())
    return ex


def queue_run(execution_id, countdown=None):
    from . import tasks

    def send():
        try:
            if countdown:
                tasks.run_execution.apply_async((str(execution_id),), countdown=countdown)
            else:
                tasks.run_execution.delay(str(execution_id))
        except Exception:
            log.exception("could not queue workflow run %s", execution_id)

    transaction.on_commit(send)


def _finish(ex, status, message="", node_id=""):
    ex.status = status
    ex.error_message = message[:2000]
    ex.error_node = node_id
    ex.finished_at = timezone.now()
    ex.next_retry_at = None
    ex.save(update_fields=["status", "error_message", "error_node", "finished_at", "next_retry_at", "updated_at"])


# --- running -------------------------------------------------------------------------
def _run_as(workflow):
    if workflow.run_as_id is None:
        return None
    return (
        OrganizationMembership.objects.select_related("role", "user", "organization")
        .filter(organization_id=workflow.organization_id, user_id=workflow.run_as_id)
        .first()
    )


def _ancestors(graph, node_id):
    found, todo = set(), [node_id]
    while todo:
        current = todo.pop()
        for e in graph["edges"]:
            if e["target"] == current and e["source"] not in found:
                found.add(e["source"])
                todo.append(e["source"])
    return found


def _approved_before(ex, node_id):
    approvals = (ex.state or {}).get("approved", {})
    return any(a in approvals for a in _ancestors(ex.graph, node_id))


def run(execution_id):
    """Run (or carry on) one execution. Safe to call twice: only one wins."""
    with transaction.atomic():
        ex = WorkflowExecution.objects.select_for_update().select_related("workflow").filter(pk=execution_id).first()
        if ex is None or ex.status not in (S.QUEUED, S.RETRYING):
            return ex
        wf = ex.workflow
        if not ex.is_test and (wf.deleted_at is not None or not wf.is_active):
            WorkflowExecutionLog.objects.create(execution=ex, level="warning", message="The workflow was turned off, so this run was cancelled.")
            _finish(ex, S.CANCELLED, "The workflow was turned off.")
            return ex
        ex.status = S.RUNNING
        ex.attempts += 1
        ex.started_at = ex.started_at or timezone.now()
        ex.next_retry_at = None
        ex.save(update_fields=["status", "attempts", "started_at", "next_retry_at", "updated_at"])
    membership = _run_as(wf)
    if membership is None or not membership.is_active or membership.role.key == rbac.CLIENT or not membership.has_perm("workflows.manage"):
        WorkflowExecutionLog.objects.create(
            execution=ex, level="error", attempt=ex.attempts,
            message="The person this workflow runs as can no longer manage workflows. Turn it on again to run it as you.",
        )
        _finish(ex, S.FAILED, "The workflow's owner can no longer run it.")
        return ex
    return _loop(ex, membership, dry_run=ex.is_test)


def _loop(ex, membership, *, dry_run):
    ctx = RunContext(ex, membership, dry_run=dry_run)
    nodes = {n["id"]: n for n in ex.graph.get("nodes", [])}
    token = events.current_run.set(events.RunScope(str(ex.pk), str(ex.workflow_id), ex.depth, dry_run))
    try:
        steps = 0
        while ctx.state.get("queue"):
            steps += 1
            if steps > MAX_STEPS:
                ctx.log("error", "The run took too many steps and was stopped.")
                ctx.flush_logs()
                _finish(ex, S.FAILED, "Too many steps.")
                return ex
            node = nodes.get(ctx.state["queue"][0])
            ctx.node = node
            try:
                with transaction.atomic():
                    outcome = _step(ctx, ex, node)
                    if outcome == "wait":
                        ex.state = ctx.state
                        ex.status = S.WAITING
                        ex.save(update_fields=["state", "status", "updated_at"])
                        ctx.flush_logs()
                        return ex
                    _advance(ctx, ex, node, outcome)
                    ex.state = ctx.state
                    ex.save(update_fields=["state", "updated_at"])
                    ctx.flush_logs()
            except NodeError as err:
                return _failed(ctx, ex, node, err.message, retryable=err.retryable)
            except ServiceError as err:
                return _failed(ctx, ex, node, str(err.detail), retryable=err.status_code >= 500)
            except Exception as err:  # a bug or an outage; logged, then retried
                log.exception("workflow step %s failed", node and node.get("id"))
                return _failed(ctx, ex, node, f"Unexpected error: {type(err).__name__}.", retryable=True)
        ctx.node = None
        ctx.log("info", "Test run finished. Nothing was changed." if dry_run else "Finished.")
        ctx.flush_logs()
        _finish(ex, S.SUCCEEDED)
        return ex
    finally:
        events.current_run.reset(token)


def _advance(ctx, ex, node, outcome):
    queue, done = ctx.state["queue"], ctx.state.setdefault("done", [])
    queue.pop(0)
    done.append(node["id"])
    for nxt in validation.successors(ex.graph, node["id"], outcome):
        if nxt not in done and nxt not in queue:
            queue.append(nxt)


def _step(ctx, ex, node):
    nt = registry.get(node["type"]) if node else None
    if nt is None or not nt.available or nt.kind == TRIGGER:
        raise NodeError("This step can't run.")
    cfg = validation.config_with_defaults(node)
    if nt.kind == CONDITION:
        result = bool(handlers.CONDITIONS[nt.key](ctx, cfg))
        ctx.log("info", f"{node.get('label') or nt.label}: {'yes' if result else 'no'}.")
        return "true" if result else "false"
    if nt.kind == CONTROL:
        return _approval_step(ctx, ex, node, cfg)
    if nt.kind == ACTION:
        if nt.permission:
            handlers._need(ctx, nt.permission, nt.label.lower())
        if nt.is_sensitive(cfg) and not _approved_before(ex, node["id"]):
            raise NodeError(f"{nt.label} needs an approval first, and none was given.")
        handlers.ACTIONS[nt.key](ctx, cfg)
        return "next"
    raise NodeError("This step can't run.")


def _approvers(ctx, approver, project_lead_id):
    if approver == WorkflowApproval.Approver.OWNERS:
        return notify_services.owners(ctx.org_id)
    if approver == WorkflowApproval.Approver.PROJECT_LEAD:
        lead = handlers._team_user(ctx.org_id, project_lead_id)
        if lead:
            return [lead.pk]
        ctx.log("warning", "The project has no lead, so the workspace owners were asked instead.")
        return notify_services.owners(ctx.org_id)
    return notify_services.members_with_perm(ctx.org_id, "workflows.approve")


def _approval_step(ctx, ex, node, cfg):
    approvals = ctx.state.setdefault("approved", {})
    if node["id"] in approvals:
        return "next"
    title = ctx.render(cfg["title"])[:200] or "Approve the next steps"
    if ctx.dry_run:
        ctx.log("info", f"Would wait for approval: “{title}”. A test run carries on as if it was approved.")
        approvals[node["id"]] = {"by": None, "note": "", "test": True}
        return "next"
    from apps.projects.models import Project

    pid = ctx.vars.get("created_project_id") or ctx.value("project.id")
    project = Project.objects.filter(pk=pid, organization_id=ctx.org_id).first() if pid else None
    days = int(cfg.get("expires_in_days") or 7)
    approval, created = WorkflowApproval.objects.get_or_create(
        execution=ex, node_id=node["id"],
        defaults={
            "organization_id": ctx.org_id, "title": title, "message": ctx.render(cfg.get("message") or "")[:4000],
            "approver": cfg.get("approver") or WorkflowApproval.Approver.APPROVERS, "project": project,
            "expires_at": timezone.now() + timedelta(days=days),
        },
    )
    if created:
        people = _approvers(ctx, approval.approver, project.lead_id if project else ctx.value("project.lead_id"))
        notify_services.notify(
            organization_id=ctx.org_id, users=people, title=f"Approval needed: {title}",
            body=f"The workflow “{ctx.workflow_name}” is waiting for you.", link="/app/workflows/approvals",
            kind=Notification.Kind.APPROVAL,
        )
        ctx.log("info", f"Waiting for approval: “{title}”. Asked {len(people)} {'person' if len(people) == 1 else 'people'}.",
                {"approval_id": str(approval.pk)})
    return "wait"


def _failed(ctx, ex, node, message, *, retryable):
    nt = registry.get(node["type"]) if node else None
    label = (node or {}).get("label") or (nt.label if nt else "A step")
    retry = retryable and not ctx.dry_run and ex.attempts < ex.max_attempts
    ctx.log("error", f"{label} failed: {message}")
    with transaction.atomic():
        ctx.flush_logs()
        if retry:
            delay = ex.workflow.retry_delay_seconds * (2 ** (ex.attempts - 1))
            ex.status = S.RETRYING
            ex.error_message = message[:2000]
            ex.error_node = (node or {}).get("id", "")
            ex.next_retry_at = timezone.now() + timedelta(seconds=delay)
            ex.save(update_fields=["status", "error_message", "error_node", "next_retry_at", "updated_at"])
            WorkflowExecutionLog.objects.create(
                execution=ex, node_id=ex.error_node, level="warning", attempt=ex.attempts,
                message=f"Trying again in {delay} seconds (attempt {ex.attempts + 1} of {ex.max_attempts}).",
            )
            queue_run(ex.pk, countdown=delay)
        else:
            _finish(ex, S.FAILED, message, (node or {}).get("id", ""))
    return ex


# --- test runs --------------------------------------------------------------------
def _real_payload(workflow, membership, record_id):
    """Payload from a real record the tester can see, for a more useful test."""
    from apps.clients.models import Client, ClientRequest
    from apps.projects import access
    from apps.projects.models import Milestone

    trigger = validation.trigger_of(workflow.graph)
    nt = registry.get(trigger["type"])
    main = nt.objects[0]
    try:
        uuid.UUID(str(record_id))
    except ValueError:
        raise ServiceError("Pick a record from the list.", code="bad_record") from None
    org = membership.organization_id
    found = None
    if main == "project":
        found = access.visible_projects(membership).filter(pk=record_id).first()
        objs = {"project": found}
    elif main == "task":
        found = access.visible_tasks(membership).filter(pk=record_id).select_related("project").first()
        objs = {"task": found, "project": found.project if found else None}
    elif main == "milestone":
        found = Milestone.objects.filter(pk=record_id, project__in=access.visible_projects(membership)).select_related("project").first()
        objs = {"milestone": found, "project": found.project if found else None}
    elif main == "client":
        found = Client.objects.filter(pk=record_id, organization_id=org).first()
        objs = {"client": found}
    elif main == "client_request":
        found = ClientRequest.objects.filter(pk=record_id, organization_id=org).select_related("client", "project").first()
        objs = {"client_request": found, "client": found.client if found else None, "project": found.project if found else None}
    else:
        objs = {}
    if found is None:
        raise ServiceError("That record wasn't found.", code="not_found", status_code=404)
    return events.build_payload(objs, membership.user)


def test_run(workflow, *, membership, graph=None, record_id=None):
    """Walk the workflow without changing anything and return the run."""
    graph = validation.check_shape(graph) if graph is not None else workflow.graph
    found = validation.issues(graph, org_id=workflow.organization_id)
    bad = validation.errors(found)
    if bad:
        raise ServiceError("Fix the problems in the workflow before testing it.", code="invalid_workflow")
    trigger = validation.trigger_of(graph)
    nt = registry.get(trigger["type"])
    if record_id:
        payload = _real_payload(Workflow(organization_id=workflow.organization_id, graph=graph), membership, record_id)
    else:
        payload = {**nt.sample, "actor": {"id": str(membership.user_id), "name": membership.user.full_name}}
    if trigger["type"] == "schedule":
        payload["schedule"] = {"scheduled_for": timezone.now().replace(second=0, microsecond=0).isoformat()}
    state = {"queue": validation.successors(graph, trigger["id"]), "done": [trigger["id"]], "vars": {}, "approved": {}}
    ex = WorkflowExecution.objects.create(
        organization_id=workflow.organization_id, workflow=workflow, is_test=True, event_type=trigger["type"],
        event_key=f"test:{uuid.uuid4()}", payload=payload, graph=graph, version=workflow.version, state=state,
        max_attempts=1, triggered_by=membership.user, status=S.RUNNING, attempts=1, started_at=timezone.now(),
    )
    WorkflowExecutionLog.objects.create(
        execution=ex, node_id=trigger["id"], node_type=trigger["type"],
        message=f"Test run with {'a real record' if record_id else 'sample data'}. Nothing will be changed.",
    )
    ex.workflow = workflow
    return _loop(ex, membership, dry_run=True)


# --- approvals ----------------------------------------------------------------------
def can_decide(approval, membership):
    if not membership.is_active or membership.role.key == rbac.CLIENT:
        return False
    is_owner = membership.role.key in (rbac.OWNER, rbac.FREELANCER)
    if approval.approver == WorkflowApproval.Approver.OWNERS:
        return is_owner
    if approval.approver == WorkflowApproval.Approver.PROJECT_LEAD:
        lead = approval.project.lead_id if approval.project_id else None
        return is_owner or (lead is not None and lead == membership.user_id)
    return membership.has_perm("workflows.approve")


@transaction.atomic
def decide(approval, *, membership, approve, note="", request=None):
    approval = WorkflowApproval.objects.select_for_update(of=("self",)).select_related("execution", "project").get(pk=approval.pk)
    if approval.status != WorkflowApproval.Status.PENDING:
        raise ServiceError("This approval was already decided.", code="already_decided", status_code=409)
    if approval.expires_at and approval.expires_at <= timezone.now():
        _expire(approval)
        raise ServiceError("This approval has expired.", code="expired", status_code=409)
    if not can_decide(approval, membership):
        raise ServiceError("You can't decide this approval.", code="forbidden", status_code=403)
    ex = WorkflowExecution.objects.select_for_update().get(pk=approval.execution_id)
    if ex.status != S.WAITING:
        raise ServiceError("This run isn't waiting any more.", code="not_waiting", status_code=409)
    note = (note or "").strip()[:2000]
    approval.status = WorkflowApproval.Status.APPROVED if approve else WorkflowApproval.Status.REJECTED
    approval.decided_by = membership.user
    approval.decided_at = timezone.now()
    approval.note = note
    approval.save(update_fields=["status", "decided_by", "decided_at", "note", "updated_at"])
    who = membership.user.full_name
    if approve:
        state = ex.state or {}
        state.setdefault("approved", {})[approval.node_id] = {"by": str(membership.user_id), "note": note}
        state.setdefault("vars", {})["approval.note"] = note
        ex.state = state
        ex.status = S.QUEUED
        ex.save(update_fields=["state", "status", "updated_at"])
        WorkflowExecutionLog.objects.create(
            execution=ex, node_id=approval.node_id, node_type="control.approval", attempt=max(ex.attempts, 1),
            message=f"Approved by {who}." + (f" Note: {note}" if note else ""),
        )
        queue_run(ex.pk)
    else:
        WorkflowExecutionLog.objects.create(
            execution=ex, node_id=approval.node_id, node_type="control.approval", level="warning", attempt=max(ex.attempts, 1),
            message=f"Rejected by {who}. Nothing after this step ran." + (f" Note: {note}" if note else ""),
        )
        _finish(ex, S.CANCELLED, f"Rejected by {who}.", approval.node_id)
    audit.record(
        "workflow.approval." + ("approved" if approve else "rejected"), request=request,
        organization=membership.organization, target=approval, execution=str(ex.pk),
    )
    return approval


def _expire(approval):
    approval.status = WorkflowApproval.Status.EXPIRED
    approval.save(update_fields=["status", "updated_at"])
    ex = approval.execution
    if ex.status == S.WAITING:
        WorkflowExecutionLog.objects.create(
            execution=ex, node_id=approval.node_id, level="warning", message="Nobody approved in time, so the run stopped.",
        )
        _finish(ex, S.CANCELLED, "The approval expired.", approval.node_id)


# --- retry and cancel ---------------------------------------------------------------
@transaction.atomic
def retry(execution, *, membership):
    ex = WorkflowExecution.objects.select_for_update().get(pk=execution.pk)
    if ex.is_test or ex.status != S.FAILED:
        raise ServiceError("Only failed runs can be tried again.", code="not_failed", status_code=409)
    if not ex.state.get("queue"):
        raise ServiceError("This run has no steps left to try.", code="nothing_left", status_code=409)
    ex.status, ex.attempts, ex.error_message, ex.error_node, ex.finished_at = S.QUEUED, 0, "", "", None
    ex.save(update_fields=["status", "attempts", "error_message", "error_node", "finished_at", "updated_at"])
    WorkflowExecutionLog.objects.create(execution=ex, message=f"{membership.user.full_name} asked to try again.")
    queue_run(ex.pk)
    return ex


@transaction.atomic
def cancel(execution, *, membership):
    ex = WorkflowExecution.objects.select_for_update().get(pk=execution.pk)
    if ex.status not in (S.QUEUED, S.RETRYING, S.WAITING):
        raise ServiceError("This run can't be cancelled now.", code="not_cancellable", status_code=409)
    ex.approvals.filter(status=WorkflowApproval.Status.PENDING).update(
        status=WorkflowApproval.Status.EXPIRED, updated_at=timezone.now()
    )
    WorkflowExecutionLog.objects.create(execution=ex, level="warning", message=f"Cancelled by {membership.user.full_name}.")
    _finish(ex, S.CANCELLED, f"Cancelled by {membership.user.full_name}.")
    return ex


# --- the clock ----------------------------------------------------------------------
def _slot(cfg, local_now):
    """The latest time this schedule should have run, in local time."""
    freq = cfg.get("frequency") or "daily"
    if freq == "hourly":
        return local_now.replace(minute=0, second=0, microsecond=0)
    hh, mm = (int(x) for x in (cfg.get("time") or "09:00").split(":"))
    slot = local_now.replace(hour=hh, minute=mm, second=0, microsecond=0)
    if freq == "weekly":
        slot -= timedelta(days=(slot.weekday() - int(cfg.get("weekday") or 0)) % 7)
    if slot > local_now:
        slot -= timedelta(days=7 if freq == "weekly" else 1)
    return slot


def _tz(name):
    try:
        return ZoneInfo(name or "UTC")
    except Exception:
        return ZoneInfo("UTC")


def tick(now=None):
    """Called every minute: schedules, overdue tasks, expired approvals and
    retries that were never picked up. Every event key is unique, so running
    this twice in a minute changes nothing."""
    from apps.projects.models import Task

    now = now or timezone.now()
    started = 0
    for wf in Workflow.objects.filter(is_active=True, trigger_type="schedule").select_related("organization"):
        cfg = (validation.trigger_of(wf.graph) or {}).get("config") or {}
        local_now = now.astimezone(_tz(wf.organization.timezone))
        slot = _slot({**registry.defaults(registry.get("schedule")), **cfg}, local_now)
        if wf.activated_at and slot < wf.activated_at.astimezone(slot.tzinfo):
            continue
        payload = {"schedule": {"scheduled_for": slot.isoformat()}}
        ex = start(wf, event="schedule", payload=payload, key=f"schedule:{slot.isoformat()}")
        if ex is not None and ex.status == S.QUEUED:
            queue_run(ex.pk)
            started += 1

    overdue_orgs = set(Workflow.objects.filter(is_active=True, trigger_type="task.overdue").values_list("organization_id", flat=True))
    for org in Organization.objects.filter(pk__in=overdue_orgs):
        today = now.astimezone(_tz(org.timezone)).date()
        late = Task.objects.filter(
            organization=org, due_date__lt=today, due_date__gte=today - timedelta(days=7),
        ).exclude(status=Task.Status.DONE).select_related("project", "assignee", "project__client", "project__lead")
        for task in late[:500]:
            events.emit("task.overdue", organization_id=org.pk, objects={"task": task, "project": task.project},
                        key=f"task.overdue:{task.pk}:{task.due_date.isoformat()}")

    for approval in WorkflowApproval.objects.filter(status=WorkflowApproval.Status.PENDING, expires_at__lte=now).select_related("execution"):
        with transaction.atomic():
            _expire(approval)

    stale = now - timedelta(minutes=10)
    for ex_id in WorkflowExecution.objects.filter(status=S.RETRYING, next_retry_at__lte=stale).values_list("pk", flat=True):
        queue_run(ex_id)
    for ex_id in WorkflowExecution.objects.filter(status=S.QUEUED, updated_at__lte=stale, is_test=False).values_list("pk", flat=True):
        queue_run(ex_id)
    stuck = WorkflowExecution.objects.filter(status=S.RUNNING, updated_at__lte=now - timedelta(minutes=30), is_test=False)
    for ex in stuck:
        WorkflowExecutionLog.objects.create(execution=ex, level="error", message="The run stopped unexpectedly. You can try it again.")
        _finish(ex, S.FAILED, "The run stopped unexpectedly.")
    return started

