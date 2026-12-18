from django.db import transaction
from django.utils import timezone

from apps.core import audit, rbac
from apps.core.exceptions import ServiceError
from apps.organizations.models import OrganizationMembership

from .models import Client, ClientRequest


def _validate_portal_users(org, users):
    for user in users:
        ok = OrganizationMembership.objects.filter(
            organization=org,
            user=user,
            role__key=rbac.CLIENT,
            status=OrganizationMembership.Status.ACTIVE,
        ).exists()
        if not ok:
            raise ServiceError(
                f"{user.full_name} needs to join this workspace with the Client role first.",
                code="not_client_member",
            )


@transaction.atomic
def create_client(*, membership, request=None, portal_users=(), **fields):
    org = membership.organization
    _validate_portal_users(org, portal_users)
    client = Client.objects.create(organization=org, created_by=membership.user, **fields)
    client.portal_users.set(portal_users)
    audit.record("client.created", request=request, organization=org, target=client)
    from apps.workflows import events

    events.emit("client.created", organization_id=org.pk, objects={"client": client}, actor=membership.user)
    return client


@transaction.atomic
def update_client(client, *, request=None, portal_users=None, **changes):
    for field, value in changes.items():
        setattr(client, field, value)
    client.save()
    if portal_users is not None:
        _validate_portal_users(client.organization, portal_users)
        client.portal_users.set(portal_users)
    audit.record("client.updated", request=request, organization=client.organization, target=client)
    return client


def delete_client(client, *, request=None):
    client.soft_delete()
    audit.record("client.deleted", request=request, organization=client.organization, target=client)


def clients_for_portal_user(membership):
    return Client.objects.filter(organization_id=membership.organization_id, portal_users=membership.user)


def submit_request(*, membership, client, project=None, request=None, **fields):
    if not clients_for_portal_user(membership).filter(pk=client.pk).exists():
        raise ServiceError("You can only send requests for your own account.", code="forbidden", status_code=403)
    if project is not None and project.client_id != client.id:
        raise ServiceError("That project isn't one of yours.", code="forbidden", status_code=403)
    req = ClientRequest.objects.create(
        organization=membership.organization, client=client, project=project, submitted_by=membership.user, **fields
    )
    audit.record("client_request.submitted", request=request, organization=membership.organization, target=req)
    from apps.workflows import events

    events.emit(
        "client_request.created", organization_id=req.organization_id,
        objects={"client_request": req, "client": client, "project": project}, actor=membership.user,
    )
    return req


def respond_to_request(req, *, membership, status, response="", request=None):
    if req.status != ClientRequest.Status.NEW:
        raise ServiceError("This request already has an answer.", code="already_answered")
    req.status = status
    req.response = response
    req.responded_by = membership.user
    req.responded_at = timezone.now()
    req.save()
    audit.record("client_request.answered", request=request, organization=req.organization, target=req, status=status)
    return req
