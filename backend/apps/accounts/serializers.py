from django.contrib.auth import authenticate, get_user_model, password_validation
from rest_framework import serializers

User = get_user_model()

GOAL_CHOICES = [
    "deliver_faster",
    "automate_operations",
    "improve_client_communication",
    "track_team_workload",
    "get_paid_on_time",
    "plan_projects_with_ai",
]


class MembershipBriefSerializer(serializers.Serializer):
    organization_id = serializers.UUIDField(source="organization.id")
    organization_name = serializers.CharField(source="organization.name")
    organization_slug = serializers.CharField(source="organization.slug")
    organization_kind = serializers.CharField(source="organization.kind")
    role = serializers.CharField(source="role.key")
    role_name = serializers.CharField(source="role.name")


class UserSerializer(serializers.ModelSerializer):
    is_email_verified = serializers.BooleanField(read_only=True)
    is_onboarded = serializers.BooleanField(read_only=True)
    is_super_admin = serializers.BooleanField(source="is_superuser", read_only=True)

    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "full_name",
            "job_title",
            "avatar_url",
            "timezone",
            "account_type",
            "work_type",
            "team_size",
            "goals",
            "is_email_verified",
            "is_onboarded",
            "is_super_admin",
            "last_active_organization",
            "date_joined",
        ]
        read_only_fields = [
            "id",
            "email",
            "account_type",
            "work_type",
            "team_size",
            "goals",
            "date_joined",
        ]

    def validate_last_active_organization(self, org):
        if org is None:
            return org
        user = self.instance
        if not user.memberships.filter(organization=org, status="active", organization__deleted_at__isnull=True).exists():
            raise serializers.ValidationError("You are not a member of this workspace.")
        return org

    def validate_timezone(self, value):
        import zoneinfo

        if value not in zoneinfo.available_timezones():
            raise serializers.ValidationError("Unknown time zone.")
        return value


class RegisterSerializer(serializers.Serializer):
    full_name = serializers.CharField(max_length=150, min_length=2)
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate_email(self, value):
        return value.strip().lower()

    def validate(self, attrs):
        candidate = User(email=attrs["email"], full_name=attrs["full_name"])
        password_validation.validate_password(attrs["password"], user=candidate)
        return attrs


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate(self, attrs):
        user = authenticate(
            request=self.context.get("request"), email=attrs["email"].strip().lower(), password=attrs["password"]
        )
        if user is None:
            raise serializers.ValidationError("Email or password is incorrect.", code="invalid_credentials")
        attrs["user"] = user
        return attrs


class TokenSerializer(serializers.Serializer):
    token = serializers.CharField()


class EmailSerializer(serializers.Serializer):
    email = serializers.EmailField()


class PasswordResetSerializer(serializers.Serializer):
    uid = serializers.CharField()
    token = serializers.CharField()
    new_password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate_new_password(self, value):
        password_validation.validate_password(value)
        return value


class PasswordChangeSerializer(serializers.Serializer):
    current_password = serializers.CharField(write_only=True, trim_whitespace=False)
    new_password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate_current_password(self, value):
        if not self.context["request"].user.check_password(value):
            raise serializers.ValidationError("Current password is incorrect.")
        return value

    def validate_new_password(self, value):
        password_validation.validate_password(value, user=self.context["request"].user)
        return value


class OnboardingSerializer(serializers.Serializer):
    account_type = serializers.ChoiceField(choices=User.AccountType.choices)
    work_type = serializers.CharField(max_length=120, required=False, allow_blank=True)
    team_size = serializers.ChoiceField(choices=User.TeamSize.choices, required=False, allow_blank=True)
    goals = serializers.ListField(
        child=serializers.ChoiceField(choices=GOAL_CHOICES), required=False, max_length=6
    )
    organization_name = serializers.CharField(max_length=120, required=False, allow_blank=True)

    def validate(self, attrs):
        if attrs["account_type"] == User.AccountType.COMPANY_OWNER and not attrs.get("organization_name", "").strip():
            raise serializers.ValidationError({"organization_name": "Give your company workspace a name."})
        return attrs
