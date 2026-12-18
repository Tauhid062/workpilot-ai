from django.db.models import Count, Q, Sum
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import SimpleRateThrottle
from rest_framework.views import APIView

from apps.clients.models import Client, ClientRequest
from apps.core.exceptions import ServiceError
from apps.core.permissions import HasOrgPermission
from apps.projects import access

from . import assistant, services, usage
from . import serializers as s
from .models import AIConversation, AIMessage, CommunicationDraft, ProjectPlan, ProjectRequirement, UsageRecord
from .providers.base import provider_status


class AIThrottle(SimpleRateThrottle):
    """Per-user limit on calls that reach the AI provider. Reads aren't limited."""

    scope = "ai"

    def get_cache_key(self, request, view):
        uses_ai = getattr(view, "ai_view", False) or getattr(view, "action", None) in getattr(view, "ai_actions", ())
        if not uses_ai or not request.user.is_authenticated:
            return None
        return self.cache_format % {"scope": self.scope, "ident": request.user.pk}


class Base:
    permission_classes = [IsAuthenticated, HasOrgPermission]

    def get_throttles(self):
        return [*super().get_throttles(), AIThrottle()]

    @property
    def membership(self):
        return self.request.membership


def _client(membership, client_id):
    if not client_id:
        return None
    return get_object_or_404(Client, pk=client_id, organization_id=membership.organization_id)


def _project(membership, project_id):
    if not project_id:
        return None
    return get_object_or_404(access.visible_projects(membership), pk=project_id)


class StatusView(Base, APIView):
    required_permission = None

    @extend_schema(
        responses=inline_serializer(
            "AIStatus",
            {
                "provider": serializers.CharField(),
                "model": serializers.CharField(),
                "demo": serializers.BooleanField(),
                "configured": serializers.BooleanField(),
                "monthly_token_limit": serializers.IntegerField(),
                "month_tokens": serializers.IntegerField(),
            },
        )
    )
    def get(self, request, org_pk=None):
        return Response({**provider_status(), "month_tokens": usage.month_tokens(self.membership.organization_id)})


class RequirementViewSet(Base, mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.UpdateModelMixin,
                         mixins.DestroyModelMixin, viewsets.GenericViewSet):
    required_permission = "ai.requirements"
    http_method_names = ["get", "post", "patch", "delete"]
    ai_actions = ("analyze", "regenerate")
    filterset_fields = ["status", "client"]
    search_fields = ["title"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return ProjectRequirement.objects.none()
        return services.requirement_queryset(self.membership)

    def get_serializer_class(self):
        if self.action == "list":
            return s.RequirementListSerializer
        if self.action == "partial_update":
            return s.RequirementRenameSerializer
        return s.RequirementSerializer

    def _detail(self, req, code=status.HTTP_200_OK):
        return Response(s.RequirementSerializer(req, context=self.get_serializer_context()).data, status=code)

    def partial_update(self, request, *args, **kwargs):
        super().partial_update(request, *args, **kwargs)
        return self._detail(self.get_object())

    def perform_destroy(self, instance):
        instance.soft_delete()

    @extend_schema(request=s.AnalyzeSerializer, responses={201: s.RequirementSerializer})
    @action(detail=False, methods=["post"])
    def analyze(self, request, org_pk=None):
        data = s.AnalyzeSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        v = data.validated_data
        cr = None
        if v.get("client_request_id"):
            cr = get_object_or_404(ClientRequest, pk=v["client_request_id"], organization_id=self.membership.organization_id)
        req = services.analyze_requirements(
            membership=self.membership, text=v["text"], title=v["title"], client=_client(self.membership, v.get("client_id")),
            client_request=cr, request=request,
        )
        return self._detail(req, status.HTTP_201_CREATED)

    @extend_schema(request=s.RegenerateSerializer, responses=s.RequirementSerializer)
    @action(detail=True, methods=["post"])
    def regenerate(self, request, org_pk=None, pk=None):
        data = s.RegenerateSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        req = services.regenerate_section(self.get_object(), membership=self.membership, **data.validated_data)
        return self._detail(req)

    @extend_schema(request=s.DecisionSerializer, responses=s.RequirementSerializer)
    @action(detail=True, methods=["post"])
    def decisions(self, request, org_pk=None, pk=None):
        data = s.DecisionSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        return self._detail(services.set_decision(self.get_object(), **data.validated_data))

    @extend_schema(request=s.SectionEditSerializer, responses=s.RequirementSerializer)
    @action(detail=True, methods=["post"])
    def sections(self, request, org_pk=None, pk=None):
        data = s.SectionEditSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        return self._detail(services.update_section(self.get_object(), **data.validated_data))

    @extend_schema(request=s.ConvertSerializer, responses={201: inline_serializer("ConvertResult", {"project_id": serializers.UUIDField(), "key": serializers.CharField(), "name": serializers.CharField(), "tasks": serializers.IntegerField(), "milestones": serializers.IntegerField()})})
    @action(detail=True, methods=["post"])
    def convert(self, request, org_pk=None, pk=None):
        data = s.ConvertSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        v = dict(data.validated_data)
        client = _client(self.membership, v.pop("client_id", None))
        project = services.convert_requirement(self.get_object(), membership=self.membership, request=request, client=client, **v)
        return Response(
            {"project_id": project.pk, "key": project.key, "name": project.name,
             "tasks": project.tasks.count(), "milestones": project.milestones.count()},
            status=status.HTTP_201_CREATED,
        )

    @extend_schema(request=None, responses=s.RequirementSerializer)
    @action(detail=True, methods=["post"])
    def share(self, request, org_pk=None, pk=None):
        return self._detail(services.share_requirement(self.get_object(), membership=self.membership, request=request))


class PlanViewSet(Base, mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.DestroyModelMixin, viewsets.GenericViewSet):
    permission_map = {
        "list": "ai.use", "retrieve": "ai.use", "destroy": "ai.use", "generate": "ai.use",
        "apply": "ai.use", "discard": "ai.use",
    }
    serializer_class = s.PlanSerializer
    ai_actions = ("generate",)
    filterset_fields = ["status"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return ProjectPlan.objects.none()
        if access.is_client(self.membership) or not self.membership.has_perm("projects.create"):
            return ProjectPlan.objects.none()
        return services.plan_queryset(self.membership)

    def get_serializer_context(self):
        return {**super().get_serializer_context(), "with_suggestions": self.action in ("retrieve", "generate")}

    def perform_destroy(self, instance):
        instance.soft_delete()

    def _check(self):
        if access.is_client(self.membership) or not self.membership.has_perm("projects.create"):
            raise ServiceError("The planner is for people who can create projects.", code="forbidden", status_code=403)

    @extend_schema(request=s.PlanInputSerializer, responses={201: s.PlanSerializer})
    @action(detail=False, methods=["post"])
    def generate(self, request, org_pk=None):
        self._check()
        data = s.PlanInputSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        v = data.validated_data
        project = _project(self.membership, v.get("project_id"))
        req_id = v.get("requirement_id")
        requirement = get_object_or_404(services.requirement_queryset(self.membership), pk=req_id) if req_id else None
        # .data holds JSON-ready values (dates and amounts as strings) for storage.
        inputs = {k: val for k, val in data.data.items() if k not in ("project_id", "requirement_id") and val not in (None, "", [])}
        plan = services.generate_plan(membership=self.membership, inputs=inputs, project=project, requirement=requirement, request=request)
        return Response(self.get_serializer(plan).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=s.ApplyPlanSerializer, responses={201: inline_serializer("ApplyResult", {"project_id": serializers.UUIDField(), "key": serializers.CharField(), "name": serializers.CharField()})})
    @action(detail=True, methods=["post"])
    def apply(self, request, org_pk=None, pk=None):
        self._check()
        data = s.ApplyPlanSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        v = dict(data.validated_data)
        project_id = v.pop("project_id", None)
        project = get_object_or_404(access.visible_projects(self.membership), pk=project_id) if project_id else None
        client = _client(self.membership, v.pop("client_id", None))
        assignments = {k: (str(u) if u else None) for k, u in v.pop("assignments", {}).items()}
        result = services.apply_plan(
            self.get_object(), membership=self.membership, request=request, project=project, client=client,
            assignments=assignments, **v,
        )
        return Response({"project_id": result.pk, "key": result.key, "name": result.name}, status=status.HTTP_201_CREATED)

    @extend_schema(request=None, responses=s.PlanSerializer)
    @action(detail=True, methods=["post"])
    def discard(self, request, org_pk=None, pk=None):
        self._check()
        return Response(self.get_serializer(services.discard_plan(self.get_object())).data)


class DraftViewSet(Base, mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.UpdateModelMixin,
                   mixins.DestroyModelMixin, viewsets.GenericViewSet):
    required_permission = "ai.use"
    serializer_class = s.DraftSerializer
    http_method_names = ["get", "post", "patch", "delete"]
    ai_actions = ("generate",)
    filterset_fields = ["kind", "status", "project"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return CommunicationDraft.objects.none()
        return services.draft_queryset(self.membership)

    def perform_update(self, serializer):
        services.update_draft(serializer.instance, **serializer.validated_data)

    def perform_destroy(self, instance):
        instance.soft_delete()

    @extend_schema(request=s.DraftInputSerializer, responses={201: s.DraftSerializer})
    @action(detail=False, methods=["post"])
    def generate(self, request, org_pk=None):
        data = s.DraftInputSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        v = dict(data.validated_data)
        draft = services.generate_draft(
            membership=self.membership, project=_project(self.membership, v.pop("project_id", None)),
            client=_client(self.membership, v.pop("client_id", None)), request=request, **v,
        )
        return Response(self.get_serializer(draft).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=None, responses=s.DraftSerializer)
    @action(detail=True, methods=["post"])
    def approve(self, request, org_pk=None, pk=None):
        return Response(self.get_serializer(services.approve_draft(self.get_object(), membership=self.membership, request=request)).data)


class ConversationViewSet(Base, mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.DestroyModelMixin,
                          viewsets.GenericViewSet):
    required_permission = "ai.use"

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return AIConversation.objects.none()
        return AIConversation.objects.filter(organization_id=self.membership.organization_id, user=self.membership.user)

    def get_serializer_class(self):
        return s.ConversationDetailSerializer if self.action == "retrieve" else s.ConversationSerializer

    def perform_destroy(self, instance):
        instance.soft_delete()


class ChatView(Base, APIView):
    required_permission = "ai.use"
    ai_view = True

    @extend_schema(request=s.ChatSerializer, responses=s.ChatResultSerializer)
    def post(self, request, org_pk=None):
        data = s.ChatSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        conv = None
        if data.validated_data.get("conversation_id"):
            conv = get_object_or_404(
                AIConversation, pk=data.validated_data["conversation_id"],
                organization_id=self.membership.organization_id, user=self.membership.user,
            )
        conv, reply = assistant.chat(membership=self.membership, message=data.validated_data["message"], conversation=conv, request=request)
        return Response({"conversation": s.ConversationSerializer(conv).data, "message": s.MessageSerializer(reply).data})


class ActionView(Base, APIView):
    required_permission = "ai.use"

    @extend_schema(request=None, responses=s.MessageSerializer)
    def post(self, request, org_pk=None, pk=None, decision=None):
        if decision not in ("confirm", "cancel"):
            raise NotFound()
        msg = get_object_or_404(
            AIMessage, pk=pk, conversation__organization_id=self.membership.organization_id,
            conversation__user=self.membership.user, conversation__deleted_at__isnull=True,
        )
        msg = assistant.resolve_action(msg, membership=self.membership, decision=decision, request=request)
        return Response(s.MessageSerializer(msg).data)


def usage_summary(org_id, since=None):
    since = since or timezone.localdate().replace(day=1)
    qs = UsageRecord.objects.filter(organization_id=org_id, created_at__date__gte=since)
    totals = qs.aggregate(
        calls=Count("id"), failed=Count("id", filter=Q(succeeded=False)), demo=Count("id", filter=Q(is_demo=True)),
        input_tokens=Sum("input_tokens"), output_tokens=Sum("output_tokens"),
        cache_read_tokens=Sum("cache_read_tokens"),
    )
    totals = {k: v or 0 for k, v in totals.items()}
    by_feature = list(
        qs.values("feature").annotate(calls=Count("id"), input_tokens=Sum("input_tokens"), output_tokens=Sum("output_tokens")).order_by("feature")
    )
    return {"since": since.isoformat(), "totals": totals, "by_feature": by_feature}


class UsageView(Base, APIView):
    required_permission = "ai.usage.view"

    @extend_schema(responses=inline_serializer("AIUsageSummary", {"since": serializers.DateField(), "limit": serializers.IntegerField(), "totals": serializers.DictField(), "by_feature": serializers.ListField(), "by_user": serializers.ListField()}))
    def get(self, request, org_pk=None):
        org_id = self.membership.organization_id
        data = usage_summary(org_id)
        since = timezone.localdate().replace(day=1)
        data["by_user"] = list(
            UsageRecord.objects.filter(organization_id=org_id, created_at__date__gte=since, user__isnull=False)
            .values("user__id", "user__full_name")
            .annotate(calls=Count("id"), tokens=Sum("input_tokens") + Sum("output_tokens"))
            .order_by("-tokens")[:20]
        )
        data["limit"] = provider_status()["monthly_token_limit"]
        return Response(data)
