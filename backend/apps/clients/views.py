from django.db.models import Count, Q
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers as drf_serializers
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.permissions import HasOrgPermission
from apps.projects import access
from apps.projects import serializers as ps
from apps.projects.models import ActivityLog, Milestone, Project
from apps.projects.views import OrgScopedMixin, _task_counts

from . import serializers as s
from . import services
from .models import Client, ClientRequest


class ClientViewSet(OrgScopedMixin, viewsets.ModelViewSet):
    serializer_class = s.ClientSerializer
    permission_map = {
        "list": "clients.view",
        "retrieve": "clients.view",
        "create": "clients.manage",
        "partial_update": "clients.manage",
        "destroy": "clients.manage",
    }
    http_method_names = ["get", "post", "patch", "delete"]
    search_fields = ["name", "company", "email"]
    ordering_fields = ["name", "created_at"]
    filterset_fields = ["status"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Client.objects.none()
        live = Q(projects__deleted_at__isnull=True)
        return (
            Client.objects.filter(organization_id=self.membership.organization_id)
            .annotate(
                project_count=Count("projects", filter=live, distinct=True),
                active_project_count=Count(
                    "projects", filter=live & Q(projects__status=Project.Status.ACTIVE), distinct=True
                ),
                open_request_count=Count(
                    "requests", filter=Q(requests__status=ClientRequest.Status.NEW), distinct=True
                ),
            )
            .prefetch_related("portal_users")
            .order_by("name")
        )

    def perform_create(self, serializer):
        data = dict(serializer.validated_data)
        users = data.pop("portal_users", [])
        serializer.instance = services.create_client(
            membership=self.membership, request=self.request, portal_users=users, **data
        )

    def perform_update(self, serializer):
        data = dict(serializer.validated_data)
        users = data.pop("portal_users", None)
        services.update_client(serializer.instance, request=self.request, portal_users=users, **data)

    def perform_destroy(self, instance):
        services.delete_client(instance, request=self.request)

    def create(self, request, *args, **kwargs):
        response = super().create(request, *args, **kwargs)
        response.data = s.ClientSerializer(
            self.get_queryset().get(pk=response.data["id"]), context=self.get_serializer_context()
        ).data
        return response


class ClientRequestViewSet(OrgScopedMixin, mixins.ListModelMixin, mixins.CreateModelMixin, viewsets.GenericViewSet):
    """Clients see and send their own requests; the team sees all of them."""

    serializer_class = s.ClientRequestSerializer
    permission_map = {"create": "requests.submit"}
    filterset_fields = ["status", "client", "project"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return ClientRequest.objects.none()
        m = self.membership
        qs = ClientRequest.objects.filter(organization_id=m.organization_id).select_related(
            "client", "project", "submitted_by", "responded_by"
        )
        if access.is_client(m):
            return qs.filter(client__in=services.clients_for_portal_user(m))
        if m.has_perm("clients.view") or m.has_perm("projects.view_all"):
            return qs
        return qs.filter(project__in=access.visible_projects(m))

    def perform_create(self, serializer):
        data = dict(serializer.validated_data)
        client = data.pop("client")
        project = data.pop("project", None)
        serializer.instance = services.submit_request(
            membership=self.membership, client=client, project=project, request=self.request, **data
        )

    @extend_schema(request=s.ClientRequestAnswerSerializer, responses=s.ClientRequestSerializer)
    @action(detail=True, methods=["post"])
    def answer(self, request, org_pk=None, pk=None):
        m = self.membership
        if access.is_client(m) or not (m.has_perm("clients.manage") or m.has_perm("projects.manage")):
            raise PermissionDenied("You can't answer client requests.")
        req = self.get_object()
        ser = s.ClientRequestAnswerSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        services.respond_to_request(req, membership=m, request=request, **ser.validated_data)
        return Response(s.ClientRequestSerializer(req, context=self.get_serializer_context()).data)


class PortalView(APIView):
    """Everything a client-portal user needs on one screen, limited to their
    own client accounts."""

    permission_classes = [IsAuthenticated, HasOrgPermission]
    required_permission = "projects.view"

    @extend_schema(responses=inline_serializer("Portal", {"accounts": drf_serializers.ListField()}))
    def get(self, request, org_pk=None):
        m = request.membership
        if not access.is_client(m):
            raise PermissionDenied("The client portal is for client accounts.")
        ctx = {"membership": m}
        accounts = services.clients_for_portal_user(m)
        projects = _task_counts(access.visible_projects(m)).select_related("client", "lead").order_by("due_date")
        milestones = (
            Milestone.objects.filter(project__in=projects)
            .select_related("project")
            .order_by("due_date", "position")
        )
        activity = (
            ActivityLog.objects.filter(project__in=projects, is_internal=False)
            .select_related("actor", "task", "project")[:15]
        )
        requests_ = ClientRequest.objects.filter(client__in=accounts).select_related(
            "client", "project", "submitted_by", "responded_by"
        )[:10]
        return Response(
            {
                "accounts": [{"id": str(c.id), "name": c.name, "company": c.company} for c in accounts],
                "projects": ps.ProjectSerializer(projects, many=True, context=ctx).data,
                "milestones": [
                    {
                        "id": str(ms.id),
                        "title": ms.title,
                        "status": ms.status,
                        "due_date": ms.due_date,
                        "project": {"id": str(ms.project_id), "name": ms.project.name, "color": ms.project.color},
                    }
                    for ms in milestones
                ],
                "activity": ps.ActivitySerializer(activity, many=True).data,
                "requests": s.ClientRequestSerializer(requests_, many=True, context=ctx).data,
            }
        )
