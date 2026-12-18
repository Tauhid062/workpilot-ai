"""Who can see and change which projects and tasks.

Every project and task query in the API goes through these helpers, so the
rules live in one place and are enforced on the server:

* `projects.view_all` (owners, freelancers): every project in the workspace.
* Client-role members: only projects of the client accounts they are linked
  to, and never internal comments or internal history.
* Everyone else with `projects.view`: projects they lead or are a member of.
"""
from django.db.models import Q

from apps.core import rbac

from .models import Project, Task


def is_client(membership) -> bool:
    return membership.role.key == rbac.CLIENT


def visible_projects(membership):
    qs = Project.objects.filter(organization_id=membership.organization_id)
    if not membership.has_perm("projects.view"):
        return qs.none()
    if is_client(membership):
        return qs.filter(client__portal_users=membership.user, client__deleted_at__isnull=True).distinct()
    if membership.has_perm("projects.view_all"):
        return qs
    user = membership.user
    return qs.filter(Q(lead=user) | Q(members__user=user)).distinct()


def visible_tasks(membership):
    if not membership.has_perm("tasks.view"):
        return Task.objects.none()
    return Task.objects.filter(
        organization_id=membership.organization_id,
        project__in=visible_projects(membership),
    )


def can_manage_project(membership, project) -> bool:
    if not membership.has_perm("projects.manage") or is_client(membership):
        return False
    return visible_projects(membership).filter(pk=project.pk).exists()


def can_create_task(membership, project) -> bool:
    if not membership.has_perm("tasks.create") or is_client(membership):
        return False
    return visible_projects(membership).filter(pk=project.pk).exists()


# Fields an assignee may change on their own task without tasks.manage.
ASSIGNEE_FIELDS = {"status", "description", "estimate_hours", "start_date"}


def task_edit_scope(membership, task) -> set[str] | None:
    """Return which task fields the member may change, or None for none."""
    if is_client(membership):
        return None
    if membership.has_perm("tasks.manage"):
        return {"*"}
    if membership.has_perm("tasks.update_assigned") and task.assignee_id == membership.user_id:
        return ASSIGNEE_FIELDS
    return None


def can_work_on_task(membership, task) -> bool:
    """Subtasks and the board column: managers, or the assignee."""
    return task_edit_scope(membership, task) is not None


def can_comment(membership) -> bool:
    if is_client(membership):
        return membership.has_perm("feedback.submit")
    return membership.has_perm("tasks.view")
