"""Plan limits and feature checks, called from the services that create things."""
from django.conf import settings
from django.db.models import Q

from apps.core.exceptions import ServiceError

from . import plans


def enforced() -> bool:
    return getattr(settings, "BILLING_ENFORCE_LIMITS", True)


def _org(org_or_id):
    from apps.organizations.models import Organization

    return org_or_id if isinstance(org_or_id, Organization) else Organization.objects.get(pk=org_or_id)


def usage(org) -> dict:
    from apps.ai_assistant.usage import month_tokens
    from apps.organizations.models import Invitation, OrganizationMembership
    from apps.projects.models import Project
    from apps.workflows.models import Workflow

    team = OrganizationMembership.objects.filter(organization=org, status=OrganizationMembership.Status.ACTIVE).exclude(role__key="client")
    invited = Invitation.objects.filter(organization=org, status=Invitation.Status.PENDING).exclude(role__key="client")
    return {
        "members": team.count() + invited.count(),
        "projects": Project.objects.filter(organization=org).filter(~Q(status__in=["completed", "cancelled"])).count(),
        "active_workflows": Workflow.objects.filter(organization=org, is_active=True).count(),
        "ai_tokens": month_tokens(org.pk),
    }


def plan_limit(org, key):
    return plans.get(org.plan)["limits"].get(key)


def check(org_or_id, key, *, adding=1):
    """Refuse when adding `adding` more of `key` would pass the plan's limit."""
    if not enforced():
        return
    org = _org(org_or_id)
    limit = plan_limit(org, key)
    if limit is None:
        return
    used = usage(org)[key]
    if used + adding > limit:
        name = plans.get(org.plan)["name"]
        raise ServiceError(
            f"The {name} plan allows {limit} {plans.LIMIT_LABELS[key]}, and this workspace is at {used}. "
            "An owner can change the plan in Settings > Billing.",
            code="plan_limit", status_code=402,
        )


def require_feature(org_or_id, feature):
    if not enforced():
        return
    org = _org(org_or_id)
    if feature not in plans.get(org.plan)["features"]:
        raise ServiceError(
            f"{plans.FEATURES[feature]} isn't part of the {plans.get(org.plan)['name']} plan. "
            "An owner can change the plan in Settings > Billing.",
            code="plan_feature", status_code=402,
        )


def ai_token_limit(org_id):
    """The lower of the plan's allowance and AI_MONTHLY_TOKEN_LIMIT (0 = none)."""
    values = [settings.AI_MONTHLY_TOKEN_LIMIT or None]
    if enforced():
        values.append(plan_limit(_org(org_id), "ai_tokens"))
    values = [v for v in values if v]
    return min(values) if values else 0
