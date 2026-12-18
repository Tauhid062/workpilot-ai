from django.urls import include, path
from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter(trailing_slash=True)
router.register("invoices", views.InvoiceViewSet, basename="invoice")
router.register("proposals", views.ProposalViewSet, basename="proposal")

urlpatterns = [path("organizations/<uuid:org_pk>/", include(router.urls))]
