from django.conf import settings
from django.db import models

from apps.core.models import SoftDeleteModel, TimeStampedModel


class Workflow(SoftDeleteModel):
    """A trigger → condition → action graph, stored as JSON.

    `graph` is {"nodes": [{id, type, position, config}], "edges": [{id, source,
    target, sourceHandle}]}. Every node type comes from `registry.NODES`; no
    user-supplied code is ever run. `run_as` is the person who turned the
    workflow on: actions run with that person's permissions, checked again
    at run time."""

    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE, related_name="workflows")
    name = models.CharField(max_length=120)
    description = models.TextField(blank=True)
    graph = models.JSONField(default=dict, blank=True)
    trigger_type = models.CharField(max_length=40, blank=True, db_index=True)
    is_active = models.BooleanField(default=False)
    version = models.PositiveIntegerField(default=1)
    max_attempts = models.PositiveSmallIntegerField(default=3)
    retry_delay_seconds = models.PositiveIntegerField(default=60)
    run_as = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    activated_at = models.DateTimeField(null=True, blank=True)
    last_run_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ("-updated_at",)
        indexes = [models.Index(fields=["organization", "trigger_type", "is_active"])]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(is_active=False) | models.Q(run_as__isnull=False), name="active_workflow_has_run_as"
            ),
            models.CheckConstraint(
                condition=models.Q(max_attempts__gte=1, max_attempts__lte=5), name="workflow_attempts_1_to_5"
            ),
        ]

    def __str__(self):
        return self.name


class WorkflowExecution(TimeStampedModel):
    class Status(models.TextChoices):
        QUEUED = "queued", "Queued"
        RUNNING = "running", "Running"
        WAITING = "waiting_approval", "Waiting for approval"
        RETRYING = "retrying", "Retrying"
        SUCCEEDED = "succeeded", "Succeeded"
        FAILED = "failed", "Failed"
        CANCELLED = "cancelled", "Cancelled"

    FINISHED = (Status.SUCCEEDED, Status.FAILED, Status.CANCELLED)

    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE, related_name="+")
    workflow = models.ForeignKey(Workflow, on_delete=models.CASCADE, related_name="executions")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.QUEUED)
    is_test = models.BooleanField(default=False)
    event_type = models.CharField(max_length=40)
    event_key = models.CharField(max_length=200, help_text="Same event twice for one workflow runs once.")
    payload = models.JSONField(default=dict, blank=True)
    graph = models.JSONField(default=dict, blank=True, help_text="The workflow as it was when this run started.")
    version = models.PositiveIntegerField(default=1)
    state = models.JSONField(default=dict, blank=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    max_attempts = models.PositiveSmallIntegerField(default=3)
    next_retry_at = models.DateTimeField(null=True, blank=True)
    depth = models.PositiveSmallIntegerField(default=0)
    error_message = models.TextField(blank=True)
    error_node = models.CharField(max_length=40, blank=True)
    triggered_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = [
            models.Index(fields=["organization", "status", "-created_at"]),
            models.Index(fields=["workflow", "-created_at"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["workflow", "event_key"], condition=models.Q(is_test=False), name="unique_workflow_event"
            ),
        ]

    def __str__(self):
        return f"{self.workflow_id} {self.event_type} {self.status}"


class WorkflowExecutionLog(models.Model):
    class Level(models.TextChoices):
        INFO = "info", "Info"
        WARNING = "warning", "Warning"
        ERROR = "error", "Error"

    id = models.BigAutoField(primary_key=True)
    execution = models.ForeignKey(WorkflowExecution, on_delete=models.CASCADE, related_name="logs")
    node_id = models.CharField(max_length=40, blank=True)
    node_type = models.CharField(max_length=40, blank=True)
    level = models.CharField(max_length=8, choices=Level.choices, default=Level.INFO)
    message = models.CharField(max_length=500)
    data = models.JSONField(default=dict, blank=True)
    attempt = models.PositiveSmallIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("id",)


class WorkflowApproval(TimeStampedModel):
    """A run paused until a person approves or rejects the next steps."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        EXPIRED = "expired", "Expired"

    class Approver(models.TextChoices):
        APPROVERS = "approvers", "Anyone who can approve workflows"
        PROJECT_LEAD = "project_lead", "The project lead"
        OWNERS = "owners", "Workspace owners"

    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE, related_name="+")
    execution = models.ForeignKey(WorkflowExecution, on_delete=models.CASCADE, related_name="approvals")
    node_id = models.CharField(max_length=40)
    title = models.CharField(max_length=200)
    message = models.TextField(blank=True)
    approver = models.CharField(max_length=14, choices=Approver.choices, default=Approver.APPROVERS)
    project = models.ForeignKey("projects.Project", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    expires_at = models.DateTimeField(null=True, blank=True)
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    decided_at = models.DateTimeField(null=True, blank=True)
    note = models.TextField(blank=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = [models.Index(fields=["organization", "status", "-created_at"])]
        constraints = [models.UniqueConstraint(fields=["execution", "node_id"], name="one_approval_per_node_per_run")]

    def __str__(self):
        return self.title
