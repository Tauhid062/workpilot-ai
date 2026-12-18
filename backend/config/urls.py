from django.conf import settings
from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

api_v1 = [
    path("auth/", include("apps.accounts.urls")),
    path("", include("apps.organizations.urls")),
    path("", include("apps.projects.urls")),
    path("", include("apps.ai_assistant.urls")),
    path("", include("apps.workflows.urls")),
    path("", include("apps.qa.urls")),
    path("", include("apps.finance.urls")),
    path("", include("apps.analytics.urls")),
    path("", include("apps.billing.urls")),
    path("", include("apps.integrations.urls")),
    path("", include("apps.messaging.urls")),
    path("", include("apps.notifications.urls")),
    path("", include("apps.core.urls")),
]

urlpatterns = [path("api/v1/", include(api_v1))]
if settings.DJANGO_ADMIN:
    urlpatterns.append(path("django-admin/", admin.site.urls))
if settings.API_DOCS:
    urlpatterns += [
        path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
        path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="docs"),
    ]
