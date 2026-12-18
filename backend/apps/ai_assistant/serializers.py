from rest_framework import serializers

from apps.projects.serializers import UserMiniSerializer

from . import schemas
from .models import AIConversation, AIMessage, CommunicationDraft, ProjectPlan, ProjectRequirement


class RefSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()


class ProjectRefSerializer(RefSerializer):
    key = serializers.CharField()


class AIMetaMixin(serializers.Serializer):
    provider = serializers.CharField(read_only=True)
    model_name = serializers.CharField(read_only=True)
    is_demo = serializers.BooleanField(read_only=True)


# --- requirements -------------------------------------------------------------
class RequirementListSerializer(AIMetaMixin, serializers.ModelSerializer):
    client = RefSerializer(read_only=True)
    converted_project = ProjectRefSerializer(read_only=True)
    created_by = UserMiniSerializer(read_only=True)

    class Meta:
        model = ProjectRequirement
        fields = (
            "id", "title", "status", "client", "client_request", "converted_project", "created_by",
            "provider", "model_name", "is_demo", "created_at", "updated_at",
        )
        read_only_fields = fields


class RequirementSerializer(RequirementListSerializer):
    class Meta(RequirementListSerializer.Meta):
        fields = (*RequirementListSerializer.Meta.fields, "input_text", "analysis", "decisions")
        read_only_fields = fields


class RequirementRenameSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProjectRequirement
        fields = ("title",)


class AnalyzeSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")
    text = serializers.CharField(max_length=20000)
    client_id = serializers.UUIDField(required=False, allow_null=True)
    client_request_id = serializers.UUIDField(required=False, allow_null=True)


SECTION_CHOICES = list(schemas.REQUIREMENT_SECTIONS)


class RegenerateSerializer(serializers.Serializer):
    section = serializers.ChoiceField(choices=SECTION_CHOICES)
    instructions = serializers.CharField(max_length=2000, required=False, allow_blank=True, default="")


class DecisionSerializer(serializers.Serializer):
    section = serializers.ChoiceField(choices=schemas.ITEM_SECTIONS)
    item_id = serializers.CharField(max_length=20)
    decision = serializers.ChoiceField(choices=["accepted", "rejected", "clear"])


class SectionEditSerializer(serializers.Serializer):
    section = serializers.ChoiceField(choices=SECTION_CHOICES)
    value = serializers.JSONField()


class ConvertSerializer(serializers.Serializer):
    confirm = serializers.BooleanField()
    name = serializers.CharField(max_length=160, required=False, allow_blank=True, default="")
    key = serializers.CharField(max_length=6, required=False, allow_blank=True, default="")
    client_id = serializers.UUIDField(required=False, allow_null=True)
    start_date = serializers.DateField(required=False, allow_null=True)
    due_date = serializers.DateField(required=False, allow_null=True)
    include_milestones = serializers.BooleanField(default=True)
    include_tasks = serializers.BooleanField(default=True)

    def validate(self, attrs):
        if attrs.get("start_date") and attrs.get("due_date") and attrs["due_date"] < attrs["start_date"]:
            raise serializers.ValidationError({"due_date": "The due date can't be before the start date."})
        return attrs


# --- planner ------------------------------------------------------------------
class PlanInputSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")
    description = serializers.CharField(max_length=20000, required=False, allow_blank=True, default="")
    requirements = serializers.CharField(max_length=20000, required=False, allow_blank=True, default="")
    team_size = serializers.IntegerField(min_value=1, max_value=200, required=False, allow_null=True)
    skills = serializers.ListField(child=serializers.CharField(max_length=40), max_length=30, required=False, default=list)
    budget = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=0, required=False, allow_null=True)
    currency = serializers.CharField(max_length=3, required=False, allow_blank=True, default="USD")
    start_date = serializers.DateField(required=False, allow_null=True)
    deadline = serializers.DateField(required=False, allow_null=True)
    project_id = serializers.UUIDField(required=False, allow_null=True)
    requirement_id = serializers.UUIDField(required=False, allow_null=True)


class PlanSerializer(AIMetaMixin, serializers.ModelSerializer):
    project = ProjectRefSerializer(read_only=True)
    applied_project = ProjectRefSerializer(read_only=True)
    created_by = UserMiniSerializer(read_only=True)
    assignee_suggestions = serializers.SerializerMethodField()

    class Meta:
        model = ProjectPlan
        fields = (
            "id", "title", "status", "inputs", "plan", "project", "requirement", "applied_project", "applied_at",
            "created_by", "assignee_suggestions", "provider", "model_name", "is_demo", "created_at", "updated_at",
        )
        read_only_fields = fields

    def get_assignee_suggestions(self, obj) -> dict:
        from .services import suggest_assignees

        if not self.context.get("with_suggestions") or obj.status != ProjectPlan.Status.DRAFT:
            return {}
        return suggest_assignees(obj, obj.organization_id)


class ApplyPlanSerializer(serializers.Serializer):
    confirm = serializers.BooleanField()
    project_id = serializers.UUIDField(required=False, allow_null=True)
    name = serializers.CharField(max_length=160, required=False, allow_blank=True, default="")
    key = serializers.CharField(max_length=6, required=False, allow_blank=True, default="")
    client_id = serializers.UUIDField(required=False, allow_null=True)
    start_date = serializers.DateField(required=False, allow_null=True)
    assignments = serializers.DictField(child=serializers.UUIDField(allow_null=True), required=False, default=dict)


# --- communication ------------------------------------------------------------
class DraftInputSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=CommunicationDraft.Kind.choices)
    tone = serializers.ChoiceField(choices=CommunicationDraft.Tone.choices, default="professional")
    project_id = serializers.UUIDField(required=False, allow_null=True)
    client_id = serializers.UUIDField(required=False, allow_null=True)
    recipient_name = serializers.CharField(max_length=120, required=False, allow_blank=True, default="")
    instructions = serializers.CharField(max_length=10000, required=False, allow_blank=True, default="")
    source_text = serializers.CharField(max_length=20000, required=False, allow_blank=True, default="")


class DraftSerializer(AIMetaMixin, serializers.ModelSerializer):
    project = ProjectRefSerializer(read_only=True)
    client = RefSerializer(read_only=True)
    approved_by = UserMiniSerializer(read_only=True)

    class Meta:
        model = CommunicationDraft
        fields = (
            "id", "kind", "tone", "subject", "body", "key_points", "status", "inputs", "project", "client",
            "approved_by", "approved_at", "provider", "model_name", "is_demo", "created_at", "updated_at",
        )
        read_only_fields = tuple(f for f in fields if f not in ("subject", "body"))


# --- assistant ----------------------------------------------------------------
class MessageSerializer(AIMetaMixin, serializers.ModelSerializer):
    class Meta:
        model = AIMessage
        fields = ("id", "role", "content", "tool_calls", "sources", "pending_action", "provider", "model_name", "is_demo", "created_at")
        read_only_fields = fields


class ConversationSerializer(serializers.ModelSerializer):
    class Meta:
        model = AIConversation
        fields = ("id", "title", "created_at", "updated_at")
        read_only_fields = ("id", "created_at", "updated_at")


class ConversationDetailSerializer(ConversationSerializer):
    messages = serializers.SerializerMethodField()

    class Meta(ConversationSerializer.Meta):
        fields = (*ConversationSerializer.Meta.fields, "messages")

    def get_messages(self, obj) -> list:
        return MessageSerializer(obj.messages.order_by("created_at"), many=True).data


class ChatSerializer(serializers.Serializer):
    conversation_id = serializers.UUIDField(required=False, allow_null=True)
    message = serializers.CharField(max_length=4000)


class ChatResultSerializer(serializers.Serializer):
    conversation = ConversationSerializer()
    message = MessageSerializer()
