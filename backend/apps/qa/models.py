import uuid

from django.conf import settings
from django.db import models

from apps.core.models import SoftDeleteModel, TimeStampedModel


class BugReport(SoftDeleteModel):
    class Severity(models.TextChoices):
        CRITICAL = "critical", "Critical"
        HIGH = "high", "High"
        MEDIUM = "medium", "Medium"
        LOW = "low", "Low"

    class Priority(models.TextChoices):
        LOW = "low", "Low"
        MEDIUM = "medium", "Medium"
        HIGH = "high", "High"
        URGENT = "urgent", "Urgent"

    class Status(models.TextChoices):
        OPEN = "open", "Open"
        ASSIGNED = "assigned", "Assigned"
        IN_PROGRESS = "in_progress", "In progress"
        FIXED = "fixed", "Fixed"
        RETESTING = "retesting", "Retesting"
        CLOSED = "closed", "Closed"
        REOPENED = "reopened", "Reopened"

    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE, related_name="bugs")
    project = models.ForeignKey("projects.Project", on_delete=models.CASCADE, related_name="bugs")
    task = models.ForeignKey("projects.Task", null=True, blank=True, on_delete=models.SET_NULL, related_name="bugs")
    number = models.PositiveIntegerField()
    title = models.CharField(max_length=240)
    description = models.TextField(blank=True)
    steps_to_reproduce = models.TextField(blank=True)
    expected_result = models.TextField(blank=True)
    actual_result = models.TextField(blank=True)
    environment = models.CharField(max_length=200, blank=True, help_text="Browser, device, version.")
    severity = models.CharField(max_length=10, choices=Severity.choices, default=Severity.MEDIUM)
    priority = models.CharField(max_length=8, choices=Priority.choices, default=Priority.MEDIUM)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.OPEN)
    reporter = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="assigned_bugs"
    )
    resolution = models.TextField(blank=True)
    duplicate_of = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL, related_name="duplicates")
    test_cases = models.JSONField(default=list, blank=True)
    fixed_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("-created_at",)
        constraints = [models.UniqueConstraint(fields=["project", "number"], name="unique_bug_number_per_project")]
        indexes = [models.Index(fields=["organization", "status"]), models.Index(fields=["project", "status"])]

    @property
    def code(self):
        return f"{self.project.key}-B{self.number}"

    def __str__(self):
        return f"{self.code} {self.title}"


def bug_upload_to(instance, filename):
    ext = filename.rsplit(".", 1)[-1].lower()
    return f"bugs/{instance.bug.organization_id}/{instance.bug_id}/{uuid.uuid4().hex}.{ext}"


class BugAttachment(TimeStampedModel):
    bug = models.ForeignKey(BugReport, on_delete=models.CASCADE, related_name="attachments")
    file = models.FileField(upload_to=bug_upload_to)
    original_name = models.CharField(max_length=200)
    size = models.PositiveIntegerField()
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ("created_at",)


class BugActivity(TimeStampedModel):
    bug = models.ForeignKey(BugReport, on_delete=models.CASCADE, related_name="activity")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    verb = models.CharField(max_length=40)
    meta = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ("created_at",)
