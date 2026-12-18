from django.http import HttpResponse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.core.exceptions import ServiceError
from apps.core.permissions import HasOrgPermission

from . import exports, services

RANGE = [OpenApiParameter("from", OpenApiTypes.DATE), OpenApiParameter("to", OpenApiTypes.DATE)]


class AnalyticsViewSet(viewsets.ViewSet):
    """Workspace metrics from stored records only. Needs analytics.view."""

    permission_classes = [IsAuthenticated, HasOrgPermission]
    required_permission = "analytics.view"

    def _export_allowed(self, request):
        from apps.billing.limits import require_feature

        require_feature(request.membership.organization, "analytics_export")

    def _data(self, request):
        start, end = services.parse_range(request.query_params)
        return services.overview(request.membership.organization_id, start, end)

    @extend_schema(parameters=RANGE, responses=OpenApiTypes.OBJECT)
    @action(detail=False, methods=["get"])
    def overview(self, request, org_pk=None):
        return Response(self._data(request))

    @extend_schema(parameters=[*RANGE, OpenApiParameter("section", OpenApiTypes.STR, enum=list(exports.SECTIONS))],
                   responses={(200, "text/csv"): OpenApiTypes.STR})
    @action(detail=False, methods=["get"], url_path="export-csv")
    def export_csv(self, request, org_pk=None):
        self._export_allowed(request)
        section = request.query_params.get("section", "summary")
        if section not in exports.SECTIONS:
            raise ServiceError("Unknown section.", code="bad_section")
        data = self._data(request)
        resp = HttpResponse(exports.to_csv(data, section), content_type="text/csv; charset=utf-8")
        resp["Content-Disposition"] = f'attachment; filename="analytics-{section}-{data["from"]}-{data["to"]}.csv"'
        return resp

    @extend_schema(parameters=RANGE, responses={(200, "application/pdf"): OpenApiTypes.BINARY})
    @action(detail=False, methods=["get"], url_path="export-pdf")
    def export_pdf(self, request, org_pk=None):
        self._export_allowed(request)
        data = self._data(request)
        resp = HttpResponse(exports.to_pdf(data, request.membership.organization.name), content_type="application/pdf")
        resp["Content-Disposition"] = f'attachment; filename="analytics-{data["from"]}-{data["to"]}.pdf"'
        return resp
