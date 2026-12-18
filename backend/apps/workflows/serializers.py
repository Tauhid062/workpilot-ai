from rest_framework import serializers

from apps.projects.serializers import UserMiniSerializer

from . import registry, validation
from .models import Workflow, WorkflowApproval, WorkflowExecution, WorkflowExecutionLog


def _label(key):
    nt = registry.get(key)
    return nt.label if nt else ""


class WorkflowSerializer(serializers.ModelSerializer):
    trigger_label = serializers.SerializerMethodField()
    run_as = UserMiniSerializer(read_only=True)
    runs_7d = serializers.IntegerField(read_only=True, default=0)
    failed_7d = serializers.IntegerField(read_only=True, default=0)
    waiting = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Workflow
        fields = ("id", "name", "description", "trigger_type", "trigger_label", "is_active", "version", "run_as",
                  "activated_at", "last_run_at", "created_at", "updated_at", "runs_7d", "failed_7d", "waiting")
        read_only_fields = fields

    def get_trigger_label(self, obj) -> str:
        return _label(obj.trigger_type)


class WorkflowDetailSerializer(WorkflowSerializer):
    issues = serializers.SerializerMethodField()

    class Meta(WorkflowSerializer.Meta):
        fields = (*WorkflowSerializer.Meta.fields, "graph", "max_attempts", "retry_delay_seconds", "issues")
        read_only_fields = fields

    def get_issues(self, obj) -> list[dict]:
        return validation.issues(obj.graph, org_id=obj.organization_id)


class WorkflowWriteSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=120)
    description = serializers.CharField(required=False, allow_blank=True, max_length=2000)
    graph = serializers.JSONField(required=False)
    max_attempts = serializers.IntegerField(required=False, min_value=1, max_value=5)
    retry_delay_seconds = serializers.IntegerField(required=False, min_value=10, max_value=3600)


class GraphSerializer(serializers.Serializer):
    graph = serializers.JSONField()


class TestSerializer(serializers.Serializer):
    graph = serializers.JSONField(required=False)
    record_id = serializers.UUIDField(required=False, allow_null=True)


class FromTemplateSerializer(serializers.Serializer):
    key = serializers.CharField(max_length=60)


class LogSerializer(serializers.ModelSerializer):
    class Meta:
        model = WorkflowExecutionLog
        fields = ("id", "node_id", "node_type", "level", "message", "data", "attempt", "created_at")


class ApprovalMiniSerializer(serializers.ModelSerializer):
    decided_by = UserMiniSerializer(read_only=True)

    class Meta:
        model = WorkflowApproval
        fields = ("id", "node_id", "title", "status", "expires_at", "decided_by", "decided_at", "note")


class ExecutionSerializer(serializers.ModelSerializer):
    workflow_name = serializers.CharField(source="workflow.name", read_only=True)
    event_label = serializers.SerializerMethodField()
    triggered_by = UserMiniSerializer(read_only=True)

    class Meta:
        model = WorkflowExecution
        fields = ("id", "workflow", "workflow_name", "status", "is_test", "event_type", "event_label", "version",
                  "attempts", "max_attempts", "next_retry_at", "error_message", "error_node", "triggered_by",
                  "started_at", "finished_at", "created_at")

    def get_event_label(self, obj) -> str:
        return _label(obj.event_type)


class ExecutionDetailSerializer(ExecutionSerializer):
    logs = LogSerializer(many=True, read_only=True)
    approvals = ApprovalMiniSerializer(many=True, read_only=True)
    done = serializers.SerializerMethodField()

    class Meta(ExecutionSerializer.Meta):
        fields = (*ExecutionSerializer.Meta.fields, "graph", "payload", "done", "logs", "approvals")

    def get_done(self, obj) -> list[str]:
        return (obj.state or {}).get("done", [])


class ApprovalSerializer(serializers.ModelSerializer):
    workflow = serializers.SerializerMethodField()
    project = serializers.SerializerMethodField()
    decided_by = UserMiniSerializer(read_only=True)
    approver_label = serializers.CharField(source="get_approver_display", read_only=True)
    can_decide = serializers.SerializerMethodField()

    class Meta:
        model = WorkflowApproval
        fields = ("id", "execution", "node_id", "title", "message", "approver", "approver_label", "status", "workflow",
                  "project", "expires_at", "decided_by", "decided_at", "note", "created_at", "can_decide")

    def get_workflow(self, obj) -> dict:
        wf = obj.execution.workflow
        return {"id": str(wf.pk), "name": wf.name}

    def get_project(self, obj) -> dict | None:
        return {"id": str(obj.project_id), "name": obj.project.name} if obj.project_id else None

    def get_can_decide(self, obj) -> bool:
        from . import engine

        membership = self.context.get("membership")
        return bool(membership and obj.status == WorkflowApproval.Status.PENDING and engine.can_decide(obj, membership))


class ApprovalDecisionSerializer(serializers.Serializer):
    note = serializers.CharField(required=False, allow_blank=True, max_length=2000)
