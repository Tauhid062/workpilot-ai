from django.urls import include, path
from rest_framework.routers import SimpleRouter

from . import admin_api, views

router = SimpleRouter(trailing_slash=True)
router.register("users", admin_api.AdminUserViewSet, basename="admin-user")
router.register("organizations", admin_api.AdminOrganizationViewSet, basename="admin-organization")
router.register("audit-logs", admin_api.AdminAuditLogViewSet, basename="admin-audit-log")

urlpatterns = [
    path("health/", views.HealthView.as_view(), name="health"),
    path("admin/overview/", admin_api.AdminOverviewView.as_view(), name="admin-overview"),
    path("admin/", include(router.urls)),
]
