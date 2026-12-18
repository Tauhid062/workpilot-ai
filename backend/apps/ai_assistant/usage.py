"""Every AI call goes through here: the monthly limit is checked first, the
result is validated against its schema, and a UsageRecord is written whether
the call worked or not. Failures are re-raised, never swapped for demo data."""
import time

from django.db.models import Sum
from django.utils import timezone

from apps.core.exceptions import ServiceError

from . import schemas
from .models import UsageRecord
from .providers import get_provider


def month_tokens(org_id):
    start = timezone.localdate().replace(day=1)
    agg = UsageRecord.objects.filter(organization_id=org_id, created_at__date__gte=start).aggregate(
        i=Sum("input_tokens"), o=Sum("output_tokens")
    )
    return (agg["i"] or 0) + (agg["o"] or 0)


def check_limit(org_id, provider):
    from apps.billing.limits import ai_token_limit

    if provider.is_demo:
        return
    limit = ai_token_limit(org_id)
    if not limit:
        return
    if month_tokens(org_id) >= limit:
        raise ServiceError(
            "This workspace has used its AI allowance for the month. An owner can change the plan in Settings > Billing.",
            code="ai_limit_reached",
            status_code=429,
        )


def _code(error):
    if error is None:
        return ""
    codes = error.get_codes() if hasattr(error, "get_codes") else "error"
    return (codes if isinstance(codes, str) else "error")[:40]


def record(membership, feature, provider, *, usage=None, model="", request_id="", started=None, error=None):
    return UsageRecord.objects.create(
        organization_id=membership.organization_id,
        user=membership.user,
        feature=feature,
        provider=provider.name,
        model_name=model or provider.model,
        is_demo=provider.is_demo,
        input_tokens=getattr(usage, "input_tokens", 0),
        output_tokens=getattr(usage, "output_tokens", 0),
        cache_read_tokens=getattr(usage, "cache_read_tokens", 0),
        cache_write_tokens=getattr(usage, "cache_write_tokens", 0),
        succeeded=error is None,
        error_code=_code(error),
        request_id=request_id[:80],
        latency_ms=int((time.monotonic() - started) * 1000) if started else 0,
    )


def generate(membership, *, feature, task, system, prompt, schema, context, what):
    provider = get_provider()
    check_limit(membership.organization_id, provider)
    started = time.monotonic()
    try:
        result = provider.generate(task=task, system=system, prompt=prompt, schema=schema, context=context)
        schemas.validate(result.data, schema, what=what)
    except ServiceError as exc:
        record(membership, feature, provider, started=started, error=exc)
        raise
    record(membership, feature, provider, usage=result.usage, model=result.model, request_id=result.request_id, started=started)
    return result
