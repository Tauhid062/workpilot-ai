"""Bug reports: who may change what, the status rules, similar-bug search and
the AI helpers. Every rule is checked here, on the server."""
import json
import re

from django.db import transaction
from django.db.models import Avg, Count, F
from django.utils import timezone

from apps.ai_assistant import usage
from apps.core import audit
from apps.core.exceptions import ServiceError
from apps.core.uploads import validate_image
from apps.notifications.models import Notification
from apps.notifications.services import notify
from apps.organizations.models import OrganizationMembership
from apps.projects import access
from apps.projects.models import Project

from . import prompts, schemas
from .models import BugActivity, BugAttachment, BugReport

S = BugReport.Status
TRANSITIONS = {
    S.OPEN: {S.ASSIGNED, S.IN_PROGRESS, S.CLOSED},
    S.ASSIGNED: {S.OPEN, S.IN_PROGRESS, S.CLOSED},
    S.IN_PROGRESS: {S.ASSIGNED, S.FIXED},
    S.FIXED: {S.RETESTING, S.CLOSED, S.REOPENED},
    S.RETESTING: {S.CLOSED, S.REOPENED},
    S.CLOSED: {S.REOPENED},
    S.REOPENED: {S.ASSIGNED, S.IN_PROGRESS, S.CLOSED},
}
# What the assigned developer may do without bugs.manage.
ASSIGNEE_MOVES = {(S.ASSIGNED, S.IN_PROGRESS), (S.REOPENED, S.IN_PROGRESS), (S.IN_PROGRESS, S.FIXED)}
REOPEN_FROM = {S.FIXED, S.RETESTING, S.CLOSED}
OPEN_STATES = [S.OPEN, S.ASSIGNED, S.IN_PROGRESS, S.REOPENED, S.FIXED, S.RETESTING]
DETAIL_FIELDS = ("title", "description", "steps_to_reproduce", "expected_result", "actual_result", "environment")
MAX_ATTACHMENTS = 10
MAX_AI_INPUT = 8000


def visible_bugs(membership):
    if access.is_client(membership) or not (membership.has_perm("bugs.report") or membership.has_perm("bugs.manage")):
        return BugReport.objects.none()
    return BugReport.objects.filter(
        organization_id=membership.organization_id, project__in=access.visible_projects(membership)
    )


def _project_for(membership, project):
    if not access.visible_projects(membership).filter(pk=project.pk).exists():
        raise ServiceError("Project not found.", code="not_found", status_code=404)
    return project


def _check_assignee(membership, project, user):
    if user is None:
        return
    member = (
        OrganizationMembership.objects.filter(
            organization_id=membership.organization_id, user=user, status=OrganizationMembership.Status.ACTIVE
        )
        .select_related("role")
        .first()
    )
    if member is None or access.is_client(member):
        raise ServiceError("Bugs can only be assigned to team members of this workspace.", code="bad_assignee")
    if not access.visible_projects(member).filter(pk=project.pk).exists():
        raise ServiceError("That person isn't on this project.", code="bad_assignee")


def _log(bug, actor, verb, **meta):
    BugActivity.objects.create(bug=bug, actor=actor, verb=verb, meta=meta)


def _link(bug):
    return f"/app/bugs?bug={bug.pk}"


@transaction.atomic
def create_bug(*, membership, project, request=None, assignee=None, task=None, **fields):
    _project_for(membership, project)
    if task is not None and task.project_id != project.pk:
        raise ServiceError("That task belongs to another project.", code="bad_task")
    if assignee is not None and not membership.has_perm("bugs.manage"):
        raise ServiceError("Only people who manage bugs can assign them.", code="forbidden", status_code=403)
    _check_assignee(membership, project, assignee)
    if not membership.has_perm("bugs.manage"):
        fields.pop("priority", None)  # reporters suggest severity; triage sets priority
    Project.objects.select_for_update().filter(pk=project.pk).first()  # one numbering at a time
    last = BugReport.all_objects.filter(project=project).order_by("-number").values_list("number", flat=True).first()
    number = (last or 0) + 1
    bug = BugReport.objects.create(
        organization_id=membership.organization_id, project=project, task=task, number=number,
        reporter=membership.user, assignee=assignee, status=S.ASSIGNED if assignee else S.OPEN, **fields,
    )
    _log(bug, membership.user, "created")
    audit.record("bug.created", request=request, organization=membership.organization, target=bug)
    if assignee:
        _notify_assigned(bug, membership.user)
    triage = [u for u in _managers(bug) if u != membership.user.pk]
    if bug.severity in (BugReport.Severity.CRITICAL, BugReport.Severity.HIGH) and triage:
        notify(organization_id=bug.organization_id, users=triage, kind=Notification.Kind.BUG,
               title=f"{bug.get_severity_display()} bug reported: {bug.code}", body=bug.title, link=_link(bug))
    return bug


def _managers(bug):
    from apps.notifications.services import members_with_perm

    ids = set(members_with_perm(bug.organization_id, "bugs.manage"))
    if bug.project.lead_id:
        ids.add(bug.project.lead_id)
    return list(ids)


def _notify_assigned(bug, actor):
    if bug.assignee_id and bug.assignee_id != getattr(actor, "pk", None):
        notify(organization_id=bug.organization_id, users=[bug.assignee_id], kind=Notification.Kind.BUG,
               title=f"Bug assigned to you: {bug.code}", body=bug.title, link=_link(bug))


def can_edit_details(membership, bug):
    return membership.has_perm("bugs.manage") or bug.reporter_id == membership.user_id


@transaction.atomic
def update_bug(bug, *, membership, request=None, **changes):
    manage = membership.has_perm("bugs.manage")
    if not manage:
        blocked = {k for k in changes if k not in DETAIL_FIELDS and k != "severity"}
        if blocked:
            raise ServiceError("Only people who manage bugs can change " + ", ".join(sorted(blocked)) + ".",
                               code="forbidden", status_code=403)
        if not can_edit_details(membership, bug):
            raise ServiceError("Only the reporter or a bug manager can edit this bug.", code="forbidden", status_code=403)
    if "assignee" in changes:
        _check_assignee(membership, bug.project, changes["assignee"])
    if "task" in changes and changes["task"] is not None and changes["task"].project_id != bug.project_id:
        raise ServiceError("That task belongs to another project.", code="bad_task")
    if "duplicate_of" in changes and changes["duplicate_of"] is not None:
        dup = changes["duplicate_of"]
        if dup.pk == bug.pk or dup.project_id != bug.project_id:
            raise ServiceError("A bug can only be a duplicate of another bug in the same project.", code="bad_duplicate")
    old_assignee = bug.assignee_id
    changed = []
    for key, value in changes.items():
        if getattr(bug, key) != value:
            setattr(bug, key, value)
            changed.append(key)
    if not changed:
        return bug
    if "assignee" in changed and bug.assignee_id and bug.status in (S.OPEN, S.REOPENED):
        bug.status = S.ASSIGNED
        changed.append("status")
    if "assignee" in changed and not bug.assignee_id and bug.status == S.ASSIGNED:
        bug.status = S.OPEN
        changed.append("status")
    bug.save()
    _log(bug, membership.user, "updated", fields=sorted(set(changed)))
    audit.record("bug.updated", request=request, organization=membership.organization, target=bug, fields=sorted(set(changed)))
    if "assignee" in changed and bug.assignee_id != old_assignee:
        _notify_assigned(bug, membership.user)
    return bug


def allowed_moves(membership, bug):
    targets = set(TRANSITIONS.get(bug.status, set()))
    if membership.has_perm("bugs.manage"):
        return targets
    allowed = set()
    if bug.assignee_id == membership.user_id:
        allowed |= {t for t in targets if (bug.status, t) in ASSIGNEE_MOVES}
    if bug.reporter_id == membership.user_id and bug.status in REOPEN_FROM:
        allowed.add(S.REOPENED)
    return allowed


@transaction.atomic
def change_status(bug, *, membership, status, resolution="", request=None):
    if status not in TRANSITIONS.get(bug.status, set()):
        raise ServiceError(
            f"A bug can't go from {bug.get_status_display()} to {S(status).label}.", code="bad_transition"
        )
    if status not in allowed_moves(membership, bug):
        raise ServiceError("You can't make this change on this bug.", code="forbidden", status_code=403)
    if status == S.ASSIGNED and not bug.assignee_id:
        raise ServiceError("Pick who the bug is assigned to first.", code="needs_assignee")
    if status == S.FIXED and not (resolution or bug.resolution).strip():
        raise ServiceError("Say briefly what was fixed.", code="needs_resolution")
    old = bug.status
    bug.status = status
    if resolution:
        bug.resolution = resolution
    now = timezone.now()
    if status == S.FIXED:
        bug.fixed_at = now
    if status == S.CLOSED:
        bug.closed_at = now
    if status == S.REOPENED:
        bug.closed_at = None
        bug.fixed_at = None
    bug.save()
    _log(bug, membership.user, "status", old=old, new=status)
    audit.record("bug.status", request=request, organization=membership.organization, target=bug, old=old, new=status)
    actor = membership.user.pk
    if status in (S.FIXED, S.CLOSED) and bug.reporter_id and bug.reporter_id != actor:
        notify(organization_id=bug.organization_id, users=[bug.reporter_id], kind=Notification.Kind.BUG,
               title=f"{bug.code} is {S(status).label.lower()}", body=bug.title, link=_link(bug))
    if status == S.REOPENED and bug.assignee_id and bug.assignee_id != actor:
        notify(organization_id=bug.organization_id, users=[bug.assignee_id], kind=Notification.Kind.BUG,
               title=f"{bug.code} was reopened", body=bug.title, link=_link(bug))
    return bug


def delete_bug(bug, *, membership, request=None):
    if not membership.has_perm("bugs.manage"):
        raise ServiceError("Only people who manage bugs can delete them.", code="forbidden", status_code=403)
    bug.soft_delete()
    audit.record("bug.deleted", request=request, organization=membership.organization, target=bug)


def add_attachment(bug, *, membership, upload, request=None):
    if not (can_edit_details(membership, bug) or bug.assignee_id == membership.user_id):
        raise ServiceError("Only the reporter, the assignee or a bug manager can attach files.", code="forbidden", status_code=403)
    if bug.attachments.count() >= MAX_ATTACHMENTS:
        raise ServiceError(f"A bug can have at most {MAX_ATTACHMENTS} screenshots.", code="too_many_files")
    ext = validate_image(upload)
    name = re.sub(r"[^\w.\- ]", "_", upload.name or "screenshot")[:150]
    upload.name = f"screenshot.{ext}"
    att = BugAttachment.objects.create(bug=bug, file=upload, original_name=name, size=upload.size, uploaded_by=membership.user)
    _log(bug, membership.user, "attachment", name=name)
    return att


def delete_attachment(att, *, membership):
    if not (membership.has_perm("bugs.manage") or att.uploaded_by_id == membership.user_id):
        raise ServiceError("Only the uploader or a bug manager can remove this file.", code="forbidden", status_code=403)
    att.file.delete(save=False)
    att.delete()


# --- similar bugs ----------------------------------------------------------------
STOP = set("a an and are as at be but by for from has have i if in into is it its of on or so that the their then there this to "
           "was we were when which while with you your not no can cant can't does doesnt doesn't after before".split())


def _words(text):
    return {w for w in re.findall(r"[a-z0-9]+", (text or "").lower()) if len(w) > 2 and w not in STOP}


def similar_bugs(membership, *, project, title, description="", exclude=None, limit=5):
    """Plain word-overlap search over this project's bugs that aren't closed.
    It finds likely duplicates; a person decides."""
    _project_for(membership, project)
    target_title, target_all = _words(title), _words(f"{title} {description}")
    if not target_all:
        return []
    qs = visible_bugs(membership).filter(project=project).exclude(status=S.CLOSED).select_related("project")
    if exclude is not None:
        qs = qs.exclude(pk=exclude.pk)
    scored = []
    for bug in qs[:500]:
        bt, ba = _words(bug.title), _words(f"{bug.title} {bug.description}")
        if not ba:
            continue
        title_score = len(target_title & bt) / max(len(target_title | bt), 1)
        all_score = len(target_all & ba) / max(len(target_all | ba), 1)
        score = round(0.6 * title_score + 0.4 * all_score, 3)
        if score >= 0.2:
            scored.append((score, bug))
    scored.sort(key=lambda x: -x[0])
    return [{"bug": b, "score": sc} for sc, b in scored[:limit]]


# --- AI ---------------------------------------------------------------------------
def _tag(name, text):
    return f"<{name}>\n{(text or '').strip()}\n</{name}>"


def assist(membership, *, project, title, description="", steps="", expected="", actual="", environment=""):
    _project_for(membership, project)
    if not (membership.has_perm("bugs.report") or membership.has_perm("bugs.manage")):
        raise ServiceError("You can't report bugs in this workspace.", code="forbidden", status_code=403)
    text = "\n".join([title, description, steps, expected, actual, environment])
    if len(title.strip()) < 3:
        raise ServiceError("Give the bug a short title first.", code="too_short")
    if len(text) > MAX_AI_INPUT:
        raise ServiceError(f"Keep the bug report under {MAX_AI_INPUT} characters.", code="too_long")
    ctx = {"project": project.name, "title": title, "description": description, "steps": steps,
           "expected": expected, "actual": actual, "environment": environment}
    prompt = (
        f"Project: {project.name}\nImprove this bug report.\n"
        + _tag("client_text", json.dumps({k: v for k, v in ctx.items() if k != "project"}, ensure_ascii=False))
    )
    result = usage.generate(
        membership, feature="qa", task="bug_assist", system=prompts.BUG_ASSIST, prompt=prompt,
        schema=schemas.BUG_ASSIST, context=ctx, what="bug suggestions",
    )
    similar = similar_bugs(membership, project=project, title=title, description=description)
    return result, similar


def qa_facts(membership, project):
    bugs = visible_bugs(membership).filter(project=project)
    by_status = dict(bugs.values_list("status").annotate(n=Count("id")).values_list("status", "n"))
    open_qs = bugs.filter(status__in=OPEN_STATES)
    by_sev = dict(open_qs.values_list("severity").annotate(n=Count("id")).values_list("severity", "n"))
    fixed = bugs.filter(fixed_at__isnull=False)
    avg = fixed.aggregate(d=Avg(F("fixed_at") - F("created_at")))["d"]
    reopened = BugActivity.objects.filter(bug__in=bugs, verb="status", meta__new=S.REOPENED).count()
    oldest = list(open_qs.order_by("created_at").values_list("project__key", "number", "title", "severity")[:5])
    return {
        "project": project.name,
        "total": bugs.count(),
        "open": open_qs.count(),
        "by_status": {k: by_status.get(k, 0) for k in S.values},
        "open_by_severity": {k: by_sev.get(k, 0) for k in BugReport.Severity.values},
        "unassigned_open": open_qs.filter(assignee__isnull=True).count(),
        "awaiting_retest": by_status.get(S.FIXED, 0) + by_status.get(S.RETESTING, 0),
        "reopen_events": reopened,
        "avg_days_to_fix": round(avg.total_seconds() / 86400, 1) if avg else None,
        "oldest_open": [{"code": f"{k}-B{n}", "title": t, "severity": s} for k, n, t, s in oldest],
    }


def qa_summary(membership, *, project):
    _project_for(membership, project)
    facts = qa_facts(membership, project)
    prompt = "Write a QA summary from these real numbers.\n" + _tag("project_facts", json.dumps(facts, ensure_ascii=False))
    result = usage.generate(
        membership, feature="qa", task="qa_summary", system=prompts.QA_SUMMARY, prompt=prompt,
        schema=schemas.QA_SUMMARY, context=facts, what="QA summary",
    )
    return facts, result
