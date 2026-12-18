"""Active-workspace resolution.

The SPA sends the active workspace in the `X-Organization-ID` header. Views
under `/organizations/{org_pk}/...` take it from the URL instead. Either way
the user must hold an active membership, or the request gets a 404 (we don't
reveal that a workspace exists to people outside it).
"""
import uuid

from rest_framework.exceptions import NotFound, ValidationError

HEADER = "HTTP_X_ORGANIZATION_ID"


def _parse_uuid(value):
    try:
        return uuid.UUID(str(value))
    except (TypeError, ValueError):
        raise ValidationError({"organization": "Invalid workspace id."})


def resolve_membership(request, org_id=None):
    """Return the caller's active membership for `org_id` (or the header)."""
    from apps.organizations.models import OrganizationMembership

    cache_key = "_wp_membership"
    raw = org_id or request.META.get(HEADER)
    if raw is None:
        return None
    org_uuid = _parse_uuid(raw)
    cached = getattr(request, cache_key, None)
    if cached is not None and cached.organization_id == org_uuid:
        return cached

    membership = (
        OrganizationMembership.objects.select_related("organization", "role")
        .filter(
            user=request.user,
            organization_id=org_uuid,
            organization__deleted_at__isnull=True,
            status=OrganizationMembership.Status.ACTIVE,
        )
        .first()
    )
    if membership is None:
        raise NotFound("Workspace not found.")
    setattr(request, cache_key, membership)
    return membership
