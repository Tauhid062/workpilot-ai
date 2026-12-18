import secrets

from django.core.cache import cache
from django.db import transaction
from django.utils import timezone
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.core.permissions import HasOrgPermission

from . import services
from .models import Notification, NotificationPreference
from .serializers import NotificationSerializer, PreferenceSerializer, PreferenceUpdateSerializer, SocketTicketSerializer

TICKET_SECONDS = 30

Count = inline_serializer("NotificationCount", {"unread": serializers.IntegerField()})


class NotificationViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    """The caller's own notifications in this workspace. Nobody sees anyone else's."""

    permission_classes = [IsAuthenticated, HasOrgPermission]
    serializer_class = NotificationSerializer
    filterset_fields = ["kind"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Notification.objects.none()
        qs = Notification.objects.filter(user=self.request.user, organization_id=self.request.membership.organization_id)
        if self.request.query_params.get("unread") in ("1", "true"):
            qs = qs.filter(read_at__isnull=True)
        return qs

    @extend_schema(responses=Count)
    @action(detail=False, methods=["get"])
    def unread_count(self, request, org_pk=None):
        return Response({"unread": self.get_queryset().filter(read_at__isnull=True).count()})

    @extend_schema(request=None, responses=NotificationSerializer)
    @action(detail=True, methods=["post"])
    def read(self, request, org_pk=None, pk=None):
        item = self.get_object()
        if item.read_at is None:
            item.read_at = timezone.now()
            item.save(update_fields=["read_at", "updated_at"])
        return Response(NotificationSerializer(item).data)

    @extend_schema(request=None, responses=Count)
    @action(detail=False, methods=["post"])
    def read_all(self, request, org_pk=None):
        self.get_queryset().filter(read_at__isnull=True).update(read_at=timezone.now())
        return Response({"unread": 0})

    def _prefs(self):
        org_id = self.request.membership.organization_id
        uid = self.request.user.pk
        out = []
        for kind, label in Notification.Kind.choices:
            in_app, email = services.preferences_for(org_id, [uid], kind)[uid]
            out.append({"kind": kind, "label": label, "in_app": in_app, "email": email})
        return out

    @extend_schema(methods=["GET"], request=None, responses=PreferenceSerializer(many=True))
    @extend_schema(methods=["PUT"], request=PreferenceUpdateSerializer, responses=PreferenceSerializer(many=True))
    @action(detail=False, methods=["get", "put"])
    def preferences(self, request, org_pk=None):
        """Which kinds of notification you get in the app and by email."""
        if request.method == "PUT":
            data = PreferenceUpdateSerializer(data=request.data)
            data.is_valid(raise_exception=True)
            with transaction.atomic():
                for item in data.validated_data["preferences"]:
                    NotificationPreference.objects.update_or_create(
                        organization_id=request.membership.organization_id,
                        user=request.user,
                        kind=item["kind"],
                        defaults={"in_app": item["in_app"], "email": item["email"]},
                    )
        return Response(self._prefs())

    @extend_schema(request=None, responses=SocketTicketSerializer)
    @action(detail=False, methods=["post"], url_path="socket-ticket")
    def socket_ticket(self, request, org_pk=None):
        """A one-use ticket, good for 30 seconds, to open the live notification socket.

        Browsers can't send an Authorization header on a websocket, so the
        app swaps its session for this short ticket instead of putting a
        token in the socket address."""
        ticket = secrets.token_urlsafe(32)
        cache.set(f"wsticket:{ticket}", {"user": str(request.user.pk), "org": str(request.membership.organization_id)}, TICKET_SECONDS)
        return Response({"ticket": ticket, "expires_in": TICKET_SECONDS})
