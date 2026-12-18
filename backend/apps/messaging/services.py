from datetime import datetime, timezone as dt_timezone

from django.db.models import Count, DateTimeField, F, OuterRef, Q, Subquery, Value
from django.db.models.functions import Coalesce
from django.utils import timezone

from apps.core.exceptions import ServiceError
from apps.notifications.models import Notification
from apps.notifications.services import notify
from apps.projects import access

from .models import Message, MessageThread, ThreadRead


def visible_threads(membership):
    """Threads on projects the person can see. Clients see only their own
    client's projects, so one client never sees another client's messages."""
    if not membership.has_perm("messages.use"):
        return MessageThread.objects.none()
    return MessageThread.objects.filter(organization_id=membership.organization_id,
                                        project__in=access.visible_projects(membership))


def with_unread(qs, user):
    last_read = ThreadRead.objects.filter(thread=OuterRef("pk"), user=user).values("last_read_at")[:1]
    epoch = Value(datetime(2000, 1, 1, tzinfo=dt_timezone.utc), output_field=DateTimeField())
    return qs.annotate(_last_read=Coalesce(Subquery(last_read), epoch)).annotate(
        unread_count=Count("messages", filter=Q(messages__created_at__gt=F("_last_read")) & ~Q(messages__author=user)),
        message_count=Count("messages"),
    )


def with_last_message(qs):
    """Annotate each thread with its newest message, in the same query, so a
    thread list costs the same however many threads it shows."""
    last = Message.objects.filter(thread=OuterRef("pk")).order_by("-created_at")
    return qs.annotate(
        _last_body=Subquery(last.values("body")[:1]),
        _last_author=Subquery(last.values("author__full_name")[:1]),
        _last_at=Subquery(last.values("created_at")[:1]),
    )


def _audience(thread, exclude_user_id):
    """Everyone who can see the thread's project: team members and lead, the
    client's portal users, and people with projects.view_all."""
    project = thread.project
    users = {project.lead_id} if project.lead_id else set()
    users |= set(project.members.values_list("user_id", flat=True))
    if project.client_id:
        users |= set(project.client.portal_users.values_list("id", flat=True))
    users |= {m.author_id for m in thread.messages.all() if m.author_id}
    users.discard(None)
    users.discard(exclude_user_id)
    return list(users)


def _check_project(membership, project):
    if not access.visible_projects(membership).filter(pk=project.pk).exists():
        raise ServiceError("Project not found.", code="not_found", status_code=404)


def start_thread(*, membership, project, subject, body):
    _check_project(membership, project)
    if not body.strip():
        raise ServiceError("Write a message first.", code="empty")
    now = timezone.now()
    thread = MessageThread.objects.create(organization_id=membership.organization_id, project=project,
                                          subject=subject.strip()[:200] or "New conversation", created_by=membership.user,
                                          last_message_at=now)
    _post(thread, membership, body, now)
    return thread


def post(thread, *, membership, body):
    if not body.strip():
        raise ServiceError("Write a message first.", code="empty")
    return _post(thread, membership, body, timezone.now())


def _post(thread, membership, body, now):
    msg = Message.objects.create(thread=thread, author=membership.user, body=body.strip())
    MessageThread.objects.filter(pk=thread.pk).update(last_message_at=now)
    mark_read(thread, membership.user, now)
    link = f"/app/messages/{thread.pk}"
    notify(organization_id=thread.organization_id, users=_audience(thread, membership.user_id),
           kind=Notification.Kind.MESSAGE, title=f"{membership.user.full_name or 'Someone'} on {thread.subject}",
           body=msg.body[:200],
           link=link)
    return msg


def mark_read(thread, user, when=None):
    ThreadRead.objects.update_or_create(thread=thread, user=user, defaults={"last_read_at": when or timezone.now()})
