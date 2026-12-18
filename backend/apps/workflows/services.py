import copy

from django.db import transaction
from django.utils import timezone

from apps.core import audit
from apps.core.exceptions import ServiceError

from . import templates, validation
from .models import Workflow


def _trigger_type(graph):
    trigger = validation.trigger_of(graph)
    return trigger["type"] if trigger else ""


def _refuse_if_broken(graph, org_id, verb):
    bad = validation.errors(validation.issues(graph, org_id=org_id))
    if bad:
        raise ServiceError(f"Fix the problems before you {verb}: {bad[0]['message']}", code="invalid_workflow")


def create_workflow(*, membership, name, description="", graph=None, max_attempts=3, retry_delay_seconds=60, request=None):
    graph = validation.check_shape(graph if graph is not None else validation.empty_graph())
    wf = Workflow.objects.create(
        organization_id=membership.organization_id, name=name.strip()[:120] or "Untitled workflow", description=description,
        graph=graph, trigger_type=_trigger_type(graph), max_attempts=max_attempts, retry_delay_seconds=retry_delay_seconds,
        created_by=membership.user, updated_by=membership.user,
    )
    audit.record("workflow.created", request=request, organization=membership.organization, target=wf)
    return wf


@transaction.atomic
def update_workflow(wf, *, membership, request=None, **changes):
    wf = Workflow.objects.select_for_update().get(pk=wf.pk)
    if "graph" in changes:
        graph = validation.check_shape(changes.pop("graph"))
        if wf.is_active:
            _refuse_if_broken(graph, wf.organization_id, "save an active workflow")
        if graph != wf.graph:
            wf.graph = graph
            wf.trigger_type = _trigger_type(graph)
            wf.version += 1
    for field in ("name", "description", "max_attempts", "retry_delay_seconds"):
        if field in changes:
            setattr(wf, field, changes[field])
    wf.updated_by = membership.user
    wf.save()
    audit.record("workflow.updated", request=request, organization=membership.organization, target=wf, version=wf.version)
    return wf


@transaction.atomic
def activate(wf, *, membership, request=None):
    from apps.billing import limits

    wf = Workflow.objects.select_for_update().get(pk=wf.pk)
    _refuse_if_broken(wf.graph, wf.organization_id, "turn it on")
    if not wf.is_active:
        limits.check(wf.organization_id, "active_workflows")
    wf.is_active = True
    wf.run_as = membership.user  # actions run with this person's permissions
    wf.activated_at = timezone.now()
    wf.updated_by = membership.user
    wf.save(update_fields=["is_active", "run_as", "activated_at", "updated_by", "updated_at"])
    audit.record("workflow.activated", request=request, organization=membership.organization, target=wf)
    return wf


def deactivate(wf, *, membership, request=None):
    wf.is_active = False
    wf.updated_by = membership.user
    wf.save(update_fields=["is_active", "updated_by", "updated_at"])
    audit.record("workflow.deactivated", request=request, organization=membership.organization, target=wf)
    return wf


def duplicate(wf, *, membership, request=None):
    return create_workflow(
        membership=membership, name=f"{wf.name} (copy)"[:120], description=wf.description, graph=copy.deepcopy(wf.graph),
        max_attempts=wf.max_attempts, retry_delay_seconds=wf.retry_delay_seconds, request=request,
    )


def from_template(*, membership, key, request=None):
    tpl = templates.TEMPLATES.get(key)
    if tpl is None:
        raise ServiceError("That template doesn't exist.", code="not_found", status_code=404)
    return create_workflow(
        membership=membership, name=tpl["name"], description=tpl["description"], graph=copy.deepcopy(tpl["graph"]),
        request=request,
    )


def delete_workflow(wf, *, membership, request=None):
    wf.is_active = False
    wf.save(update_fields=["is_active", "updated_at"])
    wf.soft_delete()
    audit.record("workflow.deleted", request=request, organization=membership.organization, target=wf)
