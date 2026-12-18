from django.contrib.auth import get_user_model
from rest_framework import serializers

from apps.projects.models import Project, Task
from apps.projects.serializers import ScopedSerializerMixin, UserMiniSerializer

from . import services
from .models import BugActivity, BugAttachment, BugReport

User = get_user_model()


class BugProjectRefSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    key = serializers.CharField()


class BugAttachmentSerializer(serializers.ModelSerializer):
    url = serializers.SerializerMethodField()

    class Meta:
        model = BugAttachment
        fields = ("id", "original_name", "size", "url", "created_at")

    def get_url(self, obj) -> str:
        # An API path that checks permissions, not a public media link.
        return f"/api/v1/organizations/{obj.bug.organization_id}/bugs/{obj.bug_id}/attachments/{obj.pk}/"


class BugActivitySerializer(serializers.ModelSerializer):
    actor = UserMiniSerializer(read_only=True)

    class Meta:
        model = BugActivity
        fields = ("id", "actor", "verb", "meta", "created_at")


class BugSerializer(serializers.ModelSerializer):
    code = serializers.CharField(read_only=True)
    project = BugProjectRefSerializer(read_only=True)
    reporter = UserMiniSerializer(read_only=True)
    assignee = UserMiniSerializer(read_only=True, allow_null=True)
    task_code = serializers.SerializerMethodField()
    duplicate_of_code = serializers.SerializerMethodField()
    attachment_count = serializers.IntegerField(read_only=True, default=0)
    allowed_statuses = serializers.SerializerMethodField()
    can_edit = serializers.SerializerMethodField()

    class Meta:
        model = BugReport
        fields = (
            "id", "code", "number", "project", "task", "task_code", "title", "description", "steps_to_reproduce",
            "expected_result", "actual_result", "environment", "severity", "priority", "status", "reporter",
            "assignee", "resolution", "duplicate_of", "duplicate_of_code", "test_cases", "fixed_at", "closed_at",
            "attachment_count", "allowed_statuses", "can_edit", "created_at", "updated_at",
        )

    def get_task_code(self, obj) -> str | None:
        return f"{obj.project.key}-{obj.task.number}" if obj.task_id else None

    def get_duplicate_of_code(self, obj) -> str | None:
        return obj.duplicate_of.code if obj.duplicate_of_id else None

    def get_allowed_statuses(self, obj) -> list[str]:
        m = self.context.get("membership")
        return sorted(services.allowed_moves(m, obj)) if m else []

    def get_can_edit(self, obj) -> bool:
        m = self.context.get("membership")
        return bool(m and services.can_edit_details(m, obj))


class BugDetailSerializer(BugSerializer):
    attachments = BugAttachmentSerializer(many=True, read_only=True)
    activity = BugActivitySerializer(many=True, read_only=True)

    class Meta(BugSerializer.Meta):
        fields = BugSerializer.Meta.fields + ("attachments", "activity")


class TestCaseSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=200)
    steps = serializers.ListField(child=serializers.CharField(max_length=300), max_length=15)
    expected = serializers.CharField(max_length=500, allow_blank=True)


class BugWriteSerializer(ScopedSerializerMixin, serializers.ModelSerializer):
    project = serializers.PrimaryKeyRelatedField(queryset=Project.objects.all())
    task = serializers.PrimaryKeyRelatedField(queryset=Task.objects.all(), allow_null=True, required=False)
    assignee = serializers.PrimaryKeyRelatedField(queryset=User.objects.all(), allow_null=True, required=False)
    duplicate_of = serializers.PrimaryKeyRelatedField(queryset=BugReport.objects.all(), allow_null=True, required=False)
    test_cases = TestCaseSerializer(many=True, required=False, max_length=10)

    class Meta:
        model = BugReport
        fields = (
            "project", "task", "title", "description", "steps_to_reproduce", "expected_result", "actual_result",
            "environment", "severity", "priority", "assignee", "duplicate_of", "test_cases", "resolution",
        )
        extra_kwargs = {"title": {"min_length": 3}}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        m = self.context.get("membership")
        if m is not None:
            self.fields["task"].queryset = Task.objects.filter(organization_id=m.organization_id)
            self.fields["duplicate_of"].queryset = services.visible_bugs(m)
        if self.instance is not None:
            self.fields["project"].read_only = True


class StatusChangeSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=BugReport.Status.choices)
    resolution = serializers.CharField(required=False, allow_blank=True, max_length=4000)


class AttachmentUploadSerializer(serializers.Serializer):
    file = serializers.FileField()


class BugAssistInputSerializer(ScopedSerializerMixin, serializers.Serializer):
    project = serializers.PrimaryKeyRelatedField(queryset=Project.objects.all())
    title = serializers.CharField(max_length=240)
    description = serializers.CharField(required=False, allow_blank=True, default="")
    steps_to_reproduce = serializers.CharField(required=False, allow_blank=True, default="")
    expected_result = serializers.CharField(required=False, allow_blank=True, default="")
    actual_result = serializers.CharField(required=False, allow_blank=True, default="")
    environment = serializers.CharField(required=False, allow_blank=True, default="", max_length=200)
    exclude = serializers.UUIDField(required=False, allow_null=True)


class SimilarBugSerializer(serializers.Serializer):
    id = serializers.UUIDField(source="bug.id")
    code = serializers.CharField(source="bug.code")
    title = serializers.CharField(source="bug.title")
    status = serializers.CharField(source="bug.status")
    score = serializers.FloatField()


class BugSuggestionSerializer(serializers.Serializer):
    title = serializers.CharField()
    description = serializers.CharField()
    steps_to_reproduce = serializers.ListField(child=serializers.CharField())
    expected_result = serializers.CharField()
    actual_result = serializers.CharField()
    severity = serializers.CharField()
    severity_reason = serializers.CharField()
    missing_information = serializers.ListField(child=serializers.CharField())
    test_cases = TestCaseSerializer(many=True)


class BugAssistResultSerializer(serializers.Serializer):
    suggestion = BugSuggestionSerializer()
    similar = SimilarBugSerializer(many=True)
    provider = serializers.CharField()
    model_name = serializers.CharField()
    is_demo = serializers.BooleanField()


class QASummaryInputSerializer(ScopedSerializerMixin, serializers.Serializer):
    project = serializers.PrimaryKeyRelatedField(queryset=Project.objects.all())


class QASummaryResultSerializer(serializers.Serializer):
    facts = serializers.JSONField()
    headline = serializers.CharField()
    summary = serializers.CharField()
    risks = serializers.ListField(child=serializers.CharField())
    next_steps = serializers.ListField(child=serializers.CharField())
    provider = serializers.CharField()
    model_name = serializers.CharField()
    is_demo = serializers.BooleanField()
