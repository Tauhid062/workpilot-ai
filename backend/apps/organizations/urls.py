from django.urls import include, path
from rest_framework.routers import DefaultRouter, SimpleRouter

from . import views

router = DefaultRouter(trailing_slash=True)
router.register("organizations", views.OrganizationViewSet, basename="organization")

nested = SimpleRouter(trailing_slash=True)
nested.register("members", views.MemberViewSet, basename="member")
nested.register("invitations", views.InvitationViewSet, basename="invitation")
nested.register("audit-logs", views.AuditLogViewSet, basename="audit-log")

urlpatterns = [
    path("", include(router.urls)),
    path("organizations/<uuid:org_pk>/", include(nested.urls)),
    path("invitations/mine/", views.MyInvitationsView.as_view(), name="my-invitations"),
    path("invitations/mine/<uuid:pk>/accept/", views.MyInvitationAcceptView.as_view(), name="my-invitation-accept"),
    path("invitations/<str:token>/", views.InvitationTokenView.as_view(), name="invitation-token"),
    path("rbac/roles/", views.RoleListView.as_view(), name="rbac-roles"),
]
