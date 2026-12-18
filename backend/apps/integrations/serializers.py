from rest_framework import serializers

from .models import EmailDelivery, GitHubActivity, GitHubRepository


class RepositorySerializer(serializers.ModelSerializer):
    project = serializers.SerializerMethodField()
    activity_count = serializers.IntegerField(read_only=True, default=0)
    live_updates = serializers.SerializerMethodField()

    class Meta:
        model = GitHubRepository
        fields = ["id", "github_id", "full_name", "html_url", "is_private", "default_branch", "project", "live_updates",
                  "last_synced_at", "last_event_at", "activity_count", "created_at"]

    def get_project(self, obj) -> dict | None:
        return {"id": str(obj.project_id), "name": obj.project.name, "key": obj.project.key} if obj.project_id else None

    def get_live_updates(self, obj) -> bool:
        return bool(obj.webhook_id)


class LinkRepositorySerializer(serializers.Serializer):
    full_name = serializers.CharField(max_length=200)
    project = serializers.UUIDField(required=False, allow_null=True)


class RepositoryUpdateSerializer(serializers.Serializer):
    project = serializers.UUIDField(allow_null=True)


class GitHubActivitySerializer(serializers.ModelSerializer):
    repository = serializers.CharField(source="repository.full_name")
    tasks = serializers.SerializerMethodField()

    class Meta:
        model = GitHubActivity
        fields = ["id", "kind", "external_id", "number", "title", "url", "author", "state", "occurred_at", "repository",
                  "tasks"]

    def get_tasks(self, obj) -> list[dict]:
        return [{"id": str(t.pk), "code": t.code, "title": t.title, "project_id": str(t.project_id)} for t in obj.tasks.all()]


class SendEmailSerializer(serializers.Serializer):
    recipients = serializers.ListField(child=serializers.EmailField(), min_length=1, max_length=20)


class DeliverySerializer(serializers.ModelSerializer):
    sent_by_name = serializers.SerializerMethodField()

    class Meta:
        model = EmailDelivery
        fields = ["id", "draft", "recipients", "subject", "status", "error", "backend", "sent_by_name", "created_at"]

    def get_sent_by_name(self, obj) -> str:
        return obj.sent_by.full_name if obj.sent_by_id else ""
