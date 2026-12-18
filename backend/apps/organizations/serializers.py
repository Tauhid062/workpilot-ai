from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.core import rbac
from apps.core.models import AuditLog

from .models import Invitation, Organization, OrganizationMembership, Role


class OrganizationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Organization
        fields = [
            "id",
            "name",
            "slug",
            "kind",
            "plan",
            "work_type",
            "team_size",
            "website",
            "logo_url",
            "timezone",
            "currency",
            "created_at",
        ]
        read_only_fields = ["id", "slug", "kind", "plan", "created_at"]

    def validate_name(self, value):
        value = value.strip()
        if len(value) < 2:
            raise serializers.ValidationError("Use at least 2 characters.")
        return value

    def validate_currency(self, value):
        value = value.upper()
        if len(value) != 3 or not value.isalpha():
            raise serializers.ValidationError("Use a 3-letter currency code, like USD.")
        return value


class OrganizationCreateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=120, min_length=2)
    kind = serializers.ChoiceField(choices=Organization.Kind.choices, default=Organization.Kind.COMPANY)
    work_type = serializers.CharField(max_length=120, required=False, allow_blank=True)
    team_size = serializers.CharField(max_length=10, required=False, allow_blank=True)


class WorkspaceSerializer(serializers.Serializer):
    """A workspace as seen by the current user: the org, their role and the
    permission codenames that role grants."""

    organization = OrganizationSerializer()
    role = serializers.CharField(source="role.key")
    role_name = serializers.CharField(source="role.name")
    permissions = serializers.SerializerMethodField()
    member_count = serializers.IntegerField(read_only=True, default=None)

    @extend_schema_field(serializers.ListField(child=serializers.CharField()))
    def get_permissions(self, membership):
        return sorted(membership.permission_codenames())


class MemberUserSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    email = serializers.EmailField()
    full_name = serializers.CharField()
    job_title = serializers.CharField()
    avatar_url = serializers.CharField()


class MemberSerializer(serializers.ModelSerializer):
    user = MemberUserSerializer(read_only=True)
    role = serializers.CharField(source="role.key", read_only=True)
    role_name = serializers.CharField(source="role.name", read_only=True)

    class Meta:
        model = OrganizationMembership
        fields = ["id", "user", "role", "role_name", "status", "title", "created_at"]
        read_only_fields = fields


class MemberRoleSerializer(serializers.Serializer):
    role = serializers.ChoiceField(choices=rbac.ROLE_KEYS)


class InvitationSerializer(serializers.ModelSerializer):
    role = serializers.CharField(source="role.key", read_only=True)
    role_name = serializers.CharField(source="role.name", read_only=True)
    invited_by_name = serializers.CharField(source="invited_by.full_name", read_only=True, default="")
    is_expired = serializers.BooleanField(read_only=True)

    class Meta:
        model = Invitation
        fields = [
            "id",
            "email",
            "role",
            "role_name",
            "status",
            "message",
            "invited_by_name",
            "expires_at",
            "is_expired",
            "created_at",
        ]
        read_only_fields = fields


class InvitationCreateSerializer(serializers.Serializer):
    email = serializers.EmailField()
    role = serializers.ChoiceField(choices=rbac.ROLE_KEYS)
    message = serializers.CharField(max_length=500, required=False, allow_blank=True)


class InvitationPreviewSerializer(serializers.Serializer):
    organization_name = serializers.CharField(source="organization.name")
    organization_kind = serializers.CharField(source="organization.kind")
    role = serializers.CharField(source="role.key")
    role_name = serializers.CharField(source="role.name")
    email = serializers.EmailField()
    invited_by_name = serializers.CharField(source="invited_by.full_name", default="")
    status = serializers.CharField()
    is_expired = serializers.BooleanField()
    expires_at = serializers.DateTimeField()


class MyInvitationSerializer(InvitationSerializer):
    organization_name = serializers.CharField(source="organization.name", read_only=True)

    class Meta(InvitationSerializer.Meta):
        fields = InvitationSerializer.Meta.fields + ["organization_name"]


class RoleSerializer(serializers.ModelSerializer):
    permissions = serializers.SlugRelatedField(many=True, read_only=True, slug_field="codename")
    assignable_by = serializers.SerializerMethodField()

    class Meta:
        model = Role
        fields = ["key", "name", "description", "permissions", "assignable_by"]

    @extend_schema_field(serializers.ListField(child=serializers.CharField()))
    def get_assignable_by(self, role):
        return sorted(k for k, targets in rbac.ASSIGNABLE_ROLES.items() if role.key in targets)


class AuditLogSerializer(serializers.ModelSerializer):
    actor_name = serializers.CharField(source="actor.full_name", default=None, read_only=True)
    actor_email = serializers.CharField(source="actor.email", default=None, read_only=True)
    organization_name = serializers.CharField(source="organization.name", default=None, read_only=True)

    class Meta:
        model = AuditLog
        fields = [
            "id",
            "action",
            "actor_name",
            "actor_email",
            "organization_name",
            "target_type",
            "target_label",
            "metadata",
            "ip_address",
            "created_at",
        ]
        read_only_fields = fields
