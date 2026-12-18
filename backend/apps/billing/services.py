"""Changing plans. With no payment provider, paid plans run in a clearly
labelled simulated mode: the history says so and no money moves."""
import calendar
from datetime import date

from django.db import transaction
from django.utils import timezone

from apps.core import audit
from apps.core.exceptions import ServiceError

from . import limits, plans
from .models import BillingRecord, Subscription


def _add_month(d: date) -> date:
    y, m = (d.year + 1, 1) if d.month == 12 else (d.year, d.month + 1)
    return d.replace(year=y, month=m, day=min(d.day, calendar.monthrange(y, m)[1]))


def subscription(org):
    today = timezone.localdate()
    sub, _ = Subscription.objects.get_or_create(
        organization=org, defaults={"current_period_start": today, "current_period_end": _add_month(today)}
    )
    return sub


def _check_fits(org, code):
    used = limits.usage(org)
    over = [
        f"{used[k]} {plans.LIMIT_LABELS[k]} (the plan allows {v})"
        for k, v in plans.get(code)["limits"].items()
        if v is not None and k != "ai_tokens" and used[k] > v
    ]
    if over:
        raise ServiceError(
            f"This workspace has {', '.join(over)}. Remove some first, then switch to {plans.get(code)['name']}.",
            code="over_new_limit",
        )


@transaction.atomic
def change_plan(org, *, code, membership, request=None):
    from apps.finance.services import payments_mode
    from apps.organizations.models import Organization

    if code not in plans.PLANS:
        raise ServiceError("Unknown plan.", code="bad_plan")
    plan = plans.PLANS[code]
    if not plan["self_serve"]:
        raise ServiceError("Enterprise is set up by the WorkPilot AI team. Contact sales to talk about it.", code="contact_sales")
    org = Organization.objects.select_for_update().get(pk=org.pk)
    if org.plan == code:
        raise ServiceError("This workspace is already on that plan.", code="same_plan")
    if plan["price"] and payments_mode() != "simulated":
        raise ServiceError(
            "Paid plans need a payment provider, and none is set up. A platform administrator can set the plan.",
            code="payments_off",
        )
    _check_fits(org, code)
    old = org.plan
    org.plan = code
    org.save(update_fields=["plan", "updated_at"])
    sub = subscription(org)
    today = timezone.localdate()
    sub.current_period_start, sub.current_period_end, sub.is_simulated = today, _add_month(today), True
    sub.save()
    BillingRecord.objects.create(
        organization=org, kind=BillingRecord.Kind.PLAN_CHANGE, from_plan=old, plan=code, actor=membership.user,
        description=f"Plan changed from {plans.get(old)['name']} to {plan['name']}.", is_simulated=bool(plan["price"]),
    )
    if plan["price"]:
        BillingRecord.objects.create(
            organization=org, kind=BillingRecord.Kind.CHARGE, plan=code, amount=plan["price"], actor=membership.user,
            period_start=sub.current_period_start, period_end=sub.current_period_end, is_simulated=True,
            description=f"Simulated charge for {plan['name']}, {sub.current_period_start:%b %d} to {sub.current_period_end:%b %d}. No money moved.",
        )
    audit.record("billing.plan_changed", request=request, organization=org, target=org, from_plan=old, plan=code, simulated=True)
    return org


@transaction.atomic
def admin_set_plan(org, *, code, actor, request=None):
    from apps.organizations.models import Organization

    if code not in plans.PLANS:
        raise ServiceError("Unknown plan.", code="bad_plan")
    org = Organization.all_objects.select_for_update().get(pk=org.pk)
    old = org.plan
    org.plan = code
    org.save(update_fields=["plan", "updated_at"])
    subscription(org)
    BillingRecord.objects.create(
        organization=org, kind=BillingRecord.Kind.ADMIN_CHANGE, from_plan=old, plan=code, actor=actor, is_simulated=False,
        description=f"A platform administrator changed the plan from {plans.get(old)['name']} to {plans.get(code)['name']}. No charge.",
    )
    audit.record("admin.plan_set", request=request, organization=org, target=org, from_plan=old, plan=code)
    return org
