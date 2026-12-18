"""Workspace analytics, computed only from rows stored in the database.

Nothing here estimates or fills gaps: a metric with no data is 0 or null.
Money is never added across currencies, and simulated (test-mode) payments
are reported apart from real ones and never counted as revenue."""
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.db.models import Count, F, Q, Sum
from django.db.models.functions import TruncMonth
from django.utils import timezone

from apps.core.exceptions import ServiceError

MAX_DAYS = 731
ZERO = Decimal("0.00")


def parse_range(params):
    today = timezone.localdate()
    try:
        end = date.fromisoformat(params.get("to")) if params.get("to") else today
        start = date.fromisoformat(params.get("from")) if params.get("from") else end - timedelta(days=89)
    except ValueError:
        raise ServiceError("Dates must look like 2026-01-31.", code="bad_date")
    if start > end:
        raise ServiceError("The start date is after the end date.", code="bad_range")
    if (end - start).days > MAX_DAYS:
        raise ServiceError("Pick a range of two years or less.", code="range_too_long")
    return start, end


def _bounds(start, end):
    tz = timezone.get_current_timezone()
    return datetime.combine(start, time.min, tz), datetime.combine(end + timedelta(days=1), time.min, tz)


def _money(rows, key="total"):
    """[{currency, total}] sorted, as strings, one entry per currency."""
    return [{"currency": r["currency"], "amount": str(r[key] or ZERO)} for r in sorted(rows, key=lambda r: r["currency"])]


def _rate(part, whole):
    return round(part * 100 / whole, 1) if whole else None


def revenue(org_id, start, end):
    from apps.finance.models import Invoice, Payment

    lo, hi = _bounds(start, end)
    paid = Payment.objects.filter(organization_id=org_id, paid_at__gte=lo, paid_at__lt=hi)
    real = paid.filter(is_simulated=False).values(currency=F("invoice__currency")).annotate(total=Sum("amount"))
    sim = paid.filter(is_simulated=True).values(currency=F("invoice__currency")).annotate(total=Sum("amount"))
    monthly = defaultdict(dict)
    for r in (paid.filter(is_simulated=False).annotate(month=TruncMonth("paid_at"))
              .values("month", currency=F("invoice__currency")).annotate(total=Sum("amount"))):
        monthly[r["month"].date().isoformat()[:7]][r["currency"]] = str(r["total"])
    IS = Invoice.Status
    invoices = Invoice.objects.filter(organization_id=org_id)
    issued = invoices.exclude(status__in=[IS.DRAFT, IS.CANCELLED]).filter(issue_date__gte=start, issue_date__lte=end)
    open_ = invoices.filter(status__in=[IS.SENT, IS.PARTIALLY_PAID, IS.OVERDUE])
    overdue = invoices.filter(status=IS.OVERDUE)
    return {
        "received": _money(real),
        "simulated_received": _money(sim),
        "monthly": [{"month": m, "by_currency": monthly[m]} for m in sorted(monthly)],
        "invoiced": _money(issued.values("currency").annotate(total=Sum("total"))),
        "invoices_issued": issued.count(),
        "outstanding": _money(open_.values("currency").annotate(total=Sum("balance_due"))),
        "outstanding_count": open_.count(),
        "overdue": _money(overdue.values("currency").annotate(total=Sum("balance_due"))),
        "overdue_count": overdue.count(),
    }


def projects(org_id, start, end):
    from apps.projects.models import Project

    lo, hi = _bounds(start, end)
    qs = Project.objects.filter(organization_id=org_id)
    by_status = dict(qs.values_list("status").annotate(n=Count("id")))
    done = qs.filter(status=Project.Status.COMPLETED, completed_at__gte=lo, completed_at__lt=hi)
    with_due = done.exclude(due_date__isnull=True)
    on_time = sum(1 for p in with_due.only("due_date", "completed_at") if timezone.localtime(p.completed_at).date() <= p.due_date)
    today = timezone.localdate()
    late_now = qs.filter(status__in=[Project.Status.PLANNING, Project.Status.ACTIVE], due_date__lt=today).count()
    return {
        "by_status": {s: by_status.get(s, 0) for s in Project.Status.values},
        "completed": done.count(),
        "completed_with_due_date": with_due.count(),
        "completed_on_time": on_time,
        "on_time_rate": _rate(on_time, with_due.count()),
        "past_due_and_open": late_now,
        "started": qs.filter(created_at__gte=lo, created_at__lt=hi).count(),
    }


def tasks(org_id, start, end):
    from apps.projects.models import Task

    lo, hi = _bounds(start, end)
    qs = Task.objects.filter(organization_id=org_id)
    created = qs.filter(created_at__gte=lo, created_at__lt=hi)
    done = qs.filter(status=Task.Status.DONE, completed_at__gte=lo, completed_at__lt=hi)
    with_due = list(done.exclude(due_date__isnull=True).only("due_date", "completed_at"))
    late = [(timezone.localtime(t.completed_at).date() - t.due_date).days for t in with_due]
    late = [d for d in late if d > 0]
    today = timezone.localdate()
    return {
        "created": created.count(),
        "completed": done.count(),
        "completed_from_created": created.filter(status=Task.Status.DONE).count(),
        "completion_rate": _rate(created.filter(status=Task.Status.DONE).count(), created.count()),
        "completed_late": len(late),
        "average_days_late": round(sum(late) / len(late), 1) if late else None,
        "on_time_rate": _rate(len(with_due) - len(late), len(with_due)),
        "overdue_now": qs.exclude(status=Task.Status.DONE).filter(due_date__lt=today).count(),
        "open_now": qs.exclude(status=Task.Status.DONE).count(),
    }


def workload(org_id, start, end):
    from apps.organizations.models import OrganizationMembership
    from apps.projects.models import Task

    lo, hi = _bounds(start, end)
    today = timezone.localdate()
    members = (OrganizationMembership.objects.filter(organization_id=org_id, status=OrganizationMembership.Status.ACTIVE)
               .exclude(role__key="client").select_related("user", "role"))
    stats = {
        r["assignee"]: r
        for r in Task.objects.filter(organization_id=org_id, assignee__isnull=False).values("assignee").annotate(
            open=Count("id", filter=~Q(status=Task.Status.DONE)),
            overdue=Count("id", filter=~Q(status=Task.Status.DONE) & Q(due_date__lt=today)),
            done=Count("id", filter=Q(status=Task.Status.DONE, completed_at__gte=lo, completed_at__lt=hi)),
            hours=Sum("estimate_hours", filter=~Q(status=Task.Status.DONE)),
        )
    }
    rows = []
    for m in members:
        s = stats.get(m.user_id, {})
        rows.append({
            "user_id": str(m.user_id), "name": m.user.full_name or m.user.email, "role": m.role.name,
            "open_tasks": s.get("open", 0), "overdue_tasks": s.get("overdue", 0), "completed": s.get("done", 0),
            "open_estimate_hours": str(s.get("hours") or "0.0"),
        })
    return sorted(rows, key=lambda r: (-r["open_tasks"], r["name"]))


def clients(org_id, start, end):
    from apps.clients.models import Client
    from apps.finance.models import Invoice, Payment
    from apps.projects.models import Project

    lo, hi = _bounds(start, end)
    IS = Invoice.Status
    paid = defaultdict(dict)
    for r in (Payment.objects.filter(organization_id=org_id, is_simulated=False, paid_at__gte=lo, paid_at__lt=hi)
              .values(client=F("invoice__client"), currency=F("invoice__currency")).annotate(total=Sum("amount"))):
        paid[r["client"]][r["currency"]] = str(r["total"])
    owed = defaultdict(dict)
    for r in (Invoice.objects.filter(organization_id=org_id, status__in=[IS.SENT, IS.PARTIALLY_PAID, IS.OVERDUE])
              .values("client", "currency").annotate(total=Sum("balance_due"))):
        owed[r["client"]][r["currency"]] = str(r["total"])
    projects_ = {r["client"]: r for r in Project.objects.filter(organization_id=org_id, client__isnull=False).values("client").annotate(
        active=Count("id", filter=Q(status=Project.Status.ACTIVE)), total=Count("id"))}
    rows = []
    for c in Client.objects.filter(organization_id=org_id).order_by("name"):
        p = projects_.get(c.pk, {})
        if not (p or paid.get(c.pk) or owed.get(c.pk)):
            continue
        rows.append({"client_id": str(c.pk), "name": c.name, "projects": p.get("total", 0), "active_projects": p.get("active", 0),
                     "paid_in_range": paid.get(c.pk, {}), "outstanding": owed.get(c.pk, {})})
    return rows


def bugs(org_id, start, end):
    from apps.qa.models import BugReport

    lo, hi = _bounds(start, end)
    qs = BugReport.objects.filter(organization_id=org_id)
    open_ = qs.exclude(status__in=[BugReport.Status.CLOSED])
    return {
        "reported": qs.filter(created_at__gte=lo, created_at__lt=hi).count(),
        "fixed": qs.filter(fixed_at__gte=lo, fixed_at__lt=hi).count(),
        "open_by_severity": {s: open_.filter(severity=s).count() for s in BugReport.Severity.values},
    }


def overview(org_id, start, end):
    return {
        "from": start.isoformat(), "to": end.isoformat(),
        "revenue": revenue(org_id, start, end),
        "projects": projects(org_id, start, end),
        "tasks": tasks(org_id, start, end),
        "bugs": bugs(org_id, start, end),
        "workload": workload(org_id, start, end),
        "clients": clients(org_id, start, end),
    }
