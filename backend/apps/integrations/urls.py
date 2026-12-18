from django.urls import include, path
from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter(trailing_slash=True)
router.register("integrations", views.IntegrationViewSet, basename="integration")
router.register("github-activity", views.ActivityViewSet, basename="github-activity")
router.register("calendar-feed", views.CalendarFeedViewSet, basename="calendar-feed")
router.register("email", views.EmailViewSet, basename="email")
router.register("payments/invoices", views.CheckoutViewSet, basename="invoice-checkout")

urlpatterns = [
    path("organizations/<uuid:org_pk>/", include(router.urls)),
    path("integrations/github/callback/", views.github_callback, name="github-callback"),
    path("integrations/github/webhook/", views.github_webhook, name="github-webhook"),
    path("integrations/stripe/webhook/", views.stripe_webhook, name="stripe-webhook"),
    path("calendar/<str:token>.ics", views.calendar_ics, name="calendar-ics"),
]
