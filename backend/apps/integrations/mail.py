"""Sending approved AI communication drafts by email.

Only an approved draft can go out, a person must press Send, and recipients
are limited to the draft's client: its contact email and its portal users.
Every attempt is logged in EmailDelivery, including failures.
"""
import logging

from django.conf import settings
from django.core.mail import EmailMessage

from apps.ai_assistant.models import CommunicationDraft
from apps.core import audit
from apps.core.exceptions import ServiceError

from .models import EmailDelivery

log = logging.getLogger(__name__)
BACKEND_NAMES = {
    "django.core.mail.backends.console.EmailBackend": "console",
    "django.core.mail.backends.smtp.EmailBackend": "smtp",
    "django.core.mail.backends.locmem.EmailBackend": "test",
}


def backend_name():
    return BACKEND_NAMES.get(settings.EMAIL_BACKEND, settings.EMAIL_BACKEND.rsplit(".", 1)[-1])


def status():
    name = backend_name()
    return {
        "backend": name,
        "delivers": name not in ("console", "test"),
        "from_email": settings.DEFAULT_FROM_EMAIL,
        "host": settings.EMAIL_HOST if name == "smtp" else "",
    }


def allowed_recipients(draft):
    client = draft.client or (draft.project.client if draft.project_id and draft.project.client_id else None)
    if client is None:
        return client, []
    emails = [client.email] if client.email else []
    emails += [u.email for u in client.portal_users.all() if u.email]
    seen, out = set(), []
    for e in emails:
        if e.lower() not in seen:
            seen.add(e.lower())
            out.append(e)
    return client, out


def send_draft(draft, *, membership, recipients, request=None):
    if draft.status != CommunicationDraft.Status.APPROVED:
        raise ServiceError("Approve the draft before sending it.", code="not_approved")
    client, allowed = allowed_recipients(draft)
    if client is None:
        raise ServiceError("This draft isn't linked to a client, so there's no one to email.", code="no_client")
    wanted = [r.strip() for r in recipients or [] if r and r.strip()]
    if not wanted:
        raise ServiceError("Pick at least one recipient.", code="no_recipients")
    allowed_lower = {a.lower() for a in allowed}
    stray = [r for r in wanted if r.lower() not in allowed_lower]
    if stray:
        raise ServiceError(f"{', '.join(stray)} isn't a contact of {client.name}.", code="bad_recipient")
    subject = draft.subject or f"Message from {membership.organization.name}"
    reply_to = [membership.user.email] if membership.user.email else None
    delivery = EmailDelivery(organization_id=draft.organization_id, draft=draft, recipients=wanted, subject=subject[:200],
                             backend=backend_name(), sent_by=membership.user)
    try:
        EmailMessage(subject=subject, body=draft.body, from_email=settings.DEFAULT_FROM_EMAIL, to=wanted,
                     reply_to=reply_to).send(fail_silently=False)
        delivery.status = EmailDelivery.Status.SENT
    except Exception as exc:  # SMTP and provider errors vary widely
        log.warning("email for draft %s failed: %s", draft.pk, exc)
        delivery.status, delivery.error = EmailDelivery.Status.FAILED, str(exc)[:300]
    delivery.save()
    audit.record("email.draft_sent" if delivery.status == "sent" else "email.draft_failed", request=request,
                 organization=membership.organization, target=draft, recipients=wanted)
    if delivery.status == EmailDelivery.Status.FAILED:
        raise ServiceError("The email didn't go out: the mail server refused it. It's logged; check the email "
                           "settings and try again.", code="send_failed", status_code=502)
    return delivery
