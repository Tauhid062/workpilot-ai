from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.core.permissions import HasOrgPermission

from . import limits, plans, services
from .models import BillingRecord
from .serializers import BillingRecordSerializer, ChangePlanSerializer


def summary(org):
    from apps.finance.services import payments_mode

    sub = services.subscription(org)
    plan = plans.get(org.plan)
    return {
        "plan": org.plan, "plan_name": plan["name"], "limits": plan["limits"], "features": plan["features"],
        "usage": limits.usage(org),
        "period": {"start": sub.current_period_start, "end": sub.current_period_end},
        "is_simulated": sub.is_simulated, "payments_mode": payments_mode(),
        "plans": plans.catalog(), "feature_labels": plans.FEATURES,
    }


class BillingViewSet(viewsets.ViewSet):
    """Plan, limits, usage and billing history. Only people with billing.manage."""

    permission_classes = [IsAuthenticated, HasOrgPermission]

    @property
    def required_permission(self):
        return None if self.action == "plans" else "billing.manage"

    @extend_schema(responses=OpenApiTypes.OBJECT)
    def list(self, request, org_pk=None):
        return Response(summary(request.membership.organization))

    @extend_schema(responses=OpenApiTypes.OBJECT)
    @action(detail=False, methods=["get"])
    def plans(self, request, org_pk=None):
        """The plan catalog and this workspace's plan. Any member can read it."""
        org = request.membership.organization
        return Response({"plan": org.plan, "plans": plans.catalog(), "feature_labels": plans.FEATURES})

    @extend_schema(request=ChangePlanSerializer, responses=OpenApiTypes.OBJECT)
    @action(detail=False, methods=["post"], url_path="change-plan")
    def change_plan(self, request, org_pk=None):
        body = ChangePlanSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        org = services.change_plan(request.membership.organization, code=body.validated_data["plan"],
                                   membership=request.membership, request=request)
        return Response(summary(org))

    @extend_schema(responses=BillingRecordSerializer(many=True))
    @action(detail=False, methods=["get"])
    def history(self, request, org_pk=None):
        rows = BillingRecord.objects.filter(organization=request.membership.organization)[:100]
        return Response(BillingRecordSerializer(rows, many=True).data)
