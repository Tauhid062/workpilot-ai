from django.conf import settings
from django.db import models

from apps.core.models import TimeStampedModel


class MessageThread(TimeStampedModel):
    """A conversation about one project between the team and the client.
    Everyone who can see the project can read and post in it."""

    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE, related_name="message_threads")
    project = models.ForeignKey("projects.Project", on_delete=models.CASCADE, related_name="message_threads")
    subject = models.CharField(max_length=200)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    last_message_at = models.DateTimeField(db_index=True)

    class Meta:
        ordering = ("-last_message_at",)

    def __str__(self):
        return self.subject


class Message(TimeStampedModel):
    thread = models.ForeignKey(MessageThread, on_delete=models.CASCADE, related_name="messages")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    body = models.TextField(max_length=10000)

    class Meta:
        ordering = ("created_at",)


class ThreadRead(models.Model):
    thread = models.ForeignKey(MessageThread, on_delete=models.CASCADE, related_name="reads")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    last_read_at = models.DateTimeField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["thread", "user"], name="unique_thread_read")]
