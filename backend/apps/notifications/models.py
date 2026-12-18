from django.conf import settings
from django.db import models

from apps.core.models import TimeStampedModel


class Notification(TimeStampedModel):
    """An in-app message for one person in one workspace.

    Each kind can be switched on or off per person, for the app and for
    email, in NotificationPreference."""

    class Kind(models.TextChoices):
        WORKFLOW = "workflow", "Workflow"
        APPROVAL = "approval", "Approval request"
        TASK = "task", "Task assigned"
        DEADLINE = "deadline", "Deadline reminder"
        COMMENT = "comment", "Comment"
        BUG = "bug", "Bug report"
        PROPOSAL = "proposal", "Proposal"
        INVOICE = "invoice", "Invoice"
        PAYMENT = "payment", "Payment"
        MESSAGE = "message", "Message"
        GITHUB = "github", "GitHub"
        SYSTEM = "system", "System"

    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE, related_name="notifications")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    kind = models.CharField(max_length=12, choices=Kind.choices, default=Kind.SYSTEM)
    title = models.CharField(max_length=200)
    body = models.TextField(blank=True)
    link = models.CharField(max_length=300, blank=True, help_text="Path inside the app, like /app/workflows/approvals.")
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = [models.Index(fields=["user", "organization", "read_at", "-created_at"])]

    def __str__(self):
        return self.title


# Kinds that also email by default. Everything else is in-app only until the
# person switches email on for it.
EMAIL_BY_DEFAULT = {
    Notification.Kind.APPROVAL,
    Notification.Kind.DEADLINE,
    Notification.Kind.INVOICE,
    Notification.Kind.PAYMENT,
    Notification.Kind.PROPOSAL,
}


class NotificationPreference(TimeStampedModel):
    """One person's choice for one kind of notification in one workspace.

    A missing row means the default: in-app on, email per EMAIL_BY_DEFAULT."""

    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE, related_name="+")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notification_preferences")
    kind = models.CharField(max_length=12, choices=Notification.Kind.choices)
    in_app = models.BooleanField(default=True)
    email = models.BooleanField(default=False)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["organization", "user", "kind"], name="unique_notification_pref")]

    def __str__(self):
        return f"{self.user_id} {self.kind}"


class ReminderLog(TimeStampedModel):
    """Stops a reminder going out twice. `key` names the reminder and its day."""

    key = models.CharField(max_length=200, unique=True)
