"""AI features: requirement analyses, project plans, communication drafts,
assistant conversations and token usage.

Nothing here changes real project data by itself. Every row that came from
the AI is a draft until a person reviews it and asks for it to be applied.
"""
from django.conf import settings
from django.db import models

from apps.core.models import SoftDeleteModel, TimeStampedModel


class AIOutputMixin(models.Model):
    """Where an AI result came from, so the UI can label demo output."""

    provider = models.CharField(max_length=20, blank=True)
    model_name = models.CharField(max_length=60, blank=True)
    is_demo = models.BooleanField(default=False)

    class Meta:
        abstract = True


class ProjectRequirement(AIOutputMixin, SoftDeleteModel):
    """Natural-language requirements and the structured analysis made from them."""

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        SHARED = "shared", "Shared with the team"
        CONVERTED = "converted", "Turned into a project"
        ARCHIVED = "archived", "Archived"

    organization = models.ForeignKey(
        "organizations.Organization", on_delete=models.CASCADE, related_name="requirements"
    )
    client = models.ForeignKey(
        "clients.Client", null=True, blank=True, on_delete=models.SET_NULL, related_name="requirements"
    )
    client_request = models.ForeignKey(
        "clients.ClientRequest", null=True, blank=True, on_delete=models.SET_NULL, related_name="requirements"
    )
    title = models.CharField(max_length=200)
    input_text = models.TextField()
    analysis = models.JSONField(default=dict, blank=True)
    # {section: {item_id: "accepted" | "rejected"}}
    decisions = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)
    converted_project = models.ForeignKey(
        "projects.Project", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ("-created_at",)
        indexes = [
            models.Index(fields=["organization", "status"]),
            models.Index(fields=["organization", "created_at"]),
        ]

    def __str__(self):
        return self.title


class ProjectPlan(AIOutputMixin, SoftDeleteModel):
    """An AI-drafted roadmap. Applied to a project only after approval."""

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        APPLIED = "applied", "Applied"
        DISCARDED = "discarded", "Discarded"

    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE, related_name="plans")
    project = models.ForeignKey(
        "projects.Project", null=True, blank=True, on_delete=models.SET_NULL, related_name="ai_plans"
    )
    requirement = models.ForeignKey(
        ProjectRequirement, null=True, blank=True, on_delete=models.SET_NULL, related_name="plans"
    )
    title = models.CharField(max_length=200)
    inputs = models.JSONField(default=dict)
    plan = models.JSONField(default=dict)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)
    applied_project = models.ForeignKey(
        "projects.Project", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    applied_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ("-created_at",)
        indexes = [models.Index(fields=["organization", "created_at"])]

    def __str__(self):
        return self.title


class CommunicationDraft(AIOutputMixin, SoftDeleteModel):
    """A message written with AI help. It is never sent automatically."""

    class Kind(models.TextChoices):
        EMAIL = "email", "Email"
        CLIENT_UPDATE = "client_update", "Client update"
        PROGRESS_SUMMARY = "progress_summary", "Progress summary"
        MEETING_AGENDA = "meeting_agenda", "Meeting agenda"
        MEETING_NOTES = "meeting_notes", "Meeting notes summary"
        FOLLOW_UP = "follow_up", "Follow-up"
        REWRITE = "rewrite", "Rewrite a message"

    class Tone(models.TextChoices):
        PROFESSIONAL = "professional", "Professional"
        FRIENDLY = "friendly", "Friendly"
        FORMAL = "formal", "Formal"
        CONCISE = "concise", "Concise"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        APPROVED = "approved", "Approved"

    organization = models.ForeignKey(
        "organizations.Organization", on_delete=models.CASCADE, related_name="communication_drafts"
    )
    project = models.ForeignKey(
        "projects.Project", null=True, blank=True, on_delete=models.SET_NULL, related_name="communication_drafts"
    )
    client = models.ForeignKey(
        "clients.Client", null=True, blank=True, on_delete=models.SET_NULL, related_name="communication_drafts"
    )
    kind = models.CharField(max_length=20, choices=Kind.choices)
    tone = models.CharField(max_length=14, choices=Tone.choices, default=Tone.PROFESSIONAL)
    inputs = models.JSONField(default=dict, blank=True)
    subject = models.CharField(max_length=200, blank=True)
    body = models.TextField()
    key_points = models.JSONField(default=list, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ("-created_at",)
        indexes = [models.Index(fields=["organization", "created_at"])]

    def __str__(self):
        return self.subject or self.get_kind_display()


class AIConversation(SoftDeleteModel):
    """A chat with the business assistant. Private to the person who started it."""

    organization = models.ForeignKey(
        "organizations.Organization", on_delete=models.CASCADE, related_name="ai_conversations"
    )
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="ai_conversations")
    title = models.CharField(max_length=160, blank=True)

    class Meta:
        ordering = ("-updated_at",)
        indexes = [models.Index(fields=["organization", "user", "-updated_at"])]

    def __str__(self):
        return self.title or "Conversation"


class AIMessage(AIOutputMixin, TimeStampedModel):
    class Role(models.TextChoices):
        USER = "user", "User"
        ASSISTANT = "assistant", "Assistant"

    conversation = models.ForeignKey(AIConversation, on_delete=models.CASCADE, related_name="messages")
    role = models.CharField(max_length=10, choices=Role.choices)
    content = models.TextField(blank=True)
    # [{"name": "list_tasks", "input": {...}, "ok": true}]
    tool_calls = models.JSONField(default=list, blank=True)
    # [{"type": "task", "id": "...", "label": "WEB-4 Checkout", "project_id": "..."}]
    sources = models.JSONField(default=list, blank=True)
    # A write the assistant proposed; runs only when the user confirms it.
    # {"type": "create_task", "summary": "...", "params": {...},
    #  "status": "pending" | "confirmed" | "cancelled" | "failed", "result": {...}}
    pending_action = models.JSONField(null=True, blank=True)

    class Meta:
        ordering = ("created_at",)

    def __str__(self):
        return f"{self.role}: {self.content[:40]}"


class UsageRecord(TimeStampedModel):
    """One AI call: who, which feature, which provider, how many tokens.

    Demo-mode calls are recorded with zero tokens so usage screens show that
    the feature ran without a model."""

    class Feature(models.TextChoices):
        REQUIREMENTS = "requirements", "Requirement analyzer"
        PLANNER = "planner", "Project planner"
        COMMUNICATION = "communication", "Communication drafts"
        ASSISTANT = "assistant", "Business assistant"
        QA = "qa", "Bug and QA helper"
        PROPOSALS = "proposals", "Proposal writer"

    organization = models.ForeignKey(
        "organizations.Organization", on_delete=models.CASCADE, related_name="ai_usage"
    )
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    feature = models.CharField(max_length=20, choices=Feature.choices)
    provider = models.CharField(max_length=20)
    model_name = models.CharField(max_length=60, blank=True)
    is_demo = models.BooleanField(default=False)
    input_tokens = models.PositiveIntegerField(default=0)
    output_tokens = models.PositiveIntegerField(default=0)
    cache_read_tokens = models.PositiveIntegerField(default=0)
    cache_write_tokens = models.PositiveIntegerField(default=0)
    succeeded = models.BooleanField(default=True)
    error_code = models.CharField(max_length=40, blank=True)
    request_id = models.CharField(max_length=80, blank=True)
    latency_ms = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ("-created_at",)
        indexes = [
            models.Index(fields=["organization", "created_at"]),
            models.Index(fields=["organization", "feature", "created_at"]),
        ]

    @property
    def total_tokens(self):
        return self.input_tokens + self.output_tokens
