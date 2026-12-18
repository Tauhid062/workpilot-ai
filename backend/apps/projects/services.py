"""Business rules for projects, milestones, tasks, subtasks and comments."""
import re

from django.db import transaction
from django.db.models import Max
from django.utils import timezone

from apps.core import audit, rbac
from apps.core.exceptions import ServiceError
from apps.organizations.models import OrganizationMembership

from . import access
from .models import ActivityLog, Milestone, Project, ProjectMember, SubTask, Task, TaskComment

POSITION_GAP = 1024.0


def _tell(task, users, *, title, body, kind):
    from apps.notifications.models import Notification
    from apps.notifications.services import notify

    team = OrganizationMembership.objects.filter(
        organization_id=task.organization_id, user_id__in=[u for u in users if u], status=OrganizationMembership.Status.ACTIVE
    ).exclude(role__key=rbac.CLIENT).values_list("user_id", flat=True)
    notify(organization_id=task.organization_id, users=list(team), kind=getattr(Notification.Kind, kind),
           title=title, body=body, link=f"/app/tasks?task={task.pk}")


def _emit(event, project, actor, key=None, **objects):
    from apps.workflows import events

    events.emit(event, organization_id=project.organization_id, objects={**objects, "project": project}, actor=actor, key=key)


def _task_done_event(task, actor):
    stamp = task.completed_at.isoformat() if task.completed_at else ""
    _emit("task.completed", task.project, actor, key=f"task.completed:{task.pk}:{stamp}", task=task)


def _log(project, *, actor, verb, task=None, field="", from_value="", to_value="", internal=False):
    return ActivityLog.objects.create(
        organization_id=project.organization_id,
        project=project,
        task=task,
        actor=actor,
        verb=verb,
        field=field,
        from_value=str(from_value or "")[:255],
        to_value=str(to_value or "")[:255],
        is_internal=internal,
    )


def _display(value):
    if value is None:
        return ""
    for attr in ("full_name", "title", "name"):
        if hasattr(value, attr):
            return getattr(value, attr)
    return str(value)


def _require_team_member(org, user, *, allow_client=False):
    """The user must be an active member of the workspace (and not a client
    unless allowed) to be assigned work or added to a project."""
    if user is None:
        return
    m = (
        OrganizationMembership.objects.select_related("role")
        .filter(organization=org, user=user, status=OrganizationMembership.Status.ACTIVE)
        .first()
    )
    if m is None:
        raise ServiceError("That person isn't an active member of this workspace.", code="not_member")
    if not allow_client and m.role.key == rbac.CLIENT:
        raise ServiceError("Clients can't be assigned to project work.", code="client_not_allowed")


def _check_client(org, client):
    if client is not None and client.organization_id != org.id:
        raise ServiceError("That client belongs to another workspace.", code="wrong_workspace")


def suggest_key(name: str, org) -> str:
    words = re.findall(r"[A-Za-z0-9]+", name.upper())
    base = "".join(w[0] for w in words)[:4] if len(words) > 1 else (words[0][:4] if words else "PRJ")
    base = base or "PRJ"
    key, n = base, 2
    while Project.objects.filter(organization=org, key=key).exists():
        key = f"{base[:4]}{n}"
        n += 1
    return key


# --- projects -----------------------------------------------------------------
@transaction.atomic
def create_project(*, membership, request=None, member_ids=(), **fields):
    from apps.billing import limits

    org = membership.organization
    if fields.get("status") not in ("completed", "cancelled"):
        limits.check(org, "projects")
    _check_client(org, fields.get("client"))
    _require_team_member(org, fields.get("lead"))
    key = (fields.pop("key", "") or "").upper() or suggest_key(fields["name"], org)
    if Project.objects.filter(organization=org, key=key).exists():
        raise ServiceError(f"Another project already uses the key {key}.", code="duplicate_key")
    project = Project.objects.create(organization=org, key=key, created_by=membership.user, **fields)
    # The creator always keeps access to what they made.
    people = {membership.user_id: ProjectMember.Role.LEAD if project.lead_id is None else ProjectMember.Role.MEMBER}
    if project.lead_id:
        people[project.lead_id] = ProjectMember.Role.LEAD
    for uid in member_ids:
        people.setdefault(uid, ProjectMember.Role.MEMBER)
    for uid, role in people.items():
        from django.contrib.auth import get_user_model

        user = get_user_model().objects.filter(pk=uid).first()
        _require_team_member(org, user)
        ProjectMember.objects.create(project=project, user=user, role=role)
    _log(project, actor=membership.user, verb="project.created", to_value=project.name)
    audit.record("project.created", request=request, organization=org, target=project)
    _emit("project.created", project, membership.user)
    return project


TRACKED_PROJECT_FIELDS = ("name", "status", "priority", "start_date", "due_date", "client", "lead", "budget")


@transaction.atomic
def update_project(project, *, membership, request=None, **changes):
    org = project.organization
    if "client" in changes:
        _check_client(org, changes["client"])
    if "lead" in changes:
        _require_team_member(org, changes["lead"])
    if "key" in changes:
        changes["key"] = changes["key"].upper()
        if Project.objects.filter(organization=org, key=changes["key"]).exclude(pk=project.pk).exists():
            raise ServiceError(f"Another project already uses the key {changes['key']}.", code="duplicate_key")
    for field, value in changes.items():
        old = getattr(project, field)
        if old == value:
            continue
        setattr(project, field, value)
        if field in TRACKED_PROJECT_FIELDS:
            _log(
                project,
                actor=membership.user,
                verb="project.updated",
                field=field,
                from_value=_display(old),
                to_value=_display(value),
                internal=field == "budget",
            )
    if changes.get("status") == Project.Status.COMPLETED and project.completed_at is None:
        project.completed_at = timezone.now()
    elif "status" in changes and changes["status"] != Project.Status.COMPLETED:
        project.completed_at = None
    project.save()
    if changes.get("lead") is not None:
        ProjectMember.objects.update_or_create(
            project=project, user=changes["lead"], defaults={"role": ProjectMember.Role.LEAD}
        )
    audit.record("project.updated", request=request, organization=org, target=project, fields=sorted(changes))
    return project


@transaction.atomic
def delete_project(project, *, membership, request=None):
    project.soft_delete()
    Task.objects.filter(project=project).update(deleted_at=timezone.now())
    audit.record("project.deleted", request=request, organization=project.organization, target=project)


def add_project_member(project, *, user, role=ProjectMember.Role.MEMBER, membership, request=None):
    _require_team_member(project.organization, user)
    member, created = ProjectMember.objects.get_or_create(project=project, user=user, defaults={"role": role})
    if not created and member.role != role:
        member.role = role
        member.save(update_fields=["role", "updated_at"])
    if created:
        _log(project, actor=membership.user, verb="member.added", to_value=user.full_name, internal=True)
    return member


def remove_project_member(member, *, membership, request=None):
    project = member.project
    if project.lead_id == member.user_id:
        raise ServiceError("Choose a new project lead before removing this person.", code="is_lead")
    _log(project, actor=membership.user, verb="member.removed", from_value=member.user.full_name, internal=True)
    member.delete()


# --- milestones ---------------------------------------------------------------
def create_milestone(*, project, membership, **fields):
    if "position" not in fields:
        top = project.milestones.aggregate(m=Max("position"))["m"]
        fields["position"] = (top or 0) + 1
    milestone = Milestone.objects.create(project=project, **fields)
    _log(project, actor=membership.user, verb="milestone.created", to_value=milestone.title)
    return milestone


def update_milestone(milestone, *, membership, **changes):
    completed = changes.get("status") == Milestone.Status.DONE and milestone.completed_at is None
    if completed:
        milestone.completed_at = timezone.now()
        _log(milestone.project, actor=membership.user, verb="milestone.completed", to_value=milestone.title)
    elif changes.get("status") == Milestone.Status.OPEN:
        milestone.completed_at = None
    for field, value in changes.items():
        setattr(milestone, field, value)
    milestone.save()
    if completed:
        _emit("milestone.completed", milestone.project, membership.user,
              key=f"milestone.completed:{milestone.pk}:{milestone.completed_at.isoformat()}", milestone=milestone)
    return milestone


# --- tasks --------------------------------------------------------------------
def _next_position(project, status):
    top = Task.objects.filter(project=project, status=status).aggregate(m=Max("position"))["m"]
    return (top or 0) + POSITION_GAP


@transaction.atomic
def create_task(*, project, membership, request=None, **fields):
    org = project.organization
    _require_team_member(org, fields.get("assignee"))
    milestone = fields.get("milestone")
    if milestone is not None and milestone.project_id != project.id:
        raise ServiceError("That milestone belongs to another project.", code="wrong_project")
    locked = Project.objects.select_for_update().get(pk=project.pk)
    number = locked.next_task_number
    locked.next_task_number = number + 1
    locked.save(update_fields=["next_task_number"])
    status = fields.pop("status", Task.Status.TODO)
    task = Task.objects.create(
        organization=org,
        project=project,
        number=number,
        status=status,
        reporter=membership.user,
        position=_next_position(project, status),
        completed_at=timezone.now() if status == Task.Status.DONE else None,
        **fields,
    )
    _log(project, task=task, actor=membership.user, verb="task.created", to_value=task.title)
    _emit("task.created", project, membership.user, task=task)
    if task.assignee_id and task.assignee_id != membership.user_id:
        _tell(task, [task.assignee_id], kind="TASK", title=f"{task.code} was assigned to you", body=task.title)
    if task.status == Task.Status.DONE:
        _task_done_event(task, membership.user)
    return task


TRACKED_TASK_FIELDS = (
    "title",
    "status",
    "priority",
    "assignee",
    "due_date",
    "start_date",
    "milestone",
    "estimate_hours",
)


@transaction.atomic
def update_task(task, *, membership, **changes):
    scope = access.task_edit_scope(membership, task)
    if scope is None:
        raise ServiceError("You can only change tasks assigned to you.", code="forbidden", status_code=403)
    if "*" not in scope:
        blocked = sorted(set(changes) - scope)
        if blocked:
            raise ServiceError(
                f"You can't change {', '.join(blocked)} on this task.", code="forbidden", status_code=403
            )
    if "assignee" in changes:
        _require_team_member(task.organization, changes["assignee"])
    if "milestone" in changes and changes["milestone"] is not None and changes["milestone"].project_id != task.project_id:
        raise ServiceError("That milestone belongs to another project.", code="wrong_project")
    status_changed = "status" in changes and changes["status"] != task.status
    new_assignee = changes.get("assignee") if "assignee" in changes else None
    newly_assigned = new_assignee is not None and new_assignee.pk != task.assignee_id
    for field, value in changes.items():
        old = getattr(task, field)
        if old == value:
            continue
        setattr(task, field, value)
        if field in TRACKED_TASK_FIELDS:
            _log(
                task.project,
                task=task,
                actor=membership.user,
                verb="task.updated",
                field=field,
                from_value=_display(old),
                to_value=_display(value),
            )
    if status_changed:
        task.position = _next_position(task.project, task.status)
        task.completed_at = timezone.now() if task.status == Task.Status.DONE else None
    task.save()
    if status_changed and task.status == Task.Status.DONE:
        _task_done_event(task, membership.user)
    if newly_assigned and new_assignee.pk != membership.user_id:
        _tell(task, [new_assignee.pk], kind="TASK", title=f"{task.code} was assigned to you", body=task.title)
    return task


@transaction.atomic
def move_task(task, *, membership, status, before_id=None, after_id=None):
    """Put a task in a board column, between two neighbours.

    `after_id` is the task that should sit just above it, `before_id` the one
    just below. Both must be in the same project and column."""
    if not access.can_work_on_task(membership, task):
        raise ServiceError("You can only move tasks assigned to you.", code="forbidden", status_code=403)
    column = Task.objects.filter(project=task.project, status=status).exclude(pk=task.pk)

    def neighbour(pk):
        if not pk:
            return None
        found = column.filter(pk=pk).first()
        if found is None:
            raise ServiceError("The neighbouring card isn't in that column.", code="bad_neighbour")
        return found.position

    above, below = neighbour(after_id), neighbour(before_id)
    if above is None and below is None:
        position = _next_position(task.project, status) if task.status != status else task.position
        if not column.exists():
            position = POSITION_GAP
    elif above is None:
        position = below - POSITION_GAP
    elif below is None:
        position = above + POSITION_GAP
    else:
        position = (above + below) / 2
        if abs(below - above) < 1e-6:
            _renumber(task.project, status)
            return move_task(task, membership=membership, status=status, before_id=before_id, after_id=after_id)

    old_status = task.status
    task.position = position
    if old_status != status:
        task.status = status
        task.completed_at = timezone.now() if status == Task.Status.DONE else None
        _log(
            task.project,
            task=task,
            actor=membership.user,
            verb="task.updated",
            field="status",
            from_value=Task.Status(old_status).label,
            to_value=Task.Status(status).label,
        )
    task.save(update_fields=["position", "status", "completed_at", "updated_at"])
    if old_status != status and status == Task.Status.DONE:
        _task_done_event(task, membership.user)
    return task


def _renumber(project, status):
    for i, t in enumerate(Task.objects.filter(project=project, status=status).order_by("position", "created_at")):
        Task.objects.filter(pk=t.pk).update(position=(i + 1) * POSITION_GAP)


def delete_task(task, *, membership, request=None):
    task.soft_delete()
    _log(task.project, task=task, actor=membership.user, verb="task.deleted", from_value=task.title)
    audit.record("task.deleted", request=request, organization=task.organization, target=task)


# --- subtasks -----------------------------------------------------------------
def add_subtask(task, *, membership, title):
    if not access.can_work_on_task(membership, task):
        raise ServiceError("You can't change this task.", code="forbidden", status_code=403)
    top = task.subtasks.aggregate(m=Max("position"))["m"]
    sub = SubTask.objects.create(task=task, title=title, position=(top or 0) + 1)
    _log(task.project, task=task, actor=membership.user, verb="subtask.added", to_value=title)
    return sub


def update_subtask(sub, *, membership, **changes):
    if not access.can_work_on_task(membership, sub.task):
        raise ServiceError("You can't change this task.", code="forbidden", status_code=403)
    if "is_done" in changes and changes["is_done"] != sub.is_done:
        sub.completed_at = timezone.now() if changes["is_done"] else None
        _log(
            sub.task.project,
            task=sub.task,
            actor=membership.user,
            verb="subtask.completed" if changes["is_done"] else "subtask.reopened",
            to_value=sub.title,
        )
    for field, value in changes.items():
        setattr(sub, field, value)
    sub.save()
    return sub


def delete_subtask(sub, *, membership):
    if not access.can_work_on_task(membership, sub.task):
        raise ServiceError("You can't change this task.", code="forbidden", status_code=403)
    sub.delete()


# --- comments -----------------------------------------------------------------
def add_comment(task, *, membership, body, is_internal=False):
    if not access.can_comment(membership):
        raise ServiceError("You can't comment here.", code="forbidden", status_code=403)
    if access.is_client(membership):
        is_internal = False
    comment = TaskComment.objects.create(task=task, author=membership.user, body=body, is_internal=is_internal)
    _log(task.project, task=task, actor=membership.user, verb="comment.added", internal=is_internal)
    who = membership.user.full_name or membership.user.email
    _tell(task, [u for u in (task.assignee_id, task.reporter_id) if u != membership.user_id], kind="COMMENT",
          title=f"{who} commented on {task.code}", body=body[:300])
    return comment


def edit_comment(comment, *, membership, body):
    if comment.author_id != membership.user_id:
        raise ServiceError("You can only edit your own comments.", code="forbidden", status_code=403)
    comment.body = body
    comment.edited_at = timezone.now()
    comment.save(update_fields=["body", "edited_at", "updated_at"])
    return comment


def delete_comment(comment, *, membership):
    if comment.author_id != membership.user_id and not membership.has_perm("tasks.manage"):
        raise ServiceError("You can only delete your own comments.", code="forbidden", status_code=403)
    comment.soft_delete()
