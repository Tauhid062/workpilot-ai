import logging
import urllib.parse

from django.conf import settings
from django.db.models import Count
from django.http import HttpResponse, HttpResponseRedirect, JsonResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.ai_assistant import services as ai_services
from apps.core.exceptions import ServiceError
from apps.core.permissions import HasOrgPermission
from apps.finance import services as finance
from apps.projects import access

from . import calendar_feed, github, mail, stripe_pay
from . import serializers as s
from .models import CalendarFeed, EmailDelivery, GitHubActivity, GitHubRepository

log = logging.getLogger(__name__)


class Base(viewsets.ViewSet):
    permission_classes = [IsAuthenticated, HasOrgPermission]

    @property
    def membership(self):
        return self.request.membership


class IntegrationViewSet(Base):
    """Connected services for the workspace. Tokens never leave the server."""

    required_permission = "integrations.manage"

    def _repos(self):
        return (GitHubRepository.objects.filter(organization_id=self.membership.organization_id)
                .select_related("project").annotate(activity_count=Count("activity")))

    @extend_schema(responses=OpenApiTypes.OBJECT)
    def list(self, request, org_pk=None):
        integ = github.get_integration(self.membership.organization_id)
        return Response({
            "github": {
                "configured": github.is_configured(),
                "connected": integ is not None,
                "status": integ.status if integ else None,
                "account_login": integ.account_login if integ else "",
                "last_error": integ.last_error if integ else "",
                "connected_at": integ.created_at if integ else None,
                "webhooks_enabled": settings.GITHUB_WEBHOOKS,
                "callback_url": github.callback_url(),
                "webhook_url": github.webhook_url(),
                "repository_count": self._repos().count(),
            },
            "payments": {"mode": finance.payments_mode(), "webhook_url": f"{settings.PUBLIC_API_URL}/api/v1/integrations/stripe/webhook/"},
            "email": mail.status(),
        })

    @extend_schema(request=None, responses=OpenApiTypes.OBJECT)
    @action(detail=False, methods=["post"], url_path="github/connect")
    def github_connect(self, request, org_pk=None):
        return Response({"authorize_url": github.authorize_url(self.membership)})

    @extend_schema(request=None, responses={204: None})
    @action(detail=False, methods=["post"], url_path="github/disconnect")
    def github_disconnect(self, request, org_pk=None):
        github.disconnect(github.require_integration(self.membership.organization_id), membership=self.membership,
                          request=request)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(responses=OpenApiTypes.OBJECT)
    @action(detail=False, methods=["get"], url_path="github/available")
    def github_available(self, request, org_pk=None):
        return Response(github.available_repositories(github.require_integration(self.membership.organization_id)))

    @extend_schema(request=s.LinkRepositorySerializer, responses=s.RepositorySerializer(many=True))
    @action(detail=False, methods=["get", "post"], url_path="github/repositories")
    def github_repositories(self, request, org_pk=None):
        if request.method == "POST":
            body = s.LinkRepositorySerializer(data=request.data)
            body.is_valid(raise_exception=True)
            project = self._project(body.validated_data.get("project"))
            repo, note = github.link_repository(membership=self.membership, full_name=body.validated_data["full_name"],
                                                project=project, request=request)
            data = s.RepositorySerializer(self._repos().get(pk=repo.pk)).data
            return Response({**data, "note": note}, status=status.HTTP_201_CREATED)
        return Response(s.RepositorySerializer(self._repos(), many=True).data)

    def _project(self, project_id):
        if not project_id:
            return None
        return get_object_or_404(access.visible_projects(self.membership), pk=project_id)

    @extend_schema(request=s.RepositoryUpdateSerializer, responses=s.RepositorySerializer)
    @action(detail=False, methods=["patch", "delete"], url_path=r"github/repositories/(?P<repo_pk>[0-9a-f-]{36})")
    def github_repository(self, request, org_pk=None, repo_pk=None):
        repo = get_object_or_404(self._repos(), pk=repo_pk)
        if request.method == "DELETE":
            github.unlink_repository(repo, membership=self.membership, request=request)
            return Response(status=status.HTTP_204_NO_CONTENT)
        body = s.RepositoryUpdateSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        repo.project = self._project(body.validated_data["project"])
        repo.save(update_fields=["project", "updated_at"])
        return Response(s.RepositorySerializer(self._repos().get(pk=repo.pk)).data)

    @extend_schema(request=None, responses=OpenApiTypes.OBJECT)
    @action(detail=False, methods=["post"], url_path=r"github/repositories/(?P<repo_pk>[0-9a-f-]{36})/sync")
    def github_sync(self, request, org_pk=None, repo_pk=None):
        repo = get_object_or_404(self._repos(), pk=repo_pk)
        counts = github.sync_repository(repo)
        return Response({"counts": counts, "repository": s.RepositorySerializer(self._repos().get(pk=repo.pk)).data})


class ActivityViewSet(Base):
    """GitHub activity for projects and tasks the person can see. Team only."""

    required_permission = "tasks.view"

    @extend_schema(responses=s.GitHubActivitySerializer(many=True))
    def list(self, request, org_pk=None):
        if access.is_client(self.membership):
            return Response([])
        qs = (GitHubActivity.objects.filter(organization_id=self.membership.organization_id,
                                            repository__project__in=access.visible_projects(self.membership))
              .select_related("repository").prefetch_related("tasks__project"))
        p = request.query_params
        if p.get("project"):
            qs = qs.filter(repository__project_id=p["project"])
        if p.get("task"):
            qs = qs.filter(tasks=p["task"])
        if p.get("kind") in GitHubActivity.Kind.values:
            qs = qs.filter(kind=p["kind"])
        return Response(s.GitHubActivitySerializer(qs.order_by("-occurred_at")[:50], many=True).data)


class CalendarFeedViewSet(Base):
    """The person's private calendar subscription URL."""

    @extend_schema(responses=OpenApiTypes.OBJECT)
    def list(self, request, org_pk=None):
        feed = CalendarFeed.objects.filter(membership=self.membership).first()
        return Response({"exists": feed is not None, "created_at": feed.updated_at if feed else None,
                         "last_fetched_at": feed.last_fetched_at if feed else None})

    @extend_schema(request=None, responses=OpenApiTypes.OBJECT)
    def create(self, request, org_pk=None):
        token = calendar_feed.rotate(self.membership)
        return Response({"exists": True, "url": calendar_feed.feed_url(token)}, status=status.HTTP_201_CREATED)

    @extend_schema(request=None, responses={204: None})
    @action(detail=False, methods=["post"])
    def revoke(self, request, org_pk=None):
        calendar_feed.revoke(self.membership)
        return Response(status=status.HTTP_204_NO_CONTENT)


class EmailViewSet(Base):
    """Email approved AI drafts to the draft's client contacts."""

    required_permission = "email.send"

    def _draft(self, pk):
        return get_object_or_404(ai_services.draft_queryset(self.membership).select_related("client", "project__client"), pk=pk)

    @extend_schema(responses=OpenApiTypes.OBJECT)
    def list(self, request, org_pk=None):
        return Response(mail.status())

    @extend_schema(responses=OpenApiTypes.OBJECT)
    @action(detail=False, methods=["get"], url_path=r"drafts/(?P<draft_pk>[0-9a-f-]{36})/recipients")
    def recipients(self, request, org_pk=None, draft_pk=None):
        client, emails = mail.allowed_recipients(self._draft(draft_pk))
        return Response({"client": client.name if client else "", "recipients": emails, **mail.status()})

    @extend_schema(request=s.SendEmailSerializer, responses=s.DeliverySerializer)
    @action(detail=False, methods=["post"], url_path=r"drafts/(?P<draft_pk>[0-9a-f-]{36})/send")
    def send(self, request, org_pk=None, draft_pk=None):
        body = s.SendEmailSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        delivery = mail.send_draft(self._draft(draft_pk), membership=self.membership,
                                   recipients=body.validated_data["recipients"], request=request)
        return Response(s.DeliverySerializer(delivery).data, status=status.HTTP_201_CREATED)

    @extend_schema(responses=s.DeliverySerializer(many=True))
    @action(detail=False, methods=["get"])
    def deliveries(self, request, org_pk=None):
        qs = EmailDelivery.objects.filter(organization_id=self.membership.organization_id).select_related("sent_by")
        if request.query_params.get("draft"):
            qs = qs.filter(draft_id=request.query_params["draft"])
        return Response(s.DeliverySerializer(qs[:50], many=True).data)


class CheckoutViewSet(Base):
    required_permission = "invoices.view"

    @extend_schema(request=None, responses=OpenApiTypes.OBJECT)
    @action(detail=False, methods=["post"], url_path=r"(?P<invoice_pk>[0-9a-f-]{36})/checkout")
    def checkout(self, request, org_pk=None, invoice_pk=None):
        inv = get_object_or_404(finance.visible_invoices(self.membership).select_related("client"), pk=invoice_pk)
        checkout, url = stripe_pay.create_checkout(inv, membership=self.membership, request=request)
        return Response({"checkout_url": url, "session_id": checkout.session_id}, status=status.HTTP_201_CREATED)


# --- public endpoints (no session; each one checks its own credential) -----------
@require_GET
def github_callback(request):
    target = f"{settings.FRONTEND_URL}/app/integrations"
    if request.GET.get("error"):
        return HttpResponseRedirect(f"{target}?github=cancelled")
    try:
        github.complete_oauth(code=request.GET.get("code", ""), state=request.GET.get("state", ""), request=request)
    except ServiceError as exc:
        return HttpResponseRedirect(f"{target}?github=error&message={urllib.parse.quote(str(exc.detail))}")
    except Exception:
        log.exception("github oauth callback failed")
        return HttpResponseRedirect(f"{target}?github=error")
    return HttpResponseRedirect(f"{target}?github=connected")


@csrf_exempt
@require_POST
def github_webhook(request):
    code, message = github.handle_webhook(request.body, request.headers)
    return JsonResponse({"detail": message}, status=code)


@csrf_exempt
@require_POST
def stripe_webhook(request):
    try:
        code, message = stripe_pay.handle_webhook(request.body, request.headers.get("Stripe-Signature", ""))
    except ServiceError as exc:  # e.g. the invoice was cancelled meanwhile; tell Stripe not to retry forever
        log.error("stripe webhook not applied: %s", exc.detail)
        code, message = 200, str(exc.detail)
    return JsonResponse({"detail": message}, status=code)


@require_GET
def calendar_ics(request, token):
    feed = calendar_feed.find(token)
    if feed is None:
        return HttpResponse("Not found", status=404, content_type="text/plain")
    body = calendar_feed.render(feed.membership)
    CalendarFeed.objects.filter(pk=feed.pk).update(last_fetched_at=timezone.now())
    resp = HttpResponse(body, content_type="text/calendar; charset=utf-8")
    resp["Cache-Control"] = "private, max-age=300"
    return resp
