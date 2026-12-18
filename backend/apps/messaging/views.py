from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.projects import access
from apps.projects.views import OrgScopedMixin

from . import serializers as s
from . import services


class ThreadViewSet(OrgScopedMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Project conversations between the team and the client."""

    required_permission = "messages.use"
    serializer_class = s.ThreadSerializer
    filterset_fields = ["project"]
    search_fields = ["subject"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return services.MessageThread.objects.none()
        qs = services.visible_threads(self.membership).select_related("project__client")
        return services.with_last_message(services.with_unread(qs, self.request.user)).order_by("-last_message_at")

    @extend_schema(request=s.ThreadCreateSerializer, responses={201: s.ThreadSerializer})
    def create(self, request, org_pk=None):
        data = s.ThreadCreateSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        project = get_object_or_404(access.visible_projects(self.membership), pk=data.validated_data["project"])
        thread = services.start_thread(membership=self.membership, project=project,
                                       subject=data.validated_data["subject"], body=data.validated_data["body"])
        return Response(self.get_serializer(self.get_queryset().get(pk=thread.pk)).data, status=status.HTTP_201_CREATED)

    def _context(self, thread):
        ctx = self.get_serializer_context()
        client = thread.project.client
        ctx["client_user_ids"] = set(client.portal_users.values_list("id", flat=True)) if client else set()
        return ctx

    @extend_schema(request=s.MessageCreateSerializer, responses=s.ThreadMessageSerializer(many=True))
    @action(detail=True, methods=["get", "post"])
    def messages(self, request, org_pk=None, pk=None):
        thread = self.get_object()
        if request.method == "POST":
            data = s.MessageCreateSerializer(data=request.data)
            data.is_valid(raise_exception=True)
            msg = services.post(thread, membership=self.membership, body=data.validated_data["body"])
            return Response(s.ThreadMessageSerializer(msg, context=self._context(thread)).data, status=status.HTTP_201_CREATED)
        services.mark_read(thread, request.user)
        rows = thread.messages.select_related("author").order_by("created_at")
        return Response(s.ThreadMessageSerializer(rows, many=True, context=self._context(thread)).data)

    @extend_schema(responses={200: {"type": "object", "properties": {"unread": {"type": "integer"}}}})
    @action(detail=False, methods=["get"], url_path="unread")
    def unread(self, request, org_pk=None):
        total = sum(t.unread_count for t in self.get_queryset())
        return Response({"unread": total})
