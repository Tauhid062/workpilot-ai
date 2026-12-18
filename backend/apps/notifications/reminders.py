"""Daily reminders: tasks due tomorrow, invoices due soon, overdue invoices.

Each reminder has a key with its date in ReminderLog, so running the job
more than once a day sends nothing twice."""
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from .models import Notification
from .services import members_with_perm, notify, remind_once

DUE_SOON_DAYS = 3


def task_deadlines(today):
    from apps.projects.models import Project, Task

    tomorrow = today + timedelta(days=1)
    sent = 0
    qs = (
        Task.objects.filter(due_date=tomorrow, assignee__isnull=False, project__status__in=[Project.Status.PLANNING, Project.Status.ACTIVE])
        .exclude(status=Task.Status.DONE)
        .select_related("project")
    )
    for t in qs:
        if remind_once(f"task-due:{t.pk}:{t.due_date}"):
            notify(organization_id=t.organization_id, users=[t.assignee_id], kind=Notification.Kind.DEADLINE,
                   title=f"{t.code} is due tomorrow", body=t.title, link=f"/app/tasks?task={t.pk}")
            sent += 1
    return sent


def invoice_reminders(today):
    from apps.finance.models import Invoice

    IS = Invoice.Status
    sent = 0
    soon = Invoice.objects.filter(
        status__in=[IS.SENT, IS.PARTIALLY_PAID], due_date__gte=today, due_date__lte=today + timedelta(days=DUE_SOON_DAYS)
    ).select_related("client")
    for inv in soon:
        if remind_once(f"invoice-due:{inv.pk}:{inv.due_date}"):
            portal = list(inv.client.portal_users.values_list("pk", flat=True))
            notify(organization_id=inv.organization_id, users=portal, kind=Notification.Kind.PAYMENT,
                   title=f"Invoice {inv.number} is due on {inv.due_date:%b %d}",
                   body=f"{inv.currency} {inv.balance_due} is still due.", link=f"/app/portal/invoices/{inv.pk}")
            sent += 1
    overdue = Invoice.objects.filter(status=IS.OVERDUE).select_related("client")
    for inv in overdue:
        # Once on the day it goes overdue, then once a week.
        days = (today - inv.due_date).days
        if days < 1 or (days - 1) % 7:
            continue
        if remind_once(f"invoice-overdue:{inv.pk}:{today}"):
            team = members_with_perm(inv.organization_id, "invoices.manage")
            notify(organization_id=inv.organization_id, users=team, kind=Notification.Kind.PAYMENT,
                   title=f"Invoice {inv.number} is {days} day{'s' if days != 1 else ''} overdue",
                   body=f"{inv.client.name} still owes {inv.currency} {inv.balance_due}.", link=f"/app/invoices/{inv.pk}")
            portal = list(inv.client.portal_users.values_list("pk", flat=True))
            notify(organization_id=inv.organization_id, users=portal, kind=Notification.Kind.PAYMENT,
                   title=f"Invoice {inv.number} is past its due date",
                   body=f"{inv.currency} {inv.balance_due} was due on {inv.due_date:%b %d}.", link=f"/app/portal/invoices/{inv.pk}")
            sent += 1
    return sent


def run_daily(today=None):
    from apps.finance import services as finance

    today = today or timezone.localdate()
    with transaction.atomic():
        finance.mark_overdue(today)
        expired = finance.expire_proposals(today)
    with transaction.atomic():
        tasks = task_deadlines(today)
    with transaction.atomic():
        invoices = invoice_reminders(today)
    return {"expired_proposals": expired, "task_reminders": tasks, "invoice_reminders": invoices}
