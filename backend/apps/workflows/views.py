from datetime import timedelta

from django.db.models import Count, Q
from django.utils import timezone
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import mixins, status, viewsets
from rest_framework import serializers as drf
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from apps.core.exceptions import ServiceError
from apps.projects import access
from apps.projects.views import OrgScopedMixin

from . import engine, registry, services, templates, validation
from . import serializers as s
from .models import Workflow, WorkflowApproval, WorkflowExecution

Any = inline_serializer("WorkflowAny", {"detail": drf.JSONField()})
S = WorkflowExecution.Status


class WorkflowViewSet(OrgScopedMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.DestroyModelMixin,
                      viewsets.GenericViewSet):
    """Workflows of a workspace. The graph is checked on the server; nothing a
    user types is run as code."""

    permission_map = {
        "list": "workflows.view", "retrieve": "workflows.view", "registry": "workflows.view",
        "templates": "workflows.view", "validate": "workflows.view", "executions": "workflows.view",
        "records": "workflows.view",
        "create": "workflows.manage", "partial_update": "workflows.manage", "destroy": "workflows.manage",
        "from_template": "workflows.manage", "test": "workflows.manage", "activate": "workflows.manage",
        "deactivate": "workflows.manage", "duplicate": "workflows.manage",
    }
    http_method_names = ["get", "post", "patch", "delete"]
    pagination_class = None

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Workflow.objects.none()
        since = timezone.now() - timedelta(days=7)
        real = Q(executions__is_test=False, executions__created_at__gte=since)
        return (
            Workflow.objects.filter(organization_id=self.membership.organization_id)
            .select_related("run_as")
            .annotate(
                runs_7d=Count("executions", filter=real, distinct=True),
                failed_7d=Count("executions", filter=real & Q(executions__status=S.FAILED), distinct=True),
                waiting=Count("executions", filter=Q(executions__status=S.WAITING), distinct=True),
            )
            .order_by("-updated_at")
        )

    def get_serializer_class(self):
        if self.action in ("create", "partial_update"):
            return s.WorkflowWriteSerializer
        return s.WorkflowDetailSerializer if self.action != "list" else s.WorkflowSerializer

    def _detail(self, wf, code=status.HTTP_200_OK):
        wf = self.get_queryset().get(pk=wf.pk)
        return Response(s.WorkflowDetailSerializer(wf, context=self.get_serializer_context()).data, status=code)

    @extend_schema(request=s.WorkflowWriteSerializer, responses=s.WorkflowDetailSerializer)
    def create(self, request, org_pk=None):
        ser = s.WorkflowWriteSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        wf = services.create_workflow(membership=self.membership, request=request, **ser.validated_data)
        return self._detail(wf, status.HTTP_201_CREATED)

    @extend_schema(request=s.WorkflowWriteSerializer, responses=s.WorkflowDetailSerializer)
    def partial_update(self, request, org_pk=None, pk=None):
        ser = s.WorkflowWriteSerializer(data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        wf = services.update_workflow(self.get_object(), membership=self.membership, request=request, **ser.validated_data)
        return self._detail(wf)

    def perform_destroy(self, instance):
        services.delete_workflow(instance, membership=self.membership, request=self.request)

    @extend_schema(responses=Any)
    @action(detail=False, methods=["get"])
    def registry(self, request, org_pk=None):
        return Response(registry.public())

    @extend_schema(responses=Any)
    @action(detail=False, methods=["get"])
    def templates(self, request, org_pk=None):
        return Response(templates.public())

    @extend_schema(request=s.FromTemplateSerializer, responses=s.WorkflowDetailSerializer)
    @action(detail=False, methods=["post"], url_path="from-template")
    def from_template(self, request, org_pk=None):
        ser = s.FromTemplateSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        wf = services.from_template(membership=self.membership, key=ser.validated_data["key"], request=request)
        return self._detail(wf, status.HTTP_201_CREATED)

    @extend_schema(request=s.GraphSerializer, responses=Any)
    @action(detail=False, methods=["post"])
    def validate(self, request, org_pk=None):
        ser = s.GraphSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        graph = validation.check_shape(ser.validated_data["graph"])
        found = validation.issues(graph, org_id=self.membership.organization_id)
        return Response({"valid": not validation.errors(found), "issues": found})

    @extend_schema(responses=Any)
    @action(detail=False, methods=["get"])
    def records(self, request, org_pk=None):
        """Recent records a test run can use, for the given trigger."""
        from apps.clients.models import Client, ClientRequest
        from apps.projects.models import Milestone

        nt = registry.get(request.query_params.get("trigger", ""))
        if nt is None or not nt.objects:
            return Response([])
        m = self.membership
        main = nt.objects[0]
        if main == "project":
            rows = [(p.pk, p.name) for p in access.visible_projects(m).order_by("-updated_at")[:20]]
        elif main == "task":
            rows = [(t.pk, f"{t.code} {t.title}") for t in access.visible_tasks(m).select_related("project").order_by("-updated_at")[:20]]
        elif main == "milestone":
            qs = Milestone.objects.filter(project__in=access.visible_projects(m)).select_related("project").order_by("-updated_at")[:20]
            rows = [(x.pk, f"{x.project.name}: {x.title}") for x in qs]
        elif main == "client" and m.has_perm("clients.view"):
            rows = [(c.pk, c.name) for c in Client.objects.filter(organization_id=m.organization_id).order_by("name")[:20]]
        elif main == "client_request" and m.has_perm("clients.view"):
            qs = ClientRequest.objects.filter(organization_id=m.organization_id).select_related("client").order_by("-created_at")[:20]
            rows = [(r.pk, f"{r.client.name}: {r.title}") for r in qs]
        else:
            rows = []
        return Response([{"id": str(pk), "label": label} for pk, label in rows])

    @extend_schema(request=s.TestSerializer, responses=s.ExecutionDetailSerializer)
    @action(detail=True, methods=["post"])
    def test(self, request, org_pk=None, pk=None):
        ser = s.TestSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        ex = engine.test_run(
            self.get_object(), membership=self.membership, graph=ser.validated_data.get("graph"),
            record_id=ser.validated_data.get("record_id"),
        )
        ex = WorkflowExecution.objects.select_related("workflow", "triggered_by").get(pk=ex.pk)
        return Response(s.ExecutionDetailSerializer(ex).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=None, responses=s.WorkflowDetailSerializer)
    @action(detail=True, methods=["post"])
    def activate(self, request, org_pk=None, pk=None):
        return self._detail(services.activate(self.get_object(), membership=self.membership, request=request))

    @extend_schema(request=None, responses=s.WorkflowDetailSerializer)
    @action(detail=True, methods=["post"])
    def deactivate(self, request, org_pk=None, pk=None):
        return self._detail(services.deactivate(self.get_object(), membership=self.membership, request=request))

    @extend_schema(request=None, responses=s.WorkflowDetailSerializer)
    @action(detail=True, methods=["post"])
    def duplicate(self, request, org_pk=None, pk=None):
        return self._detail(services.duplicate(self.get_object(), membership=self.membership, request=request),
                            status.HTTP_201_CREATED)

    @extend_schema(responses=s.ExecutionSerializer(many=True))
    @action(detail=True, methods=["get"])
    def executions(self, request, org_pk=None, pk=None):
        wf = self.get_object()
        qs = wf.executions.select_related("workflow", "triggered_by").order_by("-created_at")
        if request.query_params.get("errors") == "1":
            qs = qs.filter(status=S.FAILED)
        return Response(s.ExecutionSerializer(qs[:100], many=True).data)


class ExecutionViewSet(OrgScopedMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    permission_map = {"list": "workflows.view", "retrieve": "workflows.view", "retry": "workflows.manage",
                      "cancel": "workflows.manage"}
    filterset_fields = ["status", "workflow", "is_test"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return WorkflowExecution.objects.none()
        qs = WorkflowExecution.objects.filter(organization_id=self.membership.organization_id).select_related(
            "workflow", "triggered_by"
        )
        if self.action == "retrieve":
            qs = qs.prefetch_related("logs", "approvals__decided_by")
        return qs.order_by("-created_at")

    def get_serializer_class(self):
        return s.ExecutionDetailSerializer if self.action == "retrieve" else s.ExecutionSerializer

    @extend_schema(request=None, responses=s.ExecutionSerializer)
    @action(detail=True, methods=["post"])
    def retry(self, request, org_pk=None, pk=None):
        ex = engine.retry(self.get_object(), membership=self.membership)
        return Response(s.ExecutionSerializer(ex).data)

    @extend_schema(request=None, responses=s.ExecutionSerializer)
    @action(detail=True, methods=["post"])
    def cancel(self, request, org_pk=None, pk=None):
        ex = engine.cancel(self.get_object(), membership=self.membership)
        return Response(s.ExecutionSerializer(ex).data)


class ApprovalViewSet(OrgScopedMixin, mixins.ListModelMixin, viewsets.GenericViewSet):
    """Approvals the caller can decide, and recent decisions. Clients never see these."""

    serializer_class = s.ApprovalSerializer
    pagination_class = None

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if access.is_client(self.membership):
            raise PermissionDenied("Clients can't see workflow approvals.")

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return WorkflowApproval.objects.none()
        return WorkflowApproval.objects.filter(organization_id=self.membership.organization_id).select_related(
            "execution__workflow", "project", "decided_by"
        )

    def list(self, request, org_pk=None):
        m = self.membership
        state = request.query_params.get("status", "pending")
        qs = self.get_queryset()
        qs = qs.filter(status=WorkflowApproval.Status.PENDING) if state == "pending" else qs.exclude(
            status=WorkflowApproval.Status.PENDING
        )
        rows = [a for a in qs.order_by("-created_at")[:200]
                if m.has_perm("workflows.view") or engine.can_decide(a, m) or a.decided_by_id == m.user_id]
        return Response(self.get_serializer(rows, many=True).data)

    def _decide(self, request, pk, approve):
        ser = s.ApprovalDecisionSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        approval = self.get_queryset().filter(pk=pk).first()
        if approval is None:
            raise ServiceError("Approval not found.", code="not_found", status_code=404)
        approval = engine.decide(approval, membership=self.membership, approve=approve,
                                 note=ser.validated_data.get("note", ""), request=request)
        approval = self.get_queryset().get(pk=approval.pk)
        return Response(self.get_serializer(approval).data)

    @extend_schema(request=s.ApprovalDecisionSerializer, responses=s.ApprovalSerializer)
    @action(detail=True, methods=["post"])
    def approve(self, request, org_pk=None, pk=None):
        return self._decide(request, pk, True)

    @extend_schema(request=s.ApprovalDecisionSerializer, responses=s.ApprovalSerializer)
    @action(detail=True, methods=["post"])
    def reject(self, request, org_pk=None, pk=None):
        return self._decide(request, pk, False)
