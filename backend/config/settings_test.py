"""Test settings: same as production code paths, with fast, isolated backends."""
import os

os.environ.setdefault("DEBUG", "1")

from .settings import *  # noqa: E402,F401,F403
from .settings import REST_FRAMEWORK  # noqa: E402

CELERY_TASK_ALWAYS_EAGER = True
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
CHANNEL_LAYERS = {"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}}
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
REST_FRAMEWORK = {
    **REST_FRAMEWORK,
    "DEFAULT_THROTTLE_RATES": {**REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"], "auth": "1000/min", "auth_sensitive": "1000/min", "ai": "1000/min"},
}
# Tests never call a real AI service; the deterministic demo provider stands in.
AI_PROVIDER = "demo"
ANTHROPIC_API_KEY = ""
AI_MONTHLY_TOKEN_LIMIT = 0
PAYMENTS_MODE = "simulated"
# Plan limits are switched off for most tests; tests/test_billing.py switches them on.
BILLING_ENFORCE_LIMITS = False
