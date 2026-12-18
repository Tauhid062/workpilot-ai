"""Platform administration API (Super Admin only)."""
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db import connection
from django.db.models import Count, Q, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.organizations.models import Organization, OrganizationMembership
from apps.projects.models import Project
from apps.organizations.serializers import AuditLogSerializer

from . import audit
from .exceptions import ServiceError
from .models import AuditLog
from .permissions import IsSuperAdmin

User = get_user_model()
ADMIN_PERMS = [IsAuthenticated, IsSuperAdmin]


class AdminOverviewView(APIView):
    permission_classes = ADMIN_PERMS

    @extend_schema(responses={200: OpenApiResponse(description="Platform statistics")})
    def get(self, request):
        now = timezone.now()
        since = now - timedelta(days=30)
        orgs = Organization.objects.all()
        signups = (
            User.objects.filter(date_joined__gte=since)
            .annotate(day=TruncDate("date_joined"))
            .values("day")
            .annotate(count=Count("id"))
            .order_by("day")
        )
        roles = (
            OrganizationMembership.objects.filter(organization__deleted_at__isnull=True)
            .values("role__key", "role__name")
            .annotate(count=Count("id"))
            .order_by("-count")
        )
        plans = orgs.values("plan").annotate(count=Count("id")).order_by("plan")
        active_orgs = (
            AuditLog.objects.filter(created_at__gte=now - timedelta(days=7), organization__isnull=False)
            .values("organization")
            .distinct()
            .count()
        )
        return Response(
            {
                "users": {
                    "total": User.objects.count(),
                    "active": User.objects.filter(is_active=True).count(),
                    "verified": User.objects.filter(email_verified_at__isnull=False).count(),
                    "new_30d": User.objects.filter(date_joined__gte=since).count(),
                },
                "organizations": {
                    "total": orgs.count(),
                    "companies": orgs.filter(kind=Organization.Kind.COMPANY).count(),
                    "freelancers": orgs.filter(kind=Organization.Kind.FREELANCER).count(),
                    "active_7d": active_orgs,
                },
                "signups_30d": [{"date": r["day"].isoformat(), "count": r["count"]} for r in signups],
                "memberships_by_role": [
                    {"role": r["role__key"], "name": r["role__name"], "count": r["count"]} for r in roles
                ],
                "organizations_by_plan": list(plans),
                # Filled in by later phases; reported as null rather than invented.
                "projects_total": Project.objects.count(),
                "ai_usage": platform_ai_usage(),
                # Platform revenue stays null: no real payment provider is connected,
                # and simulated plan charges are not revenue.
                "revenue": None,
                "simulated_plan_charges": _simulated_charges(),
                "database": connection.vendor,
            }
        )


def platform_ai_usage():
    from apps.ai_assistant.models import UsageRecord

    since = timezone.localdate().replace(day=1)
    qs = UsageRecord.objects.filter(created_at__date__gte=since)
    agg = qs.aggregate(
        calls=Count("id"), failed=Count("id", filter=Q(succeeded=False)), demo=Count("id", filter=Q(is_demo=True)),
        input_tokens=Sum("input_tokens"), output_tokens=Sum("output_tokens"),
    )
    return {"since": since.isoformat(), **{k: v or 0 for k, v in agg.items()}}


class AdminUserSerializer(serializers.ModelSerializer):
    workspace_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "full_name",
            "account_type",
            "is_active",
            "is_superuser",
            "email_verified_at",
            "last_login",
            "date_joined",
            "workspace_count",
        ]
        read_only_fields = fields


class AdminUserViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    permission_classes = ADMIN_PERMS
    serializer_class = AdminUserSerializer
    search_fields = ["email", "full_name"]
    ordering_fields = ["date_joined", "last_login", "email"]
    filterset_fields = ["is_active", "account_type", "is_superuser"]

    def get_queryset(self):
        return User.objects.annotate(workspace_count=Count("memberships")).order_by("-date_joined")

    def _set_active(self, request, value):
        user = self.get_object()
        if user == request.user:
            raise ServiceError("You can't deactivate your own account.", code="self_deactivate")
        user.is_active = value
        user.save(update_fields=["is_active", "updated_at"])
        audit.record("admin.user_activated" if value else "admin.user_deactivated", request=request, target=user)
        return Response(self.get_serializer(self.get_queryset().get(pk=user.pk)).data)

    @action(detail=True, methods=["post"])
    def deactivate(self, request, pk=None):
        return self._set_active(request, False)

    @action(detail=True, methods=["post"])
    def activate(self, request, pk=None):
        return self._set_active(request, True)


def _simulated_charges():
    from apps.billing.models import BillingRecord

    qs = BillingRecord.objects.filter(kind=BillingRecord.Kind.CHARGE, is_simulated=True)
    return {"count": qs.count(), "list_price_total_usd": str(qs.aggregate(t=Sum("amount"))["t"] or 0)}


class SetPlanSerializer(serializers.Serializer):
    plan = serializers.ChoiceField(choices=Organization.Plan.choices)


class AdminOrganizationSerializer(serializers.ModelSerializer):
    member_count = serializers.IntegerField(read_only=True)
    owner_email = serializers.CharField(source="created_by.email", default=None, read_only=True)

    class Meta:
        model = Organization
        fields = ["id", "name", "slug", "kind", "plan", "member_count", "owner_email", "created_at", "deleted_at"]
        read_only_fields = fields


class AdminOrganizationViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    permission_classes = ADMIN_PERMS
    serializer_class = AdminOrganizationSerializer
    search_fields = ["name", "slug", "created_by__email"]
    ordering_fields = ["created_at", "name"]
    filterset_fields = ["kind", "plan"]

    @extend_schema(request=SetPlanSerializer, responses=None)
    @action(detail=True, methods=["post"], url_path="set-plan")
    def set_plan(self, request, pk=None):
        """Set any plan, Enterprise included, with no charge. Recorded in billing history and the audit log."""
        from apps.billing import services as billing

        body = SetPlanSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        org = billing.admin_set_plan(self.get_object(), code=body.validated_data["plan"], actor=request.user, request=request)
        return Response(AdminOrganizationSerializer(self.get_queryset().get(pk=org.pk)).data)

    def get_queryset(self):
        return (
            Organization.all_objects.select_related("created_by")
            .annotate(member_count=Count("memberships", filter=Q(memberships__status="active")))
            .order_by("-created_at")
        )


class AdminAuditLogViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    permission_classes = ADMIN_PERMS
    serializer_class = AuditLogSerializer
    search_fields = ["action", "actor__email", "target_label", "organization__name"]
    filterset_fields = ["action"]

    def get_queryset(self):
        return AuditLog.objects.select_related("actor", "organization")
