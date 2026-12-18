"""Creating notifications, honouring each person's preferences.

A notification can land in three places: the in-app list, a live push over
the websocket (only if the in-app copy was made), and an email. Pushes and
emails go out after the surrounding transaction commits, so a rolled-back
change never tells anyone anything."""
import logging

from asgiref.sync import async_to_sync
from django.conf import settings
from django.db import transaction

from apps.core import rbac
from apps.organizations.models import OrganizationMembership

from .models import EMAIL_BY_DEFAULT, Notification, NotificationPreference, ReminderLog

log = logging.getLogger(__name__)


def _safe_link(link: str) -> str:
    # Only paths inside the app; never an outside address.
    return link if link.startswith("/app/") and "//" not in link else ""


def group_name(user_id, organization_id) -> str:
    return f"notify.{user_id}.{organization_id}"


def preferences_for(organization_id, user_ids, kind):
    """{user_id: (in_app, email)} with defaults filled in."""
    default = (True, kind in EMAIL_BY_DEFAULT)
    out = {uid: default for uid in user_ids}
    for p in NotificationPreference.objects.filter(organization_id=organization_id, user_id__in=user_ids, kind=kind):
        out[p.user_id] = (p.in_app, p.email)
    return out


def _push(rows):
    from channels.layers import get_channel_layer

    layer = get_channel_layer()
    if layer is None:
        return
    for n in rows:
        try:
            async_to_sync(layer.group_send)(
                group_name(n.user_id, n.organization_id),
                {"type": "notify.message", "id": str(n.id), "kind": n.kind, "title": n.title, "body": n.body[:300], "link": n.link},
            )
        except Exception:  # a dead websocket layer must never break the request
            log.warning("notification push failed", exc_info=True)


def _email(rows_by_user, title, body, link, organization_id):
    from apps.accounts.models import User
    from apps.accounts.tasks import send_email_task
    from apps.organizations.models import Organization

    org = Organization.objects.filter(pk=organization_id).values_list("name", flat=True).first() or "WorkPilot AI"
    text = body or title
    if link:
        text += f"\n\nOpen it in WorkPilot AI: {settings.FRONTEND_URL}{link}"
    text += f"\n\nYou can change which emails you get in Settings > Notifications ({org})."
    for u in User.objects.filter(pk__in=rows_by_user, is_active=True).exclude(email=""):
        send_email_task.delay(u.email, f"[{org}] {title}"[:200], text)


def notify(*, organization_id, users, title, body="", link="", kind=Notification.Kind.SYSTEM):
    """Notify each active workspace member in `users`, as their preferences allow.

    Returns the in-app rows that were created."""
    ids = {getattr(u, "pk", u) for u in users if u}
    if not ids:
        return []
    active = set(
        OrganizationMembership.objects.filter(
            organization_id=organization_id, user_id__in=ids, status=OrganizationMembership.Status.ACTIVE
        ).values_list("user_id", flat=True)
    )
    if not active:
        return []
    prefs = preferences_for(organization_id, active, kind)
    link = _safe_link(link)
    rows = Notification.objects.bulk_create(
        [
            Notification(organization_id=organization_id, user_id=uid, kind=kind, title=title[:200], body=body[:4000], link=link)
            for uid in active
            if prefs[uid][0]
        ]
    )
    emails = [uid for uid in active if prefs[uid][1]]
    if rows:
        transaction.on_commit(lambda: _push(rows))
    if emails:
        transaction.on_commit(lambda: _email(emails, title[:200], body[:4000], link, organization_id))
    return rows


def remind_once(key: str) -> bool:
    """True the first time a reminder key is seen, False afterwards."""
    _, created = ReminderLog.objects.get_or_create(key=key[:200])
    return created


def members_with_perm(organization_id, codename, *, exclude_clients=True):
    qs = OrganizationMembership.objects.filter(
        organization_id=organization_id, status=OrganizationMembership.Status.ACTIVE, role__permissions__codename=codename
    )
    if exclude_clients:
        qs = qs.exclude(role__key=rbac.CLIENT)
    return list(qs.values_list("user_id", flat=True).distinct())


def owners(organization_id):
    return list(
        OrganizationMembership.objects.filter(
            organization_id=organization_id,
            status=OrganizationMembership.Status.ACTIVE,
            role__key__in=[rbac.OWNER, rbac.FREELANCER],
        ).values_list("user_id", flat=True)
    )
