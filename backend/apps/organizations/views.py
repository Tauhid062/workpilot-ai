from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.models import AuditLog
from apps.core.permissions import HasOrgPermission, IsEmailVerified

from . import serializers as s
from . import services
from .models import Invitation, OrganizationMembership, Role


def _workspaces_for(user):
    return (
        OrganizationMembership.objects.filter(
            user=user, status=OrganizationMembership.Status.ACTIVE, organization__deleted_at__isnull=True
        )
        .select_related("organization", "role")
        .prefetch_related("role__permissions")
        .annotate(
            member_count=Count(
                "organization__memberships",
                filter=Q(organization__memberships__status=OrganizationMembership.Status.ACTIVE),
            )
        )
        .order_by("organization__name")
    )


class OrganizationViewSet(viewsets.GenericViewSet):
    """Workspaces the current user belongs to.

    list    → every workspace with the user's role and permissions
    create  → new workspace, creator becomes owner (or freelancer)
    retrieve/partial_update/destroy → one workspace, RBAC-checked
    """

    org_url_kwarg = "pk"
    permission_map = {
        "retrieve": "organization.view",
        "partial_update": "organization.manage",
        "destroy": "organization.delete",
    }
    serializer_class = s.OrganizationSerializer
    queryset = OrganizationMembership.objects.none()
    pagination_class = None

    def get_permissions(self):
        if self.action in ("list", "create"):
            return [IsAuthenticated()]
        return [IsAuthenticated(), HasOrgPermission()]

    @extend_schema(responses=s.WorkspaceSerializer(many=True))
    def list(self, request):
        return Response(s.WorkspaceSerializer(_workspaces_for(request.user), many=True).data)

    @extend_schema(request=s.OrganizationCreateSerializer, responses=s.WorkspaceSerializer)
    def create(self, request):
        ser = s.OrganizationCreateSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        org = services.create_organization(user=request.user, request=request, **ser.validated_data)
        membership = _workspaces_for(request.user).get(organization=org)
        return Response(s.WorkspaceSerializer(membership).data, status=status.HTTP_201_CREATED)

    @extend_schema(responses=s.WorkspaceSerializer)
    def retrieve(self, request, pk=None):
        membership = _workspaces_for(request.user).get(pk=request.membership.pk)
        return Response(s.WorkspaceSerializer(membership).data)

    def partial_update(self, request, pk=None):
        org = request.membership.organization
        ser = s.OrganizationSerializer(org, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        services.update_organization(org, request=request, **ser.validated_data)
        return Response(s.OrganizationSerializer(org).data)

    def destroy(self, request, pk=None):
        services.delete_organization(request.membership.organization, request=request)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(request=None, responses={204: None})
    @action(detail=True, methods=["post"])
    def leave(self, request, pk=None):
        services.remove_member(request.membership, actor_membership=request.membership, request=request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class MemberViewSet(mixins.ListModelMixin, mixins.DestroyModelMixin, viewsets.GenericViewSet):
    permission_classes = [IsAuthenticated, HasOrgPermission]
    permission_map = {
        "list": "members.view",
        "retrieve": "members.view",
        "partial_update": "members.manage",
        "destroy": "members.manage",
    }
    serializer_class = s.MemberSerializer
    search_fields = ["user__full_name", "user__email"]
    ordering_fields = ["created_at", "user__full_name"]
    filterset_fields = ["status"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return OrganizationMembership.objects.none()
        qs = OrganizationMembership.objects.filter(organization_id=self.kwargs["org_pk"]).select_related(
            "user", "role"
        )
        role = self.request.query_params.get("role")
        if role:
            qs = qs.filter(role__key=role)
        return qs.order_by("user__full_name")

    @extend_schema(request=s.MemberRoleSerializer, responses=s.MemberSerializer)
    def partial_update(self, request, org_pk=None, pk=None):
        membership = self.get_object()
        ser = s.MemberRoleSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        services.change_member_role(
            membership, new_role_key=ser.validated_data["role"], actor_membership=request.membership, request=request
        )
        membership.refresh_from_db()
        return Response(s.MemberSerializer(membership).data)

    def perform_destroy(self, membership):
        services.remove_member(membership, actor_membership=self.request.membership, request=self.request)


class InvitationViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    permission_classes = [IsAuthenticated, IsEmailVerified, HasOrgPermission]
    required_permission = "members.invite"
    serializer_class = s.InvitationSerializer
    filterset_fields = ["status"]
    search_fields = ["email"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Invitation.objects.none()
        return Invitation.objects.filter(organization_id=self.kwargs["org_pk"]).select_related("role", "invited_by")

    @extend_schema(request=s.InvitationCreateSerializer, responses=s.InvitationSerializer)
    def create(self, request, org_pk=None):
        ser = s.InvitationCreateSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        invitation = services.create_invitation(
            organization=request.membership.organization,
            email=ser.validated_data["email"],
            role_key=ser.validated_data["role"],
            message=ser.validated_data.get("message", ""),
            actor_membership=request.membership,
            request=request,
        )
        return Response(s.InvitationSerializer(invitation).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=None, responses={204: None})
    @action(detail=True, methods=["post"])
    def revoke(self, request, org_pk=None, pk=None):
        services.revoke_invitation(self.get_object(), request=request)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(request=None, responses=s.InvitationSerializer)
    @action(detail=True, methods=["post"])
    def resend(self, request, org_pk=None, pk=None):
        invitation = services.resend_invitation(self.get_object(), request=request)
        return Response(s.InvitationSerializer(invitation).data)


class InvitationTokenView(APIView):
    """Public preview of an invitation link, and accepting it."""

    def get_permissions(self):
        return [AllowAny()] if self.request.method == "GET" else [IsAuthenticated()]

    @extend_schema(responses=s.InvitationPreviewSerializer)
    def get(self, request, token):
        invitation = services.get_invitation_by_token(token)
        return Response(s.InvitationPreviewSerializer(invitation).data)

    @extend_schema(request=None, responses=s.WorkspaceSerializer)
    def post(self, request, token):
        membership = services.accept_invitation(token, user=request.user, request=request)
        membership = _workspaces_for(request.user).get(pk=membership.pk)
        return Response(s.WorkspaceSerializer(membership).data)


class MyInvitationsView(APIView):
    """Pending invitations addressed to the signed-in user's confirmed email.
    Accepting one from here goes through the same email check."""

    permission_classes = [IsAuthenticated, IsEmailVerified]

    @extend_schema(responses=s.MyInvitationSerializer(many=True))
    def get(self, request):
        from django.utils import timezone

        qs = Invitation.objects.filter(
            email__iexact=request.user.email,
            status=Invitation.Status.PENDING,
            expires_at__gt=timezone.now(),
            organization__deleted_at__isnull=True,
        ).select_related("organization", "role", "invited_by")
        return Response(s.MyInvitationSerializer(qs, many=True).data)


class MyInvitationAcceptView(APIView):
    permission_classes = [IsAuthenticated, IsEmailVerified]

    @extend_schema(request=None, responses=s.WorkspaceSerializer)
    def post(self, request, pk):
        invitation = get_object_or_404(Invitation, pk=pk, email__iexact=request.user.email)
        membership = services.accept_invitation_obj(invitation, user=request.user, request=request)
        membership = _workspaces_for(request.user).get(pk=membership.pk)
        return Response(s.WorkspaceSerializer(membership).data)


class AuditLogViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    permission_classes = [IsAuthenticated, HasOrgPermission]
    required_permission = "audit.view"
    serializer_class = s.AuditLogSerializer
    search_fields = ["action", "target_label", "actor__email", "actor__full_name"]
    filterset_fields = ["action"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return AuditLog.objects.none()
        return AuditLog.objects.filter(organization_id=self.kwargs["org_pk"]).select_related("actor", "organization")


class RoleListView(APIView):
    @extend_schema(responses=s.RoleSerializer(many=True))
    def get(self, request):
        roles = Role.objects.filter(organization__isnull=True).prefetch_related("permissions").order_by("name")
        return Response(s.RoleSerializer(roles, many=True).data)
