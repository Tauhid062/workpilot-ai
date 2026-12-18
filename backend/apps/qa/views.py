from django.db.models import Count
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response

from apps.projects.views import OrgScopedMixin

from . import serializers as s
from . import services
from .models import BugAttachment


def _ai(result):
    return {"provider": result.provider, "model_name": result.model, "is_demo": result.is_demo}


class BugViewSet(OrgScopedMixin, viewsets.ModelViewSet):
    """Bug reports. Developers and PMs report; people with bugs.manage triage.
    Clients never see bugs."""

    permission_map = {
        "list": "bugs.report",
        "retrieve": "bugs.report",
        "create": "bugs.report",
        "partial_update": "bugs.report",
        "destroy": "bugs.manage",
        "set_status": "bugs.report",
        "attachments": "bugs.report",
        "delete_attachment": "bugs.report",
        "assist": "bugs.report",
        "similar": "bugs.report",
        "qa_summary": "bugs.report",
        "stats": "bugs.report",
    }
    http_method_names = ["get", "post", "patch", "delete"]
    search_fields = ["title", "description"]
    ordering_fields = ["created_at", "severity", "priority", "status", "number"]
    filterset_fields = ["project", "status", "severity", "priority", "assignee"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return services.BugReport.objects.none()
        qs = services.visible_bugs(self.membership).select_related(
            "project", "task", "reporter", "assignee", "duplicate_of__project"
        )
        if self.request.query_params.get("mine") == "1":
            qs = qs.filter(assignee=self.request.user)
        if self.request.query_params.get("open") == "1":
            qs = qs.filter(status__in=services.OPEN_STATES)
        return qs.annotate(attachment_count=Count("attachments")).order_by("-created_at")

    def get_serializer_class(self):
        if self.action in ("create", "partial_update"):
            return s.BugWriteSerializer
        return s.BugDetailSerializer if self.action == "retrieve" else s.BugSerializer

    def get_object(self):
        obj = super().get_object()
        if self.action == "retrieve":
            obj = (
                self.get_queryset().prefetch_related("attachments", "activity__actor").get(pk=obj.pk)
            )
        return obj

    def _detail(self, bug, code=status.HTTP_200_OK):
        bug = self.get_queryset().prefetch_related("attachments", "activity__actor").get(pk=bug.pk)
        return Response(s.BugDetailSerializer(bug, context=self.get_serializer_context()).data, status=code)

    def create(self, request, *args, **kwargs):
        ser = self.get_serializer(data=request.data)
        ser.is_valid(raise_exception=True)
        data = dict(ser.validated_data)
        data.pop("resolution", None)
        data.pop("duplicate_of", None)
        bug = services.create_bug(membership=self.membership, request=request, **data)
        return self._detail(bug, status.HTTP_201_CREATED)

    def partial_update(self, request, *args, **kwargs):
        bug = self.get_object()
        ser = self.get_serializer(bug, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        services.update_bug(bug, membership=self.membership, request=request, **ser.validated_data)
        return self._detail(bug)

    def perform_destroy(self, instance):
        services.delete_bug(instance, membership=self.membership, request=self.request)

    @extend_schema(request=s.StatusChangeSerializer, responses=s.BugDetailSerializer)
    @action(detail=True, methods=["post"], url_path="status")
    def set_status(self, request, pk=None, org_pk=None):
        bug = self.get_object()
        ser = s.StatusChangeSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        services.change_status(bug, membership=self.membership, request=request, **ser.validated_data)
        return self._detail(bug)

    @extend_schema(request={"multipart/form-data": s.AttachmentUploadSerializer}, responses=s.BugAttachmentSerializer)
    @action(detail=True, methods=["post"], parser_classes=[MultiPartParser])
    def attachments(self, request, pk=None, org_pk=None):
        bug = self.get_object()
        att = services.add_attachment(bug, membership=self.membership, upload=request.FILES.get("file"), request=request)
        return Response(s.BugAttachmentSerializer(att, context={"request": request}).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=None, responses={(200, "application/octet-stream"): bytes, 204: None})
    @action(detail=True, methods=["get", "delete"], url_path=r"attachments/(?P<attachment_pk>[0-9a-f-]+)")
    def delete_attachment(self, request, pk=None, org_pk=None, attachment_pk=None):
        """GET streams the screenshot to people who can see the bug; DELETE removes it.
        Files are never served from a public media URL."""
        bug = self.get_object()
        att = get_object_or_404(BugAttachment, pk=attachment_pk, bug=bug)
        if request.method == "GET":
            ext = att.file.name.rsplit(".", 1)[-1]
            ctype = {"jpg": "image/jpeg", "png": "image/png", "gif": "image/gif", "webp": "image/webp"}.get(ext, "application/octet-stream")
            resp = FileResponse(att.file.open("rb"), content_type=ctype)
            resp["Content-Disposition"] = f'inline; filename="{att.original_name}"'
            resp["X-Content-Type-Options"] = "nosniff"
            resp["Content-Security-Policy"] = "default-src 'none'"
            return resp
        services.delete_attachment(att, membership=self.membership)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(request=s.BugAssistInputSerializer, responses=s.BugAssistResultSerializer)
    @action(detail=False, methods=["post"])
    def assist(self, request, org_pk=None):
        ser = s.BugAssistInputSerializer(data=request.data, context=self.get_serializer_context())
        ser.is_valid(raise_exception=True)
        d = ser.validated_data
        result, similar = services.assist(
            self.membership, project=d["project"], title=d["title"], description=d["description"],
            steps=d["steps_to_reproduce"], expected=d["expected_result"], actual=d["actual_result"],
            environment=d["environment"],
        )
        if d.get("exclude"):
            similar = [x for x in similar if str(x["bug"].pk) != str(d["exclude"])]
        return Response({"suggestion": result.data, "similar": s.SimilarBugSerializer(similar, many=True).data, **_ai(result)})

    @extend_schema(request=s.BugAssistInputSerializer, responses=s.SimilarBugSerializer(many=True))
    @action(detail=False, methods=["post"])
    def similar(self, request, org_pk=None):
        ser = s.BugAssistInputSerializer(data=request.data, context=self.get_serializer_context())
        ser.is_valid(raise_exception=True)
        d = ser.validated_data
        exclude = services.visible_bugs(self.membership).filter(pk=d.get("exclude")).first() if d.get("exclude") else None
        found = services.similar_bugs(self.membership, project=d["project"], title=d["title"],
                                      description=d["description"], exclude=exclude)
        return Response(s.SimilarBugSerializer(found, many=True).data)

    @extend_schema(request=s.QASummaryInputSerializer, responses=s.QASummaryResultSerializer)
    @action(detail=False, methods=["post"], url_path="qa-summary")
    def qa_summary(self, request, org_pk=None):
        ser = s.QASummaryInputSerializer(data=request.data, context=self.get_serializer_context())
        ser.is_valid(raise_exception=True)
        facts, result = services.qa_summary(self.membership, project=ser.validated_data["project"])
        return Response({"facts": facts, **result.data, **_ai(result)})

    @extend_schema(responses=s.QASummaryInputSerializer)
    @action(detail=False, methods=["get"])
    def stats(self, request, org_pk=None):
        qs = self.filter_queryset(self.get_queryset())
        by_status = dict(qs.order_by().values_list("status").annotate(n=Count("id")))
        open_qs = qs.filter(status__in=services.OPEN_STATES)
        by_sev = dict(open_qs.order_by().values_list("severity").annotate(n=Count("id")))
        return Response({
            "total": qs.count(), "open": open_qs.count(),
            "by_status": {k: by_status.get(k, 0) for k in services.S.values},
            "open_by_severity": {k: by_sev.get(k, 0) for k in services.BugReport.Severity.values},
            "assigned_to_me": open_qs.filter(assignee=request.user).count(),
        })
