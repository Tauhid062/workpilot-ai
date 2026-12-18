"""What each node does when a run reaches it.

Conditions read the event's data and return True or False. Actions change
records through the same services the rest of the app uses, as the person the
workflow runs as, so the usual permission and tenancy checks apply. In a test
run (`ctx.dry_run`) actions only describe what they would do.
"""
import json
from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.db import transaction

from apps.ai_assistant import prompts, schemas
from apps.ai_assistant import services as ai_services
from apps.ai_assistant import usage
from apps.ai_assistant.models import ProjectRequirement
from apps.clients.models import Client, ClientRequest
from apps.core import rbac
from apps.notifications import services as notify_services
from apps.notifications.models import Notification
from apps.organizations.models import OrganizationMembership
from apps.projects import access, insights
from apps.projects import services as project_services
from apps.projects.models import Project, ProjectMember, Task


class NodeError(Exception):
    """A step that could not run. Retryable errors are tried again later."""

    def __init__(self, message, *, retryable=False):
        super().__init__(message)
        self.message = message
        self.retryable = retryable


def _parse_date(value):
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def _number(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


# --- conditions -----------------------------------------------------------------
def _project_status(ctx, cfg):
    status = ctx.value("project.status")
    if status is None:
        ctx.log("info", "This event has no project.")
    return status == cfg["status"]


def _task_priority(ctx, cfg):
    priority = ctx.value("task.priority")
    if priority is None:
        ctx.log("info", "This event has no task.")
    return priority == cfg["priority"]


def _user_role(ctx, cfg):
    user_id = {"actor": "actor.id", "task_assignee": "task.assignee_id", "project_lead": "project.lead_id"}[cfg["who"]]
    uid = ctx.value(user_id)
    if not uid:
        ctx.log("info", "Nobody fills that role in this event.")
        return False
    role = (
        OrganizationMembership.objects.filter(organization_id=ctx.org_id, user_id=uid, status=OrganizationMembership.Status.ACTIVE)
        .values_list("role__key", flat=True)
        .first()
    )
    return role == cfg["role"]


def _deadline_exceeded(ctx, cfg):
    target = cfg.get("target") or "task"
    due = _parse_date(ctx.value(f"{target}.due_date"))
    if due is None:
        ctx.log("info", f"The {target} has no due date.")
        return False
    status = ctx.value(f"{target}.status")
    finished = (Task.Status.DONE,) if target == "task" else (Project.Status.COMPLETED, Project.Status.CANCELLED)
    if status in finished:
        return False
    days_late = (ctx.today - due).days
    return days_late >= max(int(cfg.get("days") or 0), 1)


def _budget_exceeds(ctx, cfg):
    budget = _number(ctx.value("project.budget"))
    if budget is None:
        ctx.log("info", "The project has no budget set.")
        return False
    return budget > float(cfg["amount"])


def _field_compare(ctx, cfg):
    actual = ctx.value(cfg["field"])
    op, expected = cfg["operator"], (cfg.get("value") or "")
    text = "" if actual is None else str(actual)
    if op == "is_empty":
        return text.strip() == ""
    if op == "is_not_empty":
        return text.strip() != ""
    if op in ("greater_than", "less_than"):
        a, b = _number(actual), _number(expected)
        if a is None or b is None:
            a, b = _parse_date(actual), _parse_date(expected)
        if a is None or b is None:
            ctx.log("warning", "Those values can't be compared as numbers or dates.")
            return False
        return a > b if op == "greater_than" else a < b
    if op == "contains":
        return expected.lower() in text.lower()
    same = text.strip().lower() == expected.strip().lower()
    return same if op == "equals" else not same


def _invoice_status(ctx, cfg):
    status = ctx.value("invoice.status")
    if status is None:
        ctx.log("info", "This event has no invoice.")
        return False
    # Read the live status: a payment or the overdue check may have changed it since the event.
    from apps.finance.models import Invoice

    live = Invoice.objects.filter(pk=ctx.value("invoice.id"), organization_id=ctx.org_id).values_list("status", flat=True).first()
    return (live or status) == cfg["status"]


CONDITIONS = {
    "condition.invoice_status": _invoice_status,
    "condition.project_status": _project_status,
    "condition.task_priority": _task_priority,
    "condition.user_role": _user_role,
    "condition.deadline_exceeded": _deadline_exceeded,
    "condition.budget_exceeds": _budget_exceeds,
    "condition.field_compare": _field_compare,
}


# --- people -------------------------------------------------------------------------
def _team_user(org_id, user_id):
    if not user_id:
        return None
    m = (
        OrganizationMembership.objects.filter(organization_id=org_id, user_id=user_id, status=OrganizationMembership.Status.ACTIVE)
        .exclude(role__key=rbac.CLIENT)
        .select_related("user")
        .first()
    )
    return m.user if m else None


def _least_loaded(ctx, project):
    member_ids = set(ProjectMember.objects.filter(project=project).values_list("user_id", flat=True)) if project else set()
    rows = [r for r in insights.workload_rows(ctx.org_id) if not member_ids or r["user"]["id"] in {str(i) for i in member_ids}]
    if not rows:
        return None
    best = min(rows, key=lambda r: (r["open_hours"], r["open_tasks"], r["user"]["full_name"]))
    return _team_user(ctx.org_id, best["user"]["id"])


def _people(ctx, choice, cfg, project=None):
    """User ids for a 'who' choice. Clients are never picked by role."""
    if choice == "member":
        user = _team_user(ctx.org_id, cfg.get("member"))
        return [user.pk] if user else []
    if choice == "owners":
        return notify_services.owners(ctx.org_id)
    if choice == "approvers":
        return notify_services.members_with_perm(ctx.org_id, "workflows.approve")
    if choice == "project_lead":
        lead = project.lead_id if project is not None else ctx.value("project.lead_id")
        user = _team_user(ctx.org_id, lead)
        return [user.pk] if user else []
    if choice == "task_assignee":
        user = _team_user(ctx.org_id, ctx.value("task.assignee_id"))
        return [user.pk] if user else []
    return []


def _who(choice, cfg):
    return {
        "project_lead": "the project lead", "task_assignee": "the task's assignee", "owners": "the workspace owners",
        "approvers": "everyone who can approve workflows", "member": "the chosen person", "client": "the client",
        "least_loaded": "the team member with the lightest load", "none": "nobody",
    }.get(choice, choice)


# --- records ------------------------------------------------------------------------
def _need(ctx, codename, what):
    if not ctx.membership.has_perm(codename):
        raise NodeError(f"{ctx.run_as_name} can't {what} any more, so this step was stopped.")


def _project(ctx, cfg):
    pid = (cfg or {}).get("project") or ctx.vars.get("created_project_id") or ctx.value("project.id")
    if not pid:
        raise NodeError("This step needs a project and the run has none.")
    project = Project.objects.filter(pk=pid, organization_id=ctx.org_id).select_related("client", "lead").first()
    if project is None:
        raise NodeError("The project for this step no longer exists.")
    if not access.visible_projects(ctx.membership).filter(pk=project.pk).exists():
        raise NodeError(f"{ctx.run_as_name} can't see the project {project.name}.")
    return project


def _project_label(ctx, cfg):
    pid = (cfg or {}).get("project")
    if pid:
        name = Project.objects.filter(pk=pid, organization_id=ctx.org_id).values_list("name", flat=True).first()
        return name or "the chosen project"
    if ctx.vars.get("created_project.name"):
        return ctx.vars["created_project.name"]
    return ctx.value("project.name") or "the project this run creates"


def _task(ctx, cfg):
    source = cfg.get("task_source") or "trigger"
    tid = ctx.vars.get("created_task_id") if source == "created" else ctx.value("task.id")
    if not tid:
        raise NodeError("There is no task for this step." if source == "trigger" else "No task was created earlier in this run.")
    task = Task.objects.filter(pk=tid, organization_id=ctx.org_id).select_related("project").first()
    if task is None:
        raise NodeError("The task for this step no longer exists.")
    if not access.visible_tasks(ctx.membership).filter(pk=task.pk).exists():
        raise NodeError(f"{ctx.run_as_name} can't see the task {task.code}.")
    return task


RETRYABLE_AI = ("ai_rate_limited", "ai_timeout", "ai_unavailable")


def _ai(call):
    """Run an AI call; rate limits, timeouts and outages are retried."""
    from apps.core.exceptions import ServiceError

    try:
        return call()
    except ServiceError as exc:
        code = exc.get_codes() if isinstance(exc.get_codes(), str) else ""
        retry = code in RETRYABLE_AI or exc.status_code >= 500
        raise NodeError(f"The AI step failed: {exc.detail}", retryable=retry) from exc


# --- actions -----------------------------------------------------------------------
def _create_task(ctx, cfg):
    title = ctx.render(cfg["title"])[:240] or "Untitled task"
    due_days = cfg.get("due_in_days")
    choice = cfg.get("assignee") or "none"
    if ctx.dry_run:
        due = f", due in {int(due_days)} days" if due_days not in (None, "") else ""
        ctx.log("info", f"Would create the task “{title}” in {_project_label(ctx, cfg)}, assigned to {_who(choice, cfg)}{due}.")
        ctx.vars.update({"created_task.title": title, "created_task.code": "TEST-1"})
        return
    project = _project(ctx, cfg)
    if not access.can_create_task(ctx.membership, project):
        raise NodeError(f"{ctx.run_as_name} can't create tasks in {project.name}.")
    assignee = None
    if choice == "least_loaded":
        assignee = _least_loaded(ctx, project)
    elif choice != "none":
        ids = _people(ctx, choice, cfg, project)
        assignee = _team_user(ctx.org_id, ids[0]) if ids else None
    if choice != "none" and assignee is None:
        ctx.log("warning", f"Nobody matched {_who(choice, cfg)}, so the task is unassigned.")
    task = project_services.create_task(
        project=project, membership=ctx.membership, title=title, description=ctx.render(cfg.get("description") or ""),
        priority=cfg.get("priority") or Task.Priority.MEDIUM, assignee=assignee,
        due_date=ctx.today + timedelta(days=int(due_days)) if due_days not in (None, "") else None,
    )
    ctx.vars.update({"created_task_id": str(task.pk), "created_task.code": task.code, "created_task.title": task.title})
    who = f", assigned to {assignee.full_name}" if assignee else ""
    ctx.log("info", f"Created the task {task.code} “{task.title}” in {project.name}{who}.", {"task_id": str(task.pk)})


def _assign_task(ctx, cfg):
    choice = cfg["assignee"]
    if ctx.dry_run:
        which = "the task from the trigger" if cfg.get("task_source", "trigger") == "trigger" else "the task created earlier"
        ctx.log("info", f"Would assign {which} to {_who(choice, cfg)}.")
        return
    _need(ctx, "tasks.manage", "assign tasks")
    task = _task(ctx, cfg)
    if choice == "least_loaded":
        user = _least_loaded(ctx, task.project)
    else:
        ids = _people(ctx, choice, cfg, task.project)
        user = _team_user(ctx.org_id, ids[0]) if ids else None
    if user is None:
        raise NodeError(f"Nobody matched {_who(choice, cfg)}, so {task.code} wasn't assigned.")
    project_services.update_task(task, membership=ctx.membership, assignee=user)
    ctx.log("info", f"Assigned {task.code} to {user.full_name}.", {"task_id": str(task.pk)})


def _update_project_status(ctx, cfg):
    label = dict(Project.Status.choices)[cfg["status"]]
    if ctx.dry_run:
        ctx.log("info", f"Would set {_project_label(ctx, cfg)} to {label}.")
        return
    project = _project(ctx, cfg)
    if not access.can_manage_project(ctx.membership, project):
        raise NodeError(f"{ctx.run_as_name} can't change {project.name}.")
    if project.status == cfg["status"]:
        ctx.log("info", f"{project.name} is already {label}.")
        return
    project_services.update_project(project, membership=ctx.membership, status=cfg["status"])
    ctx.log("info", f"Set {project.name} to {label}.", {"project_id": str(project.pk)})


def _create_milestone(ctx, cfg):
    title = ctx.render(cfg["title"])[:160] or "Untitled milestone"
    due_days = cfg.get("due_in_days")
    if ctx.dry_run:
        ctx.log("info", f"Would add the milestone “{title}” to {_project_label(ctx, cfg)}.")
        return
    _need(ctx, "milestones.manage", "manage milestones")
    project = _project(ctx, cfg)
    ms = project_services.create_milestone(
        project=project, membership=ctx.membership, title=title,
        due_date=ctx.today + timedelta(days=int(due_days)) if due_days not in (None, "") else None,
    )
    ctx.log("info", f"Added the milestone “{ms.title}” to {project.name}.", {"milestone_id": str(ms.pk)})


def _notify(ctx, cfg):
    title, body = ctx.render(cfg["title"])[:200], ctx.render(cfg.get("message") or "")
    choice = cfg["to"]
    if ctx.dry_run:
        ctx.log("info", f"Would notify {_who(choice, cfg)}: “{title}”.")
        return
    users = _people(ctx, choice, cfg)
    if not users:
        ctx.log("warning", f"Nobody matched {_who(choice, cfg)}, so no notification was sent.")
        return
    pid = ctx.vars.get("created_project_id") or ctx.value("project.id")
    link = f"/app/projects/{pid}" if pid else "/app/workflows"
    rows = notify_services.notify(
        organization_id=ctx.org_id, users=users, title=title, body=body, link=link, kind=Notification.Kind.WORKFLOW
    )
    ctx.log("info", f"Notified {len(rows)} {'person' if len(rows) == 1 else 'people'}: “{title}”.")


def _send_email(ctx, cfg):
    from apps.accounts.tasks import send_email_task

    subject, body = ctx.render(cfg["subject"])[:200], ctx.render(cfg["body"])
    choice = cfg["to"]
    if ctx.dry_run:
        ctx.log("info", f"Would email {_who(choice, cfg)}: “{subject}”.")
        return
    if choice == "client":
        cid = ctx.value("client.id") or ctx.value("project.client_id")
        client = Client.objects.filter(pk=cid, organization_id=ctx.org_id).first() if cid else None
        if client is None:
            raise NodeError("This event has no client to email.")
        if not client.email:
            raise NodeError(f"{client.name} has no contact email.")
        addresses = [client.email]
    else:
        addresses = list(get_user_model().objects.filter(pk__in=_people(ctx, choice, cfg), is_active=True).values_list("email", flat=True))
    addresses = sorted({a for a in addresses if a})
    if not addresses:
        raise NodeError(f"Nobody matched {_who(choice, cfg)}, so no email was sent.")
    footer = f"\n\n--\nSent by the workflow “{ctx.workflow_name}” in WorkPilot AI."
    for address in addresses:
        transaction.on_commit(lambda a=address: send_email_task.delay(a, subject, body + footer))
    ctx.log("info", f"Queued an email to {len(addresses)} {'address' if len(addresses) == 1 else 'addresses'}: “{subject}”.")


def _ai_summary(ctx, cfg):
    if ctx.dry_run:
        ctx.log("info", f"Would write an AI progress summary of {_project_label(ctx, cfg)}. Test runs don't call the AI.")
        ctx.vars["ai_summary"] = "(The AI summary appears here in a real run.)"
        return
    _need(ctx, "ai.use", "use AI")
    project = _project(ctx, cfg)
    facts = ai_services.project_facts(ctx.membership, project)
    notes = cfg.get("instructions") or ""
    context = {"kind": "progress_summary", "tone": "concise", "project": facts, "recipient_name": "",
               "sender_name": ctx.run_as_name, "instructions": notes, "source_text": ""}
    prompt = "Write a progress summary in a concise tone for the team.\n" + ai_services._tag(
        "project_facts", json.dumps(facts, ensure_ascii=False)
    )
    if notes:
        prompt += "\nWhat it should cover:\n" + ai_services._tag("notes", notes)
    result = _ai(lambda: usage.generate(
        ctx.membership, feature="communication", task="communication", system=prompts.COMMUNICATION, prompt=prompt,
        schema=schemas.COMMUNICATION, context=context, what="summary",
    ))
    ctx.vars["ai_summary"] = result.data["body"][:4000]
    demo = " (demo mode, no AI key set)" if result.is_demo else ""
    ctx.log("info", f"Wrote an AI progress summary of {project.name}{demo}.", {"demo": result.is_demo})


def _client_update_draft(ctx, cfg):
    if ctx.dry_run:
        ctx.log("info", f"Would draft a client update for {_project_label(ctx, cfg)} in Drafts. Test runs don't call the AI.")
        return
    _need(ctx, "ai.use", "use AI")
    project = _project(ctx, cfg)
    draft = _ai(lambda: ai_services.generate_draft(
        membership=ctx.membership, kind="client_update", tone=cfg.get("tone") or "professional", project=project,
        instructions=ctx.render(cfg.get("instructions") or ""),
    ))
    ctx.vars["draft_id"] = str(draft.pk)
    ctx.log("info", f"Saved a client update draft for {project.name} in Drafts. Nothing was sent.", {"draft_id": str(draft.pk)})


def _analyze_request(ctx, cfg):
    title = ctx.value("client_request.title") or "Client request"
    if ctx.dry_run:
        ctx.log("info", f"Would analyze the request “{title}” with AI. Test runs don't call the AI.")
        ctx.vars["analysis.title"] = title
        return
    _need(ctx, "ai.requirements", "analyze requirements")
    rid = ctx.value("client_request.id")
    req = ClientRequest.objects.filter(pk=rid, organization_id=ctx.org_id).select_related("client").first() if rid else None
    if req is None:
        raise NodeError("The client request no longer exists.")
    text = f"{req.title}\n\n{req.description}".strip()
    analysis = _ai(lambda: ai_services.analyze_requirements(
        membership=ctx.membership, text=text, title=req.title, client=req.client, client_request=req,
    ))
    ctx.vars.update({"analysis_id": str(analysis.pk), "analysis.title": analysis.title})
    ctx.log("info", f"Analyzed the request “{req.title}”. Review it in Requirements.", {"requirement_id": str(analysis.pk)})


def _create_project(ctx, cfg):
    name = ctx.render(cfg.get("name") or "")[:160]
    if ctx.dry_run:
        ctx.log("info", f"Would create the project “{name or ctx.vars.get('analysis.title', 'from the analysis')}” with its milestones and tasks.")
        ctx.vars["created_project.name"] = name or ctx.vars.get("analysis.title", "")
        return
    _need(ctx, "projects.create", "create projects")
    req = ProjectRequirement.objects.filter(pk=ctx.vars.get("analysis_id"), organization_id=ctx.org_id).first()
    if req is None:
        raise NodeError("There is no analysis from this run to build the project from.")
    if req.status == ProjectRequirement.Status.CONVERTED and req.converted_project_id:
        project = req.converted_project
        ctx.log("info", f"The analysis was already turned into {project.name}.")
    else:
        project = ai_services.convert_requirement(req, membership=ctx.membership, confirm=True, name=name)
        ctx.log("info", f"Created the project {project.name} from the analysis.", {"project_id": str(project.pk)})
    ctx.vars.update({"created_project_id": str(project.pk), "created_project.name": project.name})


def _create_invoice_draft(ctx, cfg):
    from decimal import Decimal

    from apps.finance import services as finance

    desc = ctx.render(cfg.get("description") or "")[:300] or "Work"
    amount = Decimal(str(cfg.get("amount") or 0)).quantize(Decimal("0.01"))
    days = int(cfg.get("due_in_days") or 14)
    if ctx.dry_run:
        ctx.log("info", f"Would create a draft invoice for {_project_label(ctx, cfg)}: “{desc}”, {amount}, due in {days} days.")
        ctx.vars["created_invoice.number"] = "INV-TEST"
        return
    _need(ctx, "invoices.manage", "manage invoices")
    project = _project(ctx, cfg)
    if not project.client_id:
        raise NodeError(f"{project.name} has no client, so there is no one to invoice.")
    inv = finance.create_invoice(
        membership=ctx.membership, client=project.client, project=project, currency=project.currency,
        items=[{"description": desc, "quantity": Decimal("1"), "unit_price": amount}],
        due_date=ctx.today + timedelta(days=days),
    )
    ctx.vars.update({"created_invoice_id": str(inv.pk), "created_invoice.number": inv.number})
    ctx.log("info", f"Created the draft invoice {inv.number} for {project.client.name}. Nothing was sent.", {"invoice_id": str(inv.pk)})


def _proposal_draft(ctx, cfg):
    if ctx.dry_run:
        ctx.log("info", "Would write a proposal draft with AI from this run's analysis. Test runs don't call the AI.")
        ctx.vars["created_proposal.title"] = ctx.vars.get("analysis.title", "Proposal")
        return
    _need(ctx, "proposals.manage", "manage proposals")
    from apps.finance import services as finance

    req = ProjectRequirement.objects.filter(pk=ctx.vars.get("analysis_id"), organization_id=ctx.org_id).select_related("client").first()
    client = req.client if req else None
    if client is None and ctx.value("client.id"):
        client = Client.objects.filter(pk=ctx.value("client.id"), organization_id=ctx.org_id).first()
    if client is None:
        raise NodeError("A proposal needs a client, and this run has none. Put an Analyze requirements step before it.")
    brief = "" if req else (ctx.value("client_request.description") or "")
    proposal = _ai(lambda: finance.generate_proposal(membership=ctx.membership, client=client, requirement=req, brief=brief))
    ctx.vars.update({"created_proposal_id": str(proposal.pk), "created_proposal.title": proposal.title})
    ctx.log("info", f"Saved the proposal draft {proposal.number} for {client.name} in Proposals. Nothing was sent.",
            {"proposal_id": str(proposal.pk)})


ACTIONS = {
    "action.create_invoice_draft": _create_invoice_draft,
    "action.proposal_draft": _proposal_draft,
    "action.create_task": _create_task,
    "action.assign_task": _assign_task,
    "action.update_project_status": _update_project_status,
    "action.create_milestone": _create_milestone,
    "action.notify": _notify,
    "action.send_email": _send_email,
    "action.ai_summary": _ai_summary,
    "action.client_update_draft": _client_update_draft,
    "action.analyze_request": _analyze_request,
    "action.create_project": _create_project,
}
