from django.urls import include, path
from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter(trailing_slash=True)
router.register("requirements", views.RequirementViewSet, basename="ai-requirement")
router.register("plans", views.PlanViewSet, basename="ai-plan")
router.register("communication", views.DraftViewSet, basename="ai-draft")
router.register("assistant/conversations", views.ConversationViewSet, basename="ai-conversation")

prefix = "organizations/<uuid:org_pk>/ai/"
urlpatterns = [
    path(prefix + "status/", views.StatusView.as_view(), name="ai-status"),
    path(prefix + "usage/", views.UsageView.as_view(), name="ai-usage"),
    path(prefix + "assistant/chat/", views.ChatView.as_view(), name="ai-chat"),
    path(
        prefix + "assistant/actions/<uuid:pk>/<str:decision>/",
        views.ActionView.as_view(),
        name="ai-action",
    ),
    path(prefix, include(router.urls)),
]
