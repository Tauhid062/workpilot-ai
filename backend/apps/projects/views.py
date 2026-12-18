
from django.contrib.auth import get_user_model
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.core.permissions import HasOrgPermission

from . import access, services
from . import serializers as s
from .models import ActivityLog, Milestone, Project, ProjectMember, SubTask, Task, TaskComment

User = get_user_model()


class BoardPagination(PageNumberPagination):
    """Boards and calendars need a whole project's tasks at once."""

    page_size = 50
    page_size_query_param = "page_size"
    max_page_size = 500


def _task_counts(qs):
    today = timezone.localdate()
    alive = Q(tasks__deleted_at__isnull=True)
    return qs.annotate(
        task_count=Count("tasks", filter=alive, distinct=True),
        done_count=Count("tasks", filter=alive & Q(tasks__status=Task.Status.DONE), distinct=True),
        overdue_count=Count(
            "tasks",
            filter=alive & Q(tasks__due_date__lt=today) & ~Q(tasks__status=Task.Status.DONE),
            distinct=True,
        ),
        member_count=Count("members", distinct=True),
    )


class OrgScopedMixin:
    permission_classes = [IsAuthenticated, HasOrgPermission]

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        ctx["membership"] = getattr(self.request, "membership", None)
        return ctx

    @property
    def membership(self):
        return self.request.membership


class ProjectViewSet(OrgScopedMixin, viewsets.ModelViewSet):
    permission_map = {
        "list": "projects.view",
        "retrieve": "projects.view",
        "create": "projects.create",
        "partial_update": "projects.manage",
        "update": "projects.manage",
        "destroy": "projects.manage",
        "members": "projects.view",
        "remove_member": "projects.manage",
        "activity": "projects.view",
    }
    http_method_names = ["get", "post", "patch", "delete"]
    search_fields = ["name", "key", "client__name"]
    ordering_fields = ["created_at", "name", "due_date", "status", "priority"]
    filterset_fields = ["status", "priority", "client"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Project.objects.none()
        return (
            _task_counts(access.visible_projects(self.membership))
            .select_related("client", "lead")
            .order_by("-created_at")
        )

    def get_serializer_class(self):
        return s.ProjectWriteSerializer if self.action in ("create", "partial_update") else s.ProjectSerializer

    def _reload(self, project):
        return self.get_queryset().get(pk=project.pk)

    def _check_manage(self, project):
        if not access.can_manage_project(self.membership, project):
            raise PermissionDenied("You can't change this project.")

    @extend_schema(request=s.ProjectWriteSerializer, responses=s.ProjectSerializer)
    def create(self, request, org_pk=None):
        ser = s.ProjectWriteSerializer(data=request.data, context=self.get_serializer_context())
        ser.is_valid(raise_exception=True)
        data = dict(ser.validated_data)
        members = [u.pk for u in data.pop("member_ids", [])]
        project = services.create_project(membership=self.membership, request=request, member_ids=members, **data)
        return Response(
            s.ProjectSerializer(self._reload(project), context=self.get_serializer_context()).data,
            status=status.HTTP_201_CREATED,
        )

    @extend_schema(request=s.ProjectWriteSerializer, responses=s.ProjectSerializer)
    def partial_update(self, request, org_pk=None, pk=None):
        project = self.get_object()
        self._check_manage(project)
        ser = s.ProjectWriteSerializer(project, data=request.data, partial=True, context=self.get_serializer_context())
        ser.is_valid(raise_exception=True)
        data = dict(ser.validated_data)
        data.pop("member_ids", None)
        services.update_project(project, membership=self.membership, request=request, **data)
        return Response(s.ProjectSerializer(self._reload(project), context=self.get_serializer_context()).data)

    def destroy(self, request, org_pk=None, pk=None):
        project = self.get_object()
        self._check_manage(project)
        services.delete_project(project, membership=self.membership, request=request)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(
        methods=["GET"], responses=s.ProjectMemberSerializer(many=True)
    )
    @extend_schema(methods=["POST"], request=s.ProjectMemberAddSerializer, responses=s.ProjectMemberSerializer)
    @action(detail=True, methods=["get", "post"], pagination_class=None)
    def members(self, request, org_pk=None, pk=None):
        project = self.get_object()
        if request.method == "GET":
            qs = project.members.select_related("user").order_by("-role", "user__full_name")
            return Response(s.ProjectMemberSerializer(qs, many=True).data)
        self._check_manage(project)
        ser = s.ProjectMemberAddSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        member = services.add_project_member(
            project, user=ser.validated_data["user"], role=ser.validated_data["role"], membership=self.membership
        )
        return Response(s.ProjectMemberSerializer(member).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=None, responses={204: None})
    @action(detail=True, methods=["delete"], url_path=r"members/(?P<user_id>[0-9a-f-]+)")
    def remove_member(self, request, org_pk=None, pk=None, user_id=None):
        project = self.get_object()
        self._check_manage(project)
        member = get_object_or_404(ProjectMember, project=project, user_id=user_id)
        services.remove_project_member(member, membership=self.membership)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(responses=s.ActivitySerializer(many=True))
    @action(detail=True, methods=["get"])
    def activity(self, request, org_pk=None, pk=None):
        project = self.get_object()
        qs = ActivityLog.objects.filter(project=project).select_related("actor", "task", "project")
        if access.is_client(self.membership):
            qs = qs.filter(is_internal=False)
        page = self.paginate_queryset(qs)
        return self.get_paginated_response(s.ActivitySerializer(page, many=True).data)


class MilestoneViewSet(OrgScopedMixin, viewsets.ModelViewSet):
    serializer_class = s.MilestoneSerializer
    permission_map = {
        "list": "projects.view",
        "retrieve": "projects.view",
        "create": "milestones.manage",
        "partial_update": "milestones.manage",
        "destroy": "milestones.manage",
    }
    http_method_names = ["get", "post", "patch", "delete"]
    filterset_fields = ["project", "status"]
    ordering_fields = ["due_date", "position", "created_at"]
    pagination_class = BoardPagination

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Milestone.objects.none()
        alive = Q(tasks__deleted_at__isnull=True)
        return (
            Milestone.objects.filter(project__in=access.visible_projects(self.membership))
            .annotate(
                task_count=Count("tasks", filter=alive),
                done_count=Count("tasks", filter=alive & Q(tasks__status=Task.Status.DONE)),
            )
            .select_related("project")
            .order_by("position", "due_date", "created_at")
        )

    def _check(self, project):
        if access.is_client(self.membership) or not access.visible_projects(self.membership).filter(pk=project.pk).exists():
            raise PermissionDenied("You can't change milestones on this project.")

    def perform_create(self, serializer):
        data = dict(serializer.validated_data)
        project = data.pop("project")
        self._check(project)
        serializer.instance = services.create_milestone(project=project, membership=self.membership, **data)

    def perform_update(self, serializer):
        self._check(serializer.instance.project)
        data = dict(serializer.validated_data)
        data.pop("project", None)
        services.update_milestone(serializer.instance, membership=self.membership, **data)

    def perform_destroy(self, instance):
        self._check(instance.project)
        instance.delete()


def task_queryset(membership):
    alive_comments = Q(comments__deleted_at__isnull=True)
    if access.is_client(membership):
        alive_comments &= Q(comments__is_internal=False)
    return (
        access.visible_tasks(membership)
        .select_related("project", "assignee", "reporter", "milestone")
        .annotate(
            subtask_count=Count("subtasks", distinct=True),
            subtask_done=Count("subtasks", filter=Q(subtasks__is_done=True), distinct=True),
            comment_count=Count("comments", filter=alive_comments, distinct=True),
        )
        .order_by("position", "created_at")
    )


@extend_schema(
    parameters=[
        OpenApiParameter("assignee", str, description="A user id, or `me`, or `none`."),
        OpenApiParameter("due_from", str, description="YYYY-MM-DD"),
        OpenApiParameter("due_to", str, description="YYYY-MM-DD"),
        OpenApiParameter("open", bool, description="Only tasks that aren't done."),
    ]
)
class TaskViewSet(OrgScopedMixin, viewsets.ModelViewSet):
    permission_map = {
        "list": "tasks.view",
        "retrieve": "tasks.view",
        "create": "tasks.create",
        "partial_update": "tasks.view",  # finer checks in services.update_task
        "destroy": "tasks.manage",
        "move": "tasks.view",
        "subtasks": "tasks.view",
        "comments": "tasks.view",
        "activity": "tasks.view",
    }
    http_method_names = ["get", "post", "patch", "delete"]
    search_fields = ["title", "description"]
    ordering_fields = ["position", "due_date", "priority", "created_at", "updated_at", "number"]
    filterset_fields = ["project", "status", "priority", "milestone"]
    pagination_class = BoardPagination

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Task.objects.none()
        qs = task_queryset(self.membership)
        p = self.request.query_params
        assignee = p.get("assignee")
        if assignee == "me":
            qs = qs.filter(assignee=self.request.user)
        elif assignee == "none":
            qs = qs.filter(assignee__isnull=True)
        elif assignee:
            qs = qs.filter(assignee_id=assignee)
        if p.get("due_from"):
            qs = qs.filter(due_date__gte=p["due_from"])
        if p.get("due_to"):
            qs = qs.filter(due_date__lte=p["due_to"])
        if p.get("open") in ("1", "true"):
            qs = qs.exclude(status=Task.Status.DONE)
        return qs

    def get_serializer_class(self):
        return s.TaskWriteSerializer if self.action in ("create", "partial_update") else s.TaskSerializer

    def _out(self, task, code=status.HTTP_200_OK):
        task = task_queryset(self.membership).get(pk=task.pk)
        return Response(s.TaskSerializer(task, context=self.get_serializer_context()).data, status=code)

    @extend_schema(request=s.TaskWriteSerializer, responses=s.TaskSerializer)
    def create(self, request, org_pk=None):
        ser = s.TaskWriteSerializer(data=request.data, context=self.get_serializer_context())
        ser.is_valid(raise_exception=True)
        data = dict(ser.validated_data)
        project = data.pop("project")
        if not access.can_create_task(self.membership, project):
            raise PermissionDenied("You can't add tasks to this project.")
        task = services.create_task(project=project, membership=self.membership, request=request, **data)
        return self._out(task, status.HTTP_201_CREATED)

    @extend_schema(request=s.TaskWriteSerializer, responses=s.TaskSerializer)
    def partial_update(self, request, org_pk=None, pk=None):
        task = self.get_object()
        ser = s.TaskWriteSerializer(task, data=request.data, partial=True, context=self.get_serializer_context())
        ser.is_valid(raise_exception=True)
        data = dict(ser.validated_data)
        data.pop("project", None)
        services.update_task(task, membership=self.membership, **data)
        return self._out(task)

    def destroy(self, request, org_pk=None, pk=None):
        services.delete_task(self.get_object(), membership=self.membership, request=request)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(request=s.TaskMoveSerializer, responses=s.TaskSerializer)
    @action(detail=True, methods=["post"])
    def move(self, request, org_pk=None, pk=None):
        task = self.get_object()
        ser = s.TaskMoveSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        services.move_task(task, membership=self.membership, **ser.validated_data)
        return self._out(task)

    @extend_schema(methods=["GET"], responses=s.SubTaskSerializer(many=True))
    @extend_schema(methods=["POST"], request=s.SubTaskSerializer, responses=s.SubTaskSerializer)
    @action(detail=True, methods=["get", "post"], pagination_class=None)
    def subtasks(self, request, org_pk=None, pk=None):
        task = self.get_object()
        if request.method == "GET":
            return Response(s.SubTaskSerializer(task.subtasks.all(), many=True).data)
        ser = s.SubTaskSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        sub = services.add_subtask(task, membership=self.membership, title=ser.validated_data["title"])
        return Response(s.SubTaskSerializer(sub).data, status=status.HTTP_201_CREATED)

    @extend_schema(methods=["GET"], responses=s.CommentSerializer(many=True))
    @extend_schema(methods=["POST"], request=s.CommentSerializer, responses=s.CommentSerializer)
    @action(detail=True, methods=["get", "post"], pagination_class=None)
    def comments(self, request, org_pk=None, pk=None):
        task = self.get_object()
        if request.method == "GET":
            qs = task.comments.select_related("author")
            if access.is_client(self.membership):
                qs = qs.filter(is_internal=False)
            return Response(s.CommentSerializer(qs, many=True).data)
        ser = s.CommentSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        comment = services.add_comment(task, membership=self.membership, **ser.validated_data)
        return Response(s.CommentSerializer(comment).data, status=status.HTTP_201_CREATED)

    @extend_schema(responses=s.ActivitySerializer(many=True))
    @action(detail=True, methods=["get"], pagination_class=None)
    def activity(self, request, org_pk=None, pk=None):
        task = self.get_object()
        qs = task.activity.select_related("actor", "task", "project")
        if access.is_client(self.membership):
            qs = qs.filter(is_internal=False)
        return Response(s.ActivitySerializer(qs[:200], many=True).data)


class SubTaskViewSet(OrgScopedMixin, mixins.UpdateModelMixin, mixins.DestroyModelMixin, viewsets.GenericViewSet):
    serializer_class = s.SubTaskSerializer
    required_permission = "tasks.view"
    http_method_names = ["patch", "delete"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return SubTask.objects.none()
        return SubTask.objects.filter(task__in=access.visible_tasks(self.membership)).select_related("task")

    def perform_update(self, serializer):
        services.update_subtask(serializer.instance, membership=self.membership, **serializer.validated_data)

    def perform_destroy(self, instance):
        services.delete_subtask(instance, membership=self.membership)


class CommentViewSet(OrgScopedMixin, mixins.UpdateModelMixin, mixins.DestroyModelMixin, viewsets.GenericViewSet):
    serializer_class = s.CommentSerializer
    required_permission = "tasks.view"
    http_method_names = ["patch", "delete"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return TaskComment.objects.none()
        qs = TaskComment.objects.filter(task__in=access.visible_tasks(self.membership)).select_related("author")
        if access.is_client(self.membership):
            qs = qs.filter(is_internal=False)
        return qs

    def perform_update(self, serializer):
        services.edit_comment(serializer.instance, membership=self.membership, body=serializer.validated_data["body"])

    def perform_destroy(self, instance):
        services.delete_comment(instance, membership=self.membership)


class ActivityFeedViewSet(OrgScopedMixin, mixins.ListModelMixin, viewsets.GenericViewSet):
    """Recent activity across every project the caller can see."""

    serializer_class = s.ActivitySerializer
    required_permission = "projects.view"
    filterset_fields = ["project"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return ActivityLog.objects.none()
        qs = ActivityLog.objects.filter(
            project__in=access.visible_projects(self.membership), project__deleted_at__isnull=True
        ).select_related("actor", "task", "project")
        if access.is_client(self.membership):
            qs = qs.filter(is_internal=False)
        return qs
