"""WorkPilot AI settings.

Every secret and environment-specific value comes from the environment
(see the repository's .env.example). Nothing real is hardcoded here.
"""
import os
from datetime import timedelta
from pathlib import Path

import environ
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = BASE_DIR.parent

# Render injects these for web services. Using them as defaults keeps a Render
# deploy working without hardcoding its onrender.com address in .env.
_RENDER_URL = os.environ.get("RENDER_EXTERNAL_URL", "").rstrip("/")
_RENDER_HOST = os.environ.get("RENDER_EXTERNAL_HOSTNAME", "")
_DEFAULT_HOSTS = ["localhost", "127.0.0.1"] + ([_RENDER_HOST] if _RENDER_HOST else [])
_DEFAULT_WEB_ORIGIN = _RENDER_URL or "http://localhost:5173"
_DEFAULT_API_ORIGIN = _RENDER_URL or "http://localhost:8000"

env = environ.Env(
    DEBUG=(bool, False),
    ALLOWED_HOSTS=(list, _DEFAULT_HOSTS),
    CORS_ALLOWED_ORIGINS=(list, [_DEFAULT_WEB_ORIGIN]),
    CSRF_TRUSTED_ORIGINS=(list, [_DEFAULT_WEB_ORIGIN]),
    CELERY_TASK_ALWAYS_EAGER=(bool, False),
    JWT_ACCESS_MINUTES=(int, 15),
    JWT_REFRESH_DAYS=(int, 7),
    SECURE_COOKIES=(bool, False),
)
environ.Env.read_env(REPO_DIR / ".env", overwrite=False)

SECRET_KEY = env("DJANGO_SECRET_KEY", default="")
DEBUG = env("DEBUG")
if not SECRET_KEY:
    if not DEBUG:
        raise RuntimeError("DJANGO_SECRET_KEY must be set when DEBUG is off.")
    SECRET_KEY = "dev-only-insecure-key-do-not-use-in-production"

ALLOWED_HOSTS = env("ALLOWED_HOSTS")
FRONTEND_URL = env("FRONTEND_URL", default=_DEFAULT_WEB_ORIGIN).rstrip("/")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # third party
    "rest_framework",
    "rest_framework_simplejwt.token_blacklist",
    "django_filters",
    "corsheaders",
    "drf_spectacular",
    "channels",
    # local
    "apps.core",
    "apps.accounts",
    "apps.organizations",
    "apps.clients",
    "apps.projects",
    "apps.ai_assistant",
    "apps.notifications",
    "apps.workflows",
    "apps.qa",
    "apps.finance",
    "apps.analytics",
    "apps.billing",
    "apps.integrations",
    "apps.messaging",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

DATABASES = {
    "default": env.db(
        "DATABASE_URL", default="postgres://workpilot:workpilot@localhost:5432/workpilot"
    )
}
DATABASES["default"]["ATOMIC_REQUESTS"] = False
DATABASES["default"]["CONN_MAX_AGE"] = env.int("DB_CONN_MAX_AGE", default=60)
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

REDIS_URL = env("REDIS_URL", default="redis://localhost:6379/0")

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": REDIS_URL,
    }
}

CHANNEL_LAYERS = {
    "default": {
        "BACKEND": "channels_redis.core.RedisChannelLayer",
        "CONFIG": {"hosts": [REDIS_URL]},
    }
}

AUTH_USER_MODEL = "accounts.User"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]
try:  # argon2 is optional; fall back to PBKDF2 when not installed
    import argon2  # noqa: F401
except ImportError:  # pragma: no cover
    PASSWORD_HASHERS = PASSWORD_HASHERS[1:]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

# --- REST framework -------------------------------------------------------
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_PAGINATION_CLASS": "apps.core.pagination.StandardPagination",
    "PAGE_SIZE": 20,
    "DEFAULT_FILTER_BACKENDS": [
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.SearchFilter",
        "rest_framework.filters.OrderingFilter",
    ],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "EXCEPTION_HANDLER": "apps.core.exceptions.api_exception_handler",
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "anon": env("THROTTLE_ANON", default="60/min"),
        "user": env("THROTTLE_USER", default="600/min"),
        "auth": env("THROTTLE_AUTH", default="10/min"),
        "auth_sensitive": env("THROTTLE_AUTH_SENSITIVE", default="5/min"),
        "ai": env("THROTTLE_AI", default="20/min"),
    },
    "TEST_REQUEST_DEFAULT_FORMAT": "json",
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=env("JWT_ACCESS_MINUTES")),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=env("JWT_REFRESH_DAYS")),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "UPDATE_LAST_LOGIN": True,
    "AUTH_HEADER_TYPES": ("Bearer",),
    "USER_ID_FIELD": "id",
}
REFRESH_COOKIE_NAME = "wp_refresh"
REFRESH_COOKIE_PATH = "/api/v1/auth/"
SECURE_COOKIES = env("SECURE_COOKIES")

SPECTACULAR_SETTINGS = {
    "TITLE": "WorkPilot AI API",
    "DESCRIPTION": "Automate Work. Connect People. Deliver Faster.",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "COMPONENT_SPLIT_REQUEST": True,
    "ENUM_NAME_OVERRIDES": {
        "OrganizationKindEnum": "apps.organizations.models.Organization.Kind",
        "InvitationStatusEnum": "apps.organizations.models.Invitation.Status",
        "WorkspaceRoleEnum": "apps.core.rbac.ROLE_KEYS",
        "ProjectStatusEnum": "apps.projects.models.Project.Status",
        "ProjectMemberRoleEnum": "apps.projects.models.ProjectMember.Role",
        "TaskStatusEnum": "apps.projects.models.Task.Status",
        "RequirementStatusEnum": "apps.ai_assistant.models.ProjectRequirement.Status",
        "PlanStatusEnum": "apps.ai_assistant.models.ProjectPlan.Status",
        "DraftStatusEnum": "apps.ai_assistant.models.CommunicationDraft.Status",
        "DraftKindEnum": "apps.ai_assistant.models.CommunicationDraft.Kind",
        "AIMessageRoleEnum": "apps.ai_assistant.models.AIMessage.Role",
        "RequirementSectionEnum": "apps.ai_assistant.serializers.SECTION_CHOICES",
        "RequirementItemSectionEnum": "apps.ai_assistant.schemas.ITEM_SECTIONS",
        "ExecutionStatusEnum": "apps.workflows.models.WorkflowExecution.Status",
        "ApprovalStatusEnum": "apps.workflows.models.WorkflowApproval.Status",
        "NotificationKindEnum": "apps.notifications.models.Notification.Kind",
        "BugStatusEnum": "apps.qa.models.BugReport.Status",
        "BugSeverityEnum": "apps.qa.models.BugReport.Severity",
        "BugPriorityEnum": "apps.qa.models.BugReport.Priority",
        "InvoiceStatusEnum": "apps.finance.models.Invoice.Status",
        "ProposalStatusEnum": "apps.finance.models.Proposal.Status",
        "BillingRecordKindEnum": "apps.billing.models.BillingRecord.Kind",
    },
}

CORS_ALLOWED_ORIGINS = env("CORS_ALLOWED_ORIGINS")
CORS_ALLOW_CREDENTIALS = True
CORS_ALLOW_HEADERS = [
    "accept",
    "authorization",
    "content-type",
    "x-organization-id",
    "x-requested-with",
]
CSRF_TRUSTED_ORIGINS = env("CSRF_TRUSTED_ORIGINS")

# --- Celery ---------------------------------------------------------------
CELERY_BROKER_URL = env("CELERY_BROKER_URL", default=REDIS_URL)
CELERY_RESULT_BACKEND = env("CELERY_RESULT_BACKEND", default=REDIS_URL)
CELERY_TASK_ALWAYS_EAGER = env("CELERY_TASK_ALWAYS_EAGER")
CELERY_TASK_EAGER_PROPAGATES = True
CELERY_TASK_ACKS_LATE = True
CELERY_TASK_TIME_LIMIT = 300
# The workflow clock: schedules, overdue tasks, approval expiry, lost retries.
CELERY_BEAT_SCHEDULE = {
    "workflows-tick": {"task": "workflows.tick", "schedule": 60.0},
    # Overdue invoices, expired proposals, deadline and payment reminders.
    # Hourly, but each reminder goes out once a day at most.
    "daily-reminders": {"task": "notifications.daily_reminders", "schedule": 3600.0},
}

# --- Email ----------------------------------------------------------------
EMAIL_BACKEND = env("EMAIL_BACKEND", default="django.core.mail.backends.console.EmailBackend")
EMAIL_HOST = env("EMAIL_HOST", default="")
EMAIL_PORT = env.int("EMAIL_PORT", default=587)
EMAIL_HOST_USER = env("EMAIL_HOST_USER", default="")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", default="")
EMAIL_USE_TLS = env.bool("EMAIL_USE_TLS", default=True)
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="WorkPilot AI <no-reply@workpilot.local>")

# --- Payments -------------------------------------------------------------
# "stripe" sends clients to Stripe Checkout and records the payment only from
# Stripe's signed webhook. "simulated" shows a clearly labelled test checkout
# (no money moves); "off" hides online payment. Card details are never stored
# here: Stripe's hosted page takes them.
PAYMENTS_MODE = env("PAYMENTS_MODE", default="simulated" if DEBUG else "off")
if PAYMENTS_MODE not in ("simulated", "stripe", "off"):
    raise ImproperlyConfigured("PAYMENTS_MODE must be 'simulated', 'stripe' or 'off'.")
STRIPE_SECRET_KEY = env("STRIPE_SECRET_KEY", default="")
STRIPE_WEBHOOK_SECRET = env("STRIPE_WEBHOOK_SECRET", default="")
STRIPE_API_BASE = env("STRIPE_API_BASE", default="https://api.stripe.com")
if PAYMENTS_MODE == "stripe" and not (STRIPE_SECRET_KEY and STRIPE_WEBHOOK_SECRET):
    raise ImproperlyConfigured("PAYMENTS_MODE=stripe needs STRIPE_SECRET_KEY and STRIPE_WEBHOOK_SECRET.")

# --- Integrations ---------------------------------------------------------
# Public base URL of this API, used for OAuth callbacks and webhooks, like
# https://api.example.com. Defaults to the local dev server.
PUBLIC_API_URL = env("PUBLIC_API_URL", default=_DEFAULT_API_ORIGIN).rstrip("/")
# Key that encrypts stored OAuth tokens (a Fernet key: 32 url-safe base64 bytes).
# When empty, a key is derived from DJANGO_SECRET_KEY; set a separate one in production.
INTEGRATIONS_ENCRYPTION_KEY = env("INTEGRATIONS_ENCRYPTION_KEY", default="")
GITHUB_CLIENT_ID = env("GITHUB_CLIENT_ID", default="")
GITHUB_CLIENT_SECRET = env("GITHUB_CLIENT_SECRET", default="")
GITHUB_API_BASE = env("GITHUB_API_BASE", default="https://api.github.com")
GITHUB_OAUTH_BASE = env("GITHUB_OAUTH_BASE", default="https://github.com")
# Webhooks need a URL GitHub can reach. Off by default for local development,
# where "Sync now" pulls activity instead.
GITHUB_WEBHOOKS = env.bool("GITHUB_WEBHOOKS", default=False)

# --- AI ---------------------------------------------------------------------
# With no key the app runs in demo mode: deterministic, clearly labelled output.
ANTHROPIC_API_KEY = env("ANTHROPIC_API_KEY", default="")
AI_PROVIDER = env("AI_PROVIDER", default="") or ("anthropic" if ANTHROPIC_API_KEY else "demo")
AI_MODEL = env("AI_MODEL", default="claude-opus-5-5")
AI_EFFORT = env("AI_EFFORT", default="medium")  # low | medium | high | xhigh | max
AI_MAX_TOKENS = env.int("AI_MAX_TOKENS", default=16000)
AI_TIMEOUT_SECONDS = env.int("AI_TIMEOUT_SECONDS", default=120)
# "default" lets the API retry a refused request on a fallback model; empty turns it off.
AI_REFUSAL_FALLBACKS = env("AI_REFUSAL_FALLBACKS", default="default")
# Tokens one workspace may use per calendar month; 0 means no limit.
AI_MONTHLY_TOKEN_LIMIT = env.int("AI_MONTHLY_TOKEN_LIMIT", default=0)

# --- Security hardening -----------------------------------------------------
SESSION_COOKIE_SECURE = SECURE_COOKIES
CSRF_COOKIE_SECURE = SECURE_COOKIES
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
SECURE_REFERRER_POLICY = "same-origin"
if not DEBUG:
    # Behind nginx or a load balancer that terminates TLS and sets X-Forwarded-Proto.
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_HSTS_SECONDS = env.int("SECURE_HSTS_SECONDS", default=0)
    SECURE_HSTS_INCLUDE_SUBDOMAINS = env.bool("SECURE_HSTS_INCLUDE_SUBDOMAINS", default=False)
    # Usually the proxy redirects http to https; set true if nothing in front does.
    SECURE_SSL_REDIRECT = env.bool("SECURE_SSL_REDIRECT", default=False)
    SECURE_REDIRECT_EXEMPT = [r"^api/v1/health/$"]

# The Swagger page and Django admin are on in development and off in production
# unless switched on. Neither is reachable through the production nginx anyway
# except the API docs, which sit under /api/.
API_DOCS = env.bool("API_DOCS", default=DEBUG)
DJANGO_ADMIN = env.bool("DJANGO_ADMIN", default=DEBUG)

DATA_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": env("LOG_LEVEL", default="INFO")},
}
