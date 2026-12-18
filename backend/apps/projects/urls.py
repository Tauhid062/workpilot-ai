from django.urls import include, path
from rest_framework.routers import SimpleRouter

from apps.clients import views as client_views

from . import insights, views

router = SimpleRouter(trailing_slash=True)
router.register("projects", views.ProjectViewSet, basename="project")
router.register("milestones", views.MilestoneViewSet, basename="milestone")
router.register("tasks", views.TaskViewSet, basename="task")
router.register("subtasks", views.SubTaskViewSet, basename="subtask")
router.register("comments", views.CommentViewSet, basename="comment")
router.register("activity", views.ActivityFeedViewSet, basename="activity")
router.register("clients", client_views.ClientViewSet, basename="client")
router.register("client-requests", client_views.ClientRequestViewSet, basename="client-request")

urlpatterns = [
    path("organizations/<uuid:org_pk>/", include(router.urls)),
    path("organizations/<uuid:org_pk>/dashboard/", insights.DashboardView.as_view(), name="dashboard"),
    path("organizations/<uuid:org_pk>/workload/", insights.WorkloadView.as_view(), name="workload"),
    path(
        "organizations/<uuid:org_pk>/workload/<uuid:pk>/",
        insights.MemberProfileView.as_view(),
        name="member-profile",
    ),
    path("organizations/<uuid:org_pk>/portal/", client_views.PortalView.as_view(), name="portal"),
]
