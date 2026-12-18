from django.urls import include, path
from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter(trailing_slash=True)
router.register("analytics", views.AnalyticsViewSet, basename="analytics")

urlpatterns = [path("organizations/<uuid:org_pk>/", include(router.urls))]
