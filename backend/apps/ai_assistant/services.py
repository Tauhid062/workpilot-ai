"""Business rules for the requirement analyzer, project planner and
communication drafts. Nothing here creates a real project, task or message
unless the caller passes confirm=True from an explicit user action."""
import json
import secrets
from datetime import timedelta
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from apps.clients.models import ClientRequest
from apps.clients.services import clients_for_portal_user, submit_request
from apps.core import audit, rbac
from apps.core.exceptions import ServiceError
from apps.organizations.models import OrganizationMembership
from apps.projects import access
from apps.projects import services as project_services
from apps.projects.insights import workload_rows
from apps.projects.models import Milestone, Task

from . import prompts, schemas, usage
from .models import CommunicationDraft, ProjectPlan, ProjectRequirement

MAX_INPUT = 20000


def _need_confirm(confirm):
    if confirm is not True:
        raise ServiceError("Confirm this step first. Nothing was created.", code="confirmation_required")


def _ai_fields(result):
    return {"provider": result.provider, "model_name": result.model[:60], "is_demo": result.is_demo}


def _tag(name, text):
    return f"<{name}>\n{(text or '').strip()}\n</{name}>"


# --- requirement analyzer -----------------------------------------------------
def _new_id():
    return secrets.token_hex(4)


def _with_ids(section, value, keep=None):
    """Object items get a short id so accept/reject decisions survive edits.
    String items are addressed by their position."""
    if schemas.REQUIREMENT_SECTIONS[section]["type"] != "array":
        return value
    out = []
    for item in value:
        if isinstance(item, dict):
            item = dict(item)
            item_id = item.pop("id", None)
            item["id"] = item_id if item_id and (keep is None or item_id in keep) else _new_id()
        out.append(item)
    return out


def _strip_ids(value):
    if isinstance(value, list):
        return [{k: v for k, v in i.items() if k != "id"} if isinstance(i, dict) else i for i in value]
    return value


def requirement_queryset(membership):
    qs = ProjectRequirement.objects.filter(organization_id=membership.organization_id).select_related(
        "client", "created_by", "converted_project"
    )
    if access.is_client(membership):
        return qs.filter(created_by=membership.user)
    # The team sees its own analyses and the ones clients chose to share.
    client_users = OrganizationMembership.objects.filter(
        organization_id=membership.organization_id, role__key=rbac.CLIENT
    ).values("user_id")
    return qs.exclude(status=ProjectRequirement.Status.DRAFT, created_by__in=client_users)


def _resolve_client(membership, client):
    if access.is_client(membership):
        own = clients_for_portal_user(membership)
        if client is None:
            client = own.first()
        elif not own.filter(pk=client.pk).exists():
            raise ServiceError("You can only analyze requirements for your own account.", code="forbidden", status_code=403)
    elif client is not None and client.organization_id != membership.organization_id:
        raise ServiceError("That client belongs to another workspace.", code="wrong_workspace")
    return client


def _requirement_prompt(text, title):
    return f"Analyze these project requirements.\nWorking title: {title or 'none given'}\n\n{_tag('client_text', text)}"


def analyze_requirements(*, membership, text, title="", client=None, client_request=None, request=None):
    text = (text or "").strip()
    if len(text) < 20:
        raise ServiceError("Describe the project in a few sentences first.", code="too_short")
    if len(text) > MAX_INPUT:
        raise ServiceError(f"Keep the description under {MAX_INPUT} characters.", code="too_long")
    client = _resolve_client(membership, client)
    if client_request is not None:
        if client_request.organization_id != membership.organization_id:
            raise ServiceError("That request belongs to another workspace.", code="wrong_workspace")
        if access.is_client(membership) and not clients_for_portal_user(membership).filter(pk=client_request.client_id).exists():
            raise ServiceError("That request isn't yours.", code="forbidden", status_code=403)
        client = client or client_request.client
    result = usage.generate(
        membership,
        feature="requirements",
        task="requirements",
        system=prompts.REQUIREMENTS,
        prompt=_requirement_prompt(text, title),
        schema=schemas.REQUIREMENT_ANALYSIS,
        context={"text": text},
        what="requirement analysis",
    )
    analysis = {k: _with_ids(k, v) for k, v in result.data.items()}
    req = ProjectRequirement.objects.create(
        organization_id=membership.organization_id,
        client=client,
        client_request=client_request,
        title=(title or result.data["overview"]["project_type"] or "Untitled project")[:200],
        input_text=text,
        analysis=analysis,
        created_by=membership.user,
        **_ai_fields(result),
    )
    audit.record("ai.requirements.analyzed", request=request, organization=membership.organization, target=req, demo=result.is_demo)
    return req


def _editable(req):
    if req.status == ProjectRequirement.Status.CONVERTED:
        raise ServiceError("This analysis is already a project. Open the project to make changes.", code="already_converted")


def _check_section(section):
    if section not in schemas.REQUIREMENT_SECTIONS:
        raise ServiceError("Unknown section.", code="unknown_section")


def regenerate_section(req, *, membership, section, instructions=""):
    _editable(req)
    _check_section(section)
    current = json.dumps({k: _strip_ids(v) for k, v in req.analysis.items()}, ensure_ascii=False)
    prompt = (
        f"{_requirement_prompt(req.input_text, req.title)}\n\nThe current analysis is:\n{_tag('notes', current)}\n\n"
        f"Rewrite only the section '{section}' ({schemas.REQUIREMENT_SECTION_LABELS[section]})."
    )
    if instructions:
        prompt += f"\nThe user asks for this change:\n{_tag('notes', instructions[:2000])}"
    schema = schemas.requirement_section_schema(section)
    result = usage.generate(
        membership,
        feature="requirements",
        task="requirements_section",
        system=prompts.REQUIREMENTS_SECTION,
        prompt=prompt,
        schema=schema,
        context={"text": req.input_text, "section": section},
        what=f"{schemas.REQUIREMENT_SECTION_LABELS[section].lower()} section",
    )
    req.analysis = {**req.analysis, section: _with_ids(section, result.data[section])}
    req.decisions = {k: v for k, v in req.decisions.items() if k != section}
    req.provider, req.model_name, req.is_demo = result.provider, result.model[:60], result.is_demo
    req.save(update_fields=["analysis", "decisions", "provider", "model_name", "is_demo", "updated_at"])
    return req


def update_section(req, *, section, value):
    _editable(req)
    _check_section(section)
    schemas.validate({section: _strip_ids(value)}, schemas.requirement_section_schema(section), what="edited section")
    old = req.analysis.get(section)
    keep = {i.get("id") for i in old if isinstance(i, dict)} if isinstance(old, list) else None
    req.analysis = {**req.analysis, section: _with_ids(section, value, keep=keep)}
    if isinstance(value, list):
        new_ids = {i["id"] for i in req.analysis[section] if isinstance(i, dict)}
        kept = {k: v for k, v in req.decisions.get(section, {}).items() if k in new_ids}
        req.decisions = {**req.decisions, section: kept} if kept else {k: v for k, v in req.decisions.items() if k != section}
    req.save(update_fields=["analysis", "decisions", "updated_at"])
    return req


def _item_ids(req, section):
    items = req.analysis.get(section) or []
    return [i["id"] if isinstance(i, dict) else str(n) for n, i in enumerate(items)]


def set_decision(req, *, section, item_id, decision):
    _editable(req)
    if section not in schemas.ITEM_SECTIONS:
        raise ServiceError("Items in this section can't be accepted or rejected one by one.", code="unknown_section")
    if item_id not in _item_ids(req, section):
        raise ServiceError("That item isn't in this section any more.", code="unknown_item")
    section_decisions = dict(req.decisions.get(section, {}))
    if decision in (None, "", "clear"):
        section_decisions.pop(item_id, None)
    elif decision in ("accepted", "rejected"):
        section_decisions[item_id] = decision
    else:
        raise ServiceError("Use accepted, rejected or clear.", code="bad_decision")
    req.decisions = {**req.decisions, section: section_decisions}
    req.save(update_fields=["decisions", "updated_at"])
    return req


def kept_items(req, section):
    """Items not rejected. Undecided items count as kept."""
    rejected = {k for k, v in req.decisions.get(section, {}).items() if v == "rejected"}
    items = req.analysis.get(section) or []
    return [i for n, i in enumerate(items) if (i["id"] if isinstance(i, dict) else str(n)) not in rejected]


def _phase_end_weeks(phases):
    out, week = {}, 0
    for p in phases:
        week += max(1, round(float(p.get("duration_weeks_estimate") or 1)))
        out[p["name"].strip().lower()] = week
    return out


def _project_description(req):
    overview = req.analysis.get("overview") or {}
    lines = [overview.get("summary", "").strip(), "", "Functional requirements:"]
    for fr in kept_items(req, "functional_requirements"):
        lines.append(f"- {fr['title']} ({fr['priority']}): {fr['description']}")
    stack = kept_items(req, "tech_stack")
    if stack:
        lines += ["", "Technology:"] + [f"- {t['layer']}: {t['choice']}" for t in stack]
    lines += ["", "Created from an AI requirement analysis" + (" (demo mode)." if req.is_demo else ".")]
    return "\n".join(lines).strip()[:10000]


@transaction.atomic
def convert_requirement(
    req, *, membership, request=None, confirm=False, name="", client=None, start_date=None, due_date=None,
    include_milestones=True, include_tasks=True, key="",
):
    _need_confirm(confirm)
    if access.is_client(membership) or not membership.has_perm("projects.create"):
        raise ServiceError("Only the team can turn an analysis into a project.", code="forbidden", status_code=403)
    req = ProjectRequirement.objects.select_for_update().get(pk=req.pk)
    _editable(req)
    client = client if client is not None else req.client
    if client is not None and client.organization_id != membership.organization_id:
        raise ServiceError("That client belongs to another workspace.", code="wrong_workspace")
    project = project_services.create_project(
        membership=membership,
        request=request,
        name=(name or req.title)[:160],
        key=key,
        client=client,
        description=_project_description(req),
        start_date=start_date,
        due_date=due_date,
    )
    ends = _phase_end_weeks(kept_items(req, "phases"))
    by_phase = {}
    if include_milestones:
        for m in kept_items(req, "milestones"):
            week = ends.get(m["phase"].strip().lower())
            due = start_date + timedelta(weeks=week) if start_date and week else None
            ms = project_services.create_milestone(
                project=project, membership=membership, title=m["title"][:160], description=m["description"], due_date=due
            )
            by_phase.setdefault(m["phase"].strip().lower(), ms)
    created_tasks = 0
    if include_tasks:
        for t in kept_items(req, "tasks"):
            project_services.create_task(
                project=project,
                membership=membership,
                title=t["title"][:240],
                description=f"Module: {t['module']}\nPhase: {t['phase']}\nEstimate is a rough AI suggestion.",
                priority=t["priority"],
                estimate_hours=Decimal(str(round(float(t["estimate_hours"]), 1))) if t.get("estimate_hours") else None,
                milestone=by_phase.get(t["phase"].strip().lower()),
                labels=[t["module"][:40]] if t.get("module") else [],
                status=Task.Status.BACKLOG,
            )
            created_tasks += 1
    req.status = ProjectRequirement.Status.CONVERTED
    req.converted_project = project
    req.save(update_fields=["status", "converted_project", "updated_at"])
    audit.record(
        "ai.requirements.converted", request=request, organization=membership.organization, target=project,
        requirement=str(req.pk), tasks=created_tasks,
    )
    return project


def share_requirement(req, *, membership, request=None):
    """A client sends their analysis to the team as a new-project request."""
    if not access.is_client(membership):
        raise ServiceError("Only clients share analyses with the team.", code="forbidden", status_code=403)
    _editable(req)
    if req.status == ProjectRequirement.Status.SHARED:
        raise ServiceError("You already shared this analysis.", code="already_shared")
    client = req.client or clients_for_portal_user(membership).first()
    if client is None:
        raise ServiceError("Your account isn't linked to a client yet.", code="no_client")
    summary = (req.analysis.get("overview") or {}).get("summary", "")
    cr = submit_request(
        membership=membership,
        client=client,
        request=request,
        kind=ClientRequest.Kind.PROJECT,
        title=req.title[:200],
        description=f"{req.input_text}\n\nAI summary: {summary}"[:10000],
    )
    req.status = ProjectRequirement.Status.SHARED
    req.client = client
    req.client_request = cr
    req.save(update_fields=["status", "client", "client_request", "updated_at"])
    return req


# --- project planner ----------------------------------------------------------
def _team(membership):
    rows = workload_rows(membership.organization_id)
    return [
        {"user_id": r["user"]["id"], "name": r["user"]["full_name"], "role": r["role_name"], "skills": r["skills"],
         "open_hours": r["open_hours"], "weekly_capacity_hours": r["weekly_capacity_hours"]}
        for r in rows
    ]


def plan_queryset(membership):
    return ProjectPlan.objects.filter(organization_id=membership.organization_id).select_related(
        "project", "applied_project", "created_by"
    )


def generate_plan(*, membership, inputs, project=None, requirement=None, request=None):
    if access.is_client(membership):
        raise ServiceError("Clients can't use the planner.", code="forbidden", status_code=403)
    if project is not None and not access.visible_projects(membership).filter(pk=project.pk).exists():
        raise ServiceError("Project not found.", code="not_found", status_code=404)
    if requirement is not None and not requirement_queryset(membership).filter(pk=requirement.pk).exists():
        raise ServiceError("Analysis not found.", code="not_found", status_code=404)
    text = " ".join(str(inputs.get(k) or "") for k in ("description", "requirements")).strip()
    if requirement is not None and not inputs.get("requirements"):
        inputs["requirements"] = requirement.input_text
        text += " " + requirement.input_text
    if len(text) < 20:
        raise ServiceError("Describe the project in a few sentences first.", code="too_short")
    if len(text) > MAX_INPUT:
        raise ServiceError(f"Keep the description under {MAX_INPUT} characters.", code="too_long")
    team = _team(membership)
    facts = {
        "team_size": inputs.get("team_size"),
        "skills_needed": inputs.get("skills") or [],
        "budget": f"{inputs['budget']} {inputs.get('currency') or ''}".strip() if inputs.get("budget") else None,
        "deadline": inputs.get("deadline"),
        "start_date": inputs.get("start_date") or timezone.localdate().isoformat(),
        "available_people": [{"role": t["role"], "skills": t["skills"]} for t in team],
    }
    prompt = (
        f"Plan this project.\n{_tag('client_text', inputs.get('description'))}\n"
        f"{_tag('client_text', inputs.get('requirements'))}\n{_tag('project_facts', json.dumps(facts, ensure_ascii=False))}"
    )
    result = usage.generate(
        membership, feature="planner", task="plan", system=prompts.PLANNER, prompt=prompt,
        schema=schemas.PROJECT_PLAN, context={"inputs": inputs}, what="project plan",
    )
    plan = ProjectPlan.objects.create(
        organization_id=membership.organization_id,
        project=project,
        requirement=requirement,
        title=(inputs.get("title") or (project.name if project else "") or "Project plan")[:200],
        inputs=inputs,
        plan=result.data,
        created_by=membership.user,
        **_ai_fields(result),
    )
    audit.record("ai.plan.generated", request=request, organization=membership.organization, target=plan, demo=result.is_demo)
    return plan


def suggest_assignees(plan, org_id):
    """Who could take each task, from skills and current open hours. These are
    suggestions only; nobody is assigned until the plan is applied."""
    rows = workload_rows(org_id)
    out = {}
    for t in plan.plan.get("tasks", []):
        wanted = {s.lower() for s in t.get("skills") or []} | {w.lower() for w in t.get("role", "").split()}
        best = None
        for r in rows:
            have = {s.lower() for s in r["skills"] or []}
            score = len(wanted & have)
            if score == 0:
                continue
            load = r["load_percent"] if r["load_percent"] is not None else r["open_hours"]
            key = (-score, load)
            if best is None or key < best[0]:
                best = (key, r, sorted(wanted & have))
        if best:
            _, r, match = best
            out[t["key"]] = {
                "user_id": r["user"]["id"],
                "name": r["user"]["full_name"],
                "reason": f"Skills: {', '.join(match)}. Open work: {r['open_hours']:g} h.",
            }
    return out


@transaction.atomic
def apply_plan(
    plan, *, membership, request=None, confirm=False, project=None, name="", client=None, start_date=None,
    assignments=None, key="",
):
    _need_confirm(confirm)
    plan = ProjectPlan.objects.select_for_update().get(pk=plan.pk)
    if plan.status != ProjectPlan.Status.DRAFT:
        raise ServiceError("This plan was already applied or discarded.", code="not_draft", status_code=409)
    start = start_date or timezone.localdate()
    if project is not None:
        if not access.can_manage_project(membership, project):
            raise ServiceError("You can't change that project.", code="forbidden", status_code=403)
    else:
        if access.is_client(membership) or not membership.has_perm("projects.create"):
            raise ServiceError("You can't create projects.", code="forbidden", status_code=403)
        if client is not None and client.organization_id != membership.organization_id:
            raise ServiceError("That client belongs to another workspace.", code="wrong_workspace")
        weeks = max([m.get("week_estimate", 0) for m in plan.plan.get("milestones", [])] or [0])
        project = project_services.create_project(
            membership=membership, request=request, name=(name or plan.title)[:160], key=key, client=client,
            description=plan.plan.get("summary", "")[:10000], start_date=start,
            due_date=start + timedelta(weeks=weeks) if weeks else None,
        )
    users = {}
    for task_key, user_id in (assignments or {}).items():
        if not user_id:
            continue
        m = OrganizationMembership.objects.filter(
            organization_id=membership.organization_id, user_id=user_id, status=OrganizationMembership.Status.ACTIVE
        ).select_related("user").first()
        if m is None:
            raise ServiceError("Someone you picked isn't an active member of this workspace.", code="not_member")
        users[task_key] = m.user
    milestones = {}
    for m in plan.plan.get("milestones", []):
        ms = project_services.create_milestone(
            project=project, membership=membership, title=m["title"][:160],
            due_date=start + timedelta(weeks=m["week_estimate"]) if m.get("week_estimate") else None,
        )
        milestones.setdefault(m["phase"].strip().lower(), ms)
    titles = {t["key"]: t["title"] for t in plan.plan.get("tasks", [])}
    for t in plan.plan.get("tasks", []):
        deps = [f"{d} {titles[d]}" for d in t.get("depends_on") or [] if d in titles]
        desc = [f"Plan step {t['key']}. Role: {t['role']}.", f"Skills: {', '.join(t['skills'])}." if t.get("skills") else ""]
        if deps:
            desc.append("Depends on: " + "; ".join(deps) + ".")
        desc.append(f"Estimate: about {t['estimate_days']:g} person-days (AI estimate).")
        project_services.create_task(
            project=project, membership=membership, title=t["title"][:240], description="\n".join(d for d in desc if d),
            priority=t["priority"], estimate_hours=Decimal(str(round(float(t["estimate_days"]) * 8, 1))),
            milestone=milestones.get(t["phase"].strip().lower()), assignee=users.get(t["key"]),
            labels=[t["phase"][:40]], status=Task.Status.BACKLOG,
        )
    plan.status = ProjectPlan.Status.APPLIED
    plan.applied_project = project
    plan.applied_at = timezone.now()
    plan.save(update_fields=["status", "applied_project", "applied_at", "updated_at"])
    audit.record("ai.plan.applied", request=request, organization=membership.organization, target=project, plan=str(plan.pk))
    return project


def discard_plan(plan):
    if plan.status != ProjectPlan.Status.DRAFT:
        raise ServiceError("Only a draft plan can be discarded.", code="not_draft", status_code=409)
    plan.status = ProjectPlan.Status.DISCARDED
    plan.save(update_fields=["status", "updated_at"])
    return plan


# --- communication ------------------------------------------------------------
def project_facts(membership, project):
    """What a message may say about a project, read through the same access
    rules as the rest of the app. Internal-only details are left out."""
    tasks = access.visible_tasks(membership).filter(project=project)
    total = tasks.count()
    done = tasks.filter(status=Task.Status.DONE).count()
    today = timezone.localdate()
    recent = tasks.filter(status=Task.Status.DONE, completed_at__gte=timezone.now() - timedelta(days=14)).order_by("-completed_at")
    nxt = project.milestones.filter(status=Milestone.Status.OPEN).order_by("due_date", "position").first()
    return {
        "name": project.name,
        "status": project.get_status_display(),
        "due_date": project.due_date.isoformat() if project.due_date else None,
        "total": total,
        "done": done,
        "progress": round(100 * done / total) if total else 0,
        "overdue": tasks.exclude(status=Task.Status.DONE).filter(due_date__lt=today).count(),
        "in_progress": [t.title for t in tasks.filter(status=Task.Status.IN_PROGRESS)[:6]],
        "done_recent": [t.title for t in recent[:6]],
        "next_milestone": {"title": nxt.title, "due_date": nxt.due_date.isoformat() if nxt.due_date else None} if nxt else None,
    }


def draft_queryset(membership):
    return CommunicationDraft.objects.filter(organization_id=membership.organization_id, created_by=membership.user).select_related(
        "project", "client"
    )


def generate_draft(
    *, membership, kind, tone, project=None, client=None, recipient_name="", instructions="", source_text="", request=None,
):
    if access.is_client(membership):
        raise ServiceError("Clients can't use communication drafts.", code="forbidden", status_code=403)
    if project is not None and not access.visible_projects(membership).filter(pk=project.pk).exists():
        raise ServiceError("Project not found.", code="not_found", status_code=404)
    if client is not None and client.organization_id != membership.organization_id:
        raise ServiceError("Client not found.", code="not_found", status_code=404)
    if kind in ("rewrite", "meeting_notes") and len((source_text or "").strip()) < 10:
        raise ServiceError("Paste the text to work from first.", code="too_short")
    if kind not in ("rewrite", "meeting_notes") and not project and not (instructions or "").strip():
        raise ServiceError("Pick a project or say what the message should cover.", code="too_short")
    if len(instructions or "") + len(source_text or "") > MAX_INPUT:
        raise ServiceError(f"Keep the text under {MAX_INPUT} characters.", code="too_long")
    client = client or (project.client if project else None)
    recipient = recipient_name or (client.name if client else "")
    facts = project_facts(membership, project) if project else None
    sender = membership.user.full_name
    ctx = {
        "kind": kind, "tone": tone, "project": facts, "recipient_name": recipient, "sender_name": sender,
        "instructions": instructions, "source_text": source_text,
    }
    label = dict(CommunicationDraft.Kind.choices)[kind]
    prompt = f"Write a {label.lower()} in a {tone} tone.\nRecipient: {recipient or 'not given'}\nSender: {sender}\n"
    if facts:
        prompt += _tag("project_facts", json.dumps(facts, ensure_ascii=False)) + "\n"
    if instructions:
        prompt += "What it should cover:\n" + _tag("notes", instructions) + "\n"
    if source_text:
        prompt += _tag("source_text", source_text) + "\n"
    result = usage.generate(
        membership, feature="communication", task="communication", system=prompts.COMMUNICATION, prompt=prompt,
        schema=schemas.COMMUNICATION, context=ctx, what="draft",
    )
    return CommunicationDraft.objects.create(
        organization_id=membership.organization_id, project=project, client=client, kind=kind, tone=tone,
        inputs={"recipient_name": recipient, "instructions": instructions, "source_text": source_text},
        subject=result.data["subject"][:200], body=result.data["body"], key_points=result.data["key_points"],
        created_by=membership.user, **_ai_fields(result),
    )


def update_draft(draft, **changes):
    for field in ("subject", "body"):
        if field in changes:
            setattr(draft, field, changes[field])
    # An edit after approval needs a fresh approval.
    draft.status = CommunicationDraft.Status.DRAFT
    draft.approved_by, draft.approved_at = None, None
    draft.save()
    return draft


def approve_draft(draft, *, membership, request=None):
    if not draft.body.strip():
        raise ServiceError("The message is empty.", code="empty")
    draft.status = CommunicationDraft.Status.APPROVED
    draft.approved_by = membership.user
    draft.approved_at = timezone.now()
    draft.save(update_fields=["status", "approved_by", "approved_at", "updated_at"])
    audit.record("ai.draft.approved", request=request, organization=membership.organization, target=draft)
    return draft

