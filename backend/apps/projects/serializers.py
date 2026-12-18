from django.contrib.auth import get_user_model
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.clients.models import Client
from apps.organizations.models import OrganizationMembership

from . import access
from .models import ActivityLog, Milestone, Project, ProjectMember, SubTask, Task, TaskComment

User = get_user_model()


class UserMiniSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    full_name = serializers.CharField()
    email = serializers.EmailField()
    avatar_url = serializers.CharField()
    job_title = serializers.CharField()


class ScopedSerializerMixin:
    """Limits related-object choices to the active workspace, so nobody can
    point a project at another workspace's client or user."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        membership = self.context.get("membership")
        if membership is None:
            return
        org_id = membership.organization_id
        member_users = User.objects.filter(
            memberships__organization_id=org_id,
            memberships__status=OrganizationMembership.Status.ACTIVE,
        )
        for name, field in self.fields.items():
            target = getattr(field, "child_relation", field)
            if not isinstance(target, serializers.PrimaryKeyRelatedField) or target.read_only:
                continue
            model = target.queryset.model if target.queryset is not None else None
            if model is User:
                target.queryset = member_users
            elif model is Client:
                target.queryset = Client.objects.filter(organization_id=org_id)
            elif model is Project:
                target.queryset = access.visible_projects(membership)
            elif model is Milestone:
                target.queryset = Milestone.objects.filter(project__organization_id=org_id)


class ClientMiniSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    company = serializers.CharField()


class ProjectSerializer(serializers.ModelSerializer):
    client = ClientMiniSerializer(read_only=True)
    lead = UserMiniSerializer(read_only=True)
    task_count = serializers.IntegerField(read_only=True, default=0)
    done_count = serializers.IntegerField(read_only=True, default=0)
    overdue_count = serializers.IntegerField(read_only=True, default=0)
    member_count = serializers.IntegerField(read_only=True, default=0)
    progress = serializers.SerializerMethodField()
    can_manage = serializers.SerializerMethodField()

    class Meta:
        model = Project
        fields = [
            "id",
            "name",
            "key",
            "description",
            "status",
            "priority",
            "color",
            "start_date",
            "due_date",
            "budget",
            "currency",
            "client",
            "lead",
            "task_count",
            "done_count",
            "overdue_count",
            "member_count",
            "progress",
            "can_manage",
            "completed_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    @extend_schema_field(serializers.IntegerField())
    def get_progress(self, obj):
        total = getattr(obj, "task_count", 0) or 0
        return round(100 * (getattr(obj, "done_count", 0) or 0) / total) if total else 0

    @extend_schema_field(serializers.BooleanField())
    def get_can_manage(self, obj):
        # Only projects the caller can see are ever serialized, so the
        # permission alone decides.
        membership = self.context.get("membership")
        return bool(membership and membership.has_perm("projects.manage") and not access.is_client(membership))

    def to_representation(self, obj):
        data = super().to_representation(obj)
        membership = self.context.get("membership")
        if membership is not None and access.is_client(membership):
            data.pop("budget", None)  # internal commercial detail
        return data


class ProjectWriteSerializer(ScopedSerializerMixin, serializers.ModelSerializer):
    client = serializers.PrimaryKeyRelatedField(queryset=Client.objects.all(), allow_null=True, required=False)
    lead = serializers.PrimaryKeyRelatedField(queryset=User.objects.all(), allow_null=True, required=False)
    member_ids = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.all(), many=True, required=False, write_only=True
    )
    key = serializers.RegexField(r"^[A-Za-z][A-Za-z0-9]{1,5}$", required=False, allow_blank=True,
                                 error_messages={"invalid": "Use 2–6 letters or digits, starting with a letter."})
    color = serializers.RegexField(r"^#[0-9a-fA-F]{6}$", required=False)

    class Meta:
        model = Project
        fields = [
            "name",
            "key",
            "description",
            "status",
            "priority",
            "color",
            "start_date",
            "due_date",
            "budget",
            "currency",
            "client",
            "lead",
            "member_ids",
        ]

    def validate_name(self, value):
        value = value.strip()
        if len(value) < 2:
            raise serializers.ValidationError("Use at least 2 characters.")
        return value

    def validate_budget(self, value):
        if value is not None and value < 0:
            raise serializers.ValidationError("Budget can't be negative.")
        return value

    def validate(self, attrs):
        start = attrs.get("start_date", getattr(self.instance, "start_date", None))
        due = attrs.get("due_date", getattr(self.instance, "due_date", None))
        if start and due and due < start:
            raise serializers.ValidationError({"due_date": "The due date is before the start date."})
        return attrs


class ProjectMemberSerializer(serializers.ModelSerializer):
    user = UserMiniSerializer(read_only=True)

    class Meta:
        model = ProjectMember
        fields = ["id", "user", "role", "created_at"]
        read_only_fields = fields


class ProjectMemberAddSerializer(serializers.Serializer):
    user = serializers.PrimaryKeyRelatedField(queryset=User.objects.all())
    role = serializers.ChoiceField(choices=ProjectMember.Role.choices, default=ProjectMember.Role.MEMBER)


class MilestoneSerializer(ScopedSerializerMixin, serializers.ModelSerializer):
    project = serializers.PrimaryKeyRelatedField(queryset=Project.objects.all())
    task_count = serializers.IntegerField(read_only=True, default=0)
    done_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Milestone
        fields = [
            "id",
            "project",
            "title",
            "description",
            "start_date",
            "due_date",
            "status",
            "position",
            "completed_at",
            "task_count",
            "done_count",
            "created_at",
        ]
        read_only_fields = ["id", "completed_at", "created_at"]

    def validate(self, attrs):
        if self.instance is not None and "project" in attrs and attrs["project"] != self.instance.project:
            raise serializers.ValidationError({"project": "A milestone can't move to another project."})
        start = attrs.get("start_date", getattr(self.instance, "start_date", None))
        due = attrs.get("due_date", getattr(self.instance, "due_date", None))
        if start and due and due < start:
            raise serializers.ValidationError({"due_date": "The due date is before the start date."})
        return attrs


class ProjectMiniSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    key = serializers.CharField()
    color = serializers.CharField()


class TaskSerializer(serializers.ModelSerializer):
    code = serializers.CharField(read_only=True)
    project = ProjectMiniSerializer(read_only=True)
    assignee = UserMiniSerializer(read_only=True, allow_null=True)
    reporter = UserMiniSerializer(read_only=True, allow_null=True)
    milestone = serializers.PrimaryKeyRelatedField(read_only=True)
    milestone_title = serializers.CharField(source="milestone.title", read_only=True, default=None)
    is_overdue = serializers.BooleanField(read_only=True)
    subtask_count = serializers.IntegerField(read_only=True, default=0)
    subtask_done = serializers.IntegerField(read_only=True, default=0)
    comment_count = serializers.IntegerField(read_only=True, default=0)
    editable_fields = serializers.SerializerMethodField()

    class Meta:
        model = Task
        fields = [
            "id",
            "code",
            "number",
            "project",
            "milestone",
            "milestone_title",
            "title",
            "description",
            "status",
            "priority",
            "assignee",
            "reporter",
            "start_date",
            "due_date",
            "estimate_hours",
            "labels",
            "position",
            "completed_at",
            "is_overdue",
            "subtask_count",
            "subtask_done",
            "comment_count",
            "editable_fields",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    @extend_schema_field(serializers.ListField(child=serializers.CharField()))
    def get_editable_fields(self, obj):
        membership = self.context.get("membership")
        scope = access.task_edit_scope(membership, obj) if membership else None
        if scope is None:
            return []
        return ["*"] if "*" in scope else sorted(scope)


class TaskWriteSerializer(ScopedSerializerMixin, serializers.ModelSerializer):
    project = serializers.PrimaryKeyRelatedField(queryset=Project.objects.all())
    milestone = serializers.PrimaryKeyRelatedField(queryset=Milestone.objects.all(), allow_null=True, required=False)
    assignee = serializers.PrimaryKeyRelatedField(queryset=User.objects.all(), allow_null=True, required=False)
    labels = serializers.ListField(
        child=serializers.CharField(max_length=30), required=False, max_length=10
    )

    class Meta:
        model = Task
        fields = [
            "project",
            "milestone",
            "title",
            "description",
            "status",
            "priority",
            "assignee",
            "start_date",
            "due_date",
            "estimate_hours",
            "labels",
        ]

    def validate_title(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Give the task a title.")
        return value

    def validate_estimate_hours(self, value):
        if value is not None and value < 0:
            raise serializers.ValidationError("Estimate can't be negative.")
        return value

    def validate(self, attrs):
        if self.instance is not None and "project" in attrs and attrs["project"] != self.instance.project:
            raise serializers.ValidationError({"project": "Tasks can't move between projects yet."})
        start = attrs.get("start_date", getattr(self.instance, "start_date", None))
        due = attrs.get("due_date", getattr(self.instance, "due_date", None))
        if start and due and due < start:
            raise serializers.ValidationError({"due_date": "The due date is before the start date."})
        return attrs


class TaskMoveSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=Task.Status.choices)
    after_id = serializers.UUIDField(required=False, allow_null=True)
    before_id = serializers.UUIDField(required=False, allow_null=True)


class SubTaskSerializer(serializers.ModelSerializer):
    class Meta:
        model = SubTask
        fields = ["id", "title", "is_done", "position", "completed_at", "created_at"]
        read_only_fields = ["id", "completed_at", "created_at"]

    def validate_title(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Write something first.")
        return value


class CommentSerializer(serializers.ModelSerializer):
    author = UserMiniSerializer(read_only=True, allow_null=True)

    class Meta:
        model = TaskComment
        fields = ["id", "author", "body", "is_internal", "edited_at", "created_at"]
        read_only_fields = ["id", "author", "edited_at", "created_at"]

    def validate_body(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Write something first.")
        if len(value) > 10000:
            raise serializers.ValidationError("Keep comments under 10,000 characters.")
        return value


class ActivitySerializer(serializers.ModelSerializer):
    actor = UserMiniSerializer(read_only=True, allow_null=True)
    task_code = serializers.SerializerMethodField()
    task_title = serializers.CharField(source="task.title", read_only=True, default=None)
    project_name = serializers.CharField(source="project.name", read_only=True)

    class Meta:
        model = ActivityLog
        fields = [
            "id",
            "verb",
            "field",
            "from_value",
            "to_value",
            "actor",
            "task",
            "task_code",
            "task_title",
            "project",
            "project_name",
            "created_at",
        ]
        read_only_fields = fields

    @extend_schema_field(serializers.CharField(allow_null=True))
    def get_task_code(self, obj):
        return f"{obj.project.key}-{obj.task.number}" if obj.task_id else None
