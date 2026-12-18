"""A private iCalendar (ICS) feed of deadlines for one person.

Google Calendar, Outlook and Apple Calendar can all subscribe to the URL
("Add calendar from URL"), so this works without a Google sign-in. The token
in the URL is the only credential, so only its SHA-256 hash is stored.
"""
import secrets
from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from apps.finance.models import Invoice
from apps.finance.services import visible_invoices
from apps.projects import access
from apps.projects.models import Milestone, Task

from . import crypto
from .models import CalendarFeed

PAST_DAYS = 60


def feed_url(token):
    return f"{settings.PUBLIC_API_URL}/api/v1/calendar/{token}.ics"


def rotate(membership):
    token = secrets.token_urlsafe(32)
    CalendarFeed.objects.update_or_create(membership=membership, defaults={"token_hash": crypto.sha256(token)})
    return token


def revoke(membership):
    CalendarFeed.objects.filter(membership=membership).delete()


def find(token):
    feed = (CalendarFeed.objects.select_related("membership__organization", "membership__role", "membership__user")
            .filter(token_hash=crypto.sha256(token or "")).first())
    if feed is None or not feed.membership.is_active:
        return None
    return feed


def _esc(text):
    return (text or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\r", "").replace("\n", "\\n")


def _fold(line):
    raw = line.encode()
    if len(raw) <= 75:
        return line
    out, chunk = [], b""
    for ch in line:
        b = ch.encode()
        if len(chunk) + len(b) > (75 if not out else 74):
            out.append(chunk.decode())
            chunk = b""
        chunk += b
    out.append(chunk.decode())
    return "\r\n ".join(out)


def _event(uid, day, summary, description, url, stamp):
    return [
        "BEGIN:VEVENT", f"UID:{uid}@workpilot", f"DTSTAMP:{stamp}", f"DTSTART;VALUE=DATE:{day:%Y%m%d}",
        f"DTEND;VALUE=DATE:{day + timedelta(days=1):%Y%m%d}", f"SUMMARY:{_esc(summary)}",
        f"DESCRIPTION:{_esc(description)}", f"URL:{url}", "TRANSP:TRANSPARENT", "END:VEVENT",
    ]


def entries(membership, today=None):
    """(uid, date, summary, description, path) for everything the person can see."""
    today = today or timezone.localdate()
    since = today - timedelta(days=PAST_DAYS)
    projects = access.visible_projects(membership)
    client = access.is_client(membership)
    portal = "/app/projects"
    rows = []
    for p in projects.filter(due_date__gte=since, deleted_at__isnull=True):
        rows.append((f"project-{p.pk}", p.due_date, f"Project due: {p.name}", "", f"{portal}/{p.pk}"))
    for m in Milestone.objects.filter(project__in=projects, due_date__gte=since).select_related("project"):
        rows.append((f"milestone-{m.pk}", m.due_date, f"Milestone: {m.title} ({m.project.name})", "",
                     f"{portal}/{m.project_id}"))
    if not client:
        for t in Task.objects.filter(project__in=projects, assignee=membership.user, due_date__gte=since,
                                     deleted_at__isnull=True).exclude(status=Task.Status.DONE).select_related("project"):
            rows.append((f"task-{t.pk}", t.due_date, f"{t.code} {t.title}", f"Project: {t.project.name}",
                         f"{portal}/{t.project_id}"))
    if membership.has_perm("invoices.view"):
        open_states = (Invoice.Status.SENT, Invoice.Status.PARTIALLY_PAID, Invoice.Status.OVERDUE)
        for inv in visible_invoices(membership).filter(status__in=open_states, due_date__gte=since).select_related("client"):
            path = f"/app/portal/invoices/{inv.pk}" if client else f"/app/invoices/{inv.pk}"
            rows.append((f"invoice-{inv.pk}", inv.due_date, f"Invoice {inv.number} due",
                         f"{inv.client.name}: {inv.currency} {inv.balance_due}", path))
    return rows


def render(membership):
    stamp = timezone.now().strftime("%Y%m%dT%H%M%SZ")
    name = f"WorkPilot: {membership.organization.name}"
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//WorkPilot AI//Deadlines//EN", "CALSCALE:GREGORIAN",
             "METHOD:PUBLISH", f"X-WR-CALNAME:{_esc(name)}", "REFRESH-INTERVAL;VALUE=DURATION:PT1H"]
    for uid, day, summary, description, path in entries(membership):
        lines += _event(uid, day, summary, description, f"{settings.FRONTEND_URL}{path}", stamp)
    lines.append("END:VCALENDAR")
    return "\r\n".join(_fold(line) for line in lines) + "\r\n"
