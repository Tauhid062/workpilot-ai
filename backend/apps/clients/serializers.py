from django.contrib.auth import get_user_model
from drf_spectacular.utils import extend_schema_serializer
from rest_framework import serializers

from apps.projects.serializers import UserMiniSerializer

from .models import Client, ClientRequest

User = get_user_model()


class ClientSerializer(serializers.ModelSerializer):
    portal_users = UserMiniSerializer(many=True, read_only=True)
    portal_user_ids = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.all(), many=True, required=False, write_only=True, source="portal_users"
    )
    project_count = serializers.IntegerField(read_only=True, default=0)
    active_project_count = serializers.IntegerField(read_only=True, default=0)
    open_request_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Client
        fields = [
            "id",
            "name",
            "company",
            "email",
            "phone",
            "website",
            "industry",
            "country",
            "notes",
            "status",
            "portal_users",
            "portal_user_ids",
            "project_count",
            "active_project_count",
            "open_request_count",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        membership = self.context.get("membership")
        if membership is not None:
            self.fields["portal_user_ids"].child_relation.queryset = User.objects.filter(
                memberships__organization_id=membership.organization_id
            )

    def validate_name(self, value):
        value = value.strip()
        if len(value) < 2:
            raise serializers.ValidationError("Use at least 2 characters.")
        return value


@extend_schema_serializer(component_name="ClientRequestRecord")
class ClientRequestSerializer(serializers.ModelSerializer):
    client = serializers.PrimaryKeyRelatedField(queryset=Client.objects.all())
    client_name = serializers.CharField(source="client.name", read_only=True)
    project_name = serializers.CharField(source="project.name", read_only=True, default=None)
    submitted_by = UserMiniSerializer(read_only=True, allow_null=True)
    responded_by = UserMiniSerializer(read_only=True, allow_null=True)

    class Meta:
        model = ClientRequest
        fields = [
            "id",
            "client",
            "client_name",
            "project",
            "project_name",
            "kind",
            "title",
            "description",
            "status",
            "submitted_by",
            "response",
            "responded_by",
            "responded_at",
            "created_at",
        ]
        read_only_fields = ["id", "status", "response", "responded_by", "responded_at", "created_at"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        membership = self.context.get("membership")
        if membership is not None:
            from apps.projects.models import Project

            self.fields["client"].queryset = Client.objects.filter(organization_id=membership.organization_id)
            self.fields["project"].queryset = Project.objects.filter(organization_id=membership.organization_id)

    def validate_title(self, value):
        value = value.strip()
        if len(value) < 3:
            raise serializers.ValidationError("Use at least 3 characters.")
        return value


class ClientRequestAnswerSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=[ClientRequest.Status.ACCEPTED, ClientRequest.Status.DECLINED])
    response = serializers.CharField(required=False, allow_blank=True, max_length=4000)
