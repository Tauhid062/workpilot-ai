from django.urls import include, path
from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter(trailing_slash=True)
router.register("workflows", views.WorkflowViewSet, basename="workflow")
router.register("workflow-runs", views.ExecutionViewSet, basename="workflow-run")
router.register("workflow-approvals", views.ApprovalViewSet, basename="workflow-approval")

urlpatterns = [path("organizations/<uuid:org_pk>/", include(router.urls))]
