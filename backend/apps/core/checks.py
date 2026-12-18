"""Deployment checks: `python manage.py check --deploy` prints these next to Django's own."""
from django.conf import settings
from django.core.checks import Error, Tags, Warning, register


@register(Tags.security, deploy=True)
def workpilot_deploy_checks(app_configs, **kwargs):
    out = []
    if settings.DEBUG:
        return out
    if not settings.SECURE_COOKIES:
        out.append(Warning("SECURE_COOKIES is off, so the refresh cookie can travel over plain http.",
                           hint="Set SECURE_COOKIES=true when the site is served over https.", id="workpilot.W001"))
    if settings.PAYMENTS_MODE == "simulated":
        out.append(Warning("PAYMENTS_MODE is simulated in production. Test payments are labelled, but clients may be confused.",
                           hint="Use PAYMENTS_MODE=off or stripe.", id="workpilot.W002"))
    if settings.EMAIL_BACKEND.endswith(("console.EmailBackend", "locmem.EmailBackend", "dummy.EmailBackend")):
        out.append(Warning("Email isn't delivered: the console backend only prints messages.",
                           hint="Set EMAIL_BACKEND and the SMTP settings.", id="workpilot.W003"))
    if any(o.startswith("http://") and "localhost" not in o for o in settings.CORS_ALLOWED_ORIGINS):
        out.append(Warning("A CORS origin uses plain http.", id="workpilot.W004"))
    if settings.FRONTEND_URL.startswith("http://") and "localhost" not in settings.FRONTEND_URL:
        out.append(Warning("FRONTEND_URL uses plain http; links in emails and OAuth redirects won't be secure.",
                           id="workpilot.W005"))
    if not settings.INTEGRATIONS_ENCRYPTION_KEY:
        out.append(Warning("INTEGRATIONS_ENCRYPTION_KEY is empty, so integration tokens are encrypted with a key "
                           "derived from DJANGO_SECRET_KEY. Rotating the secret key would make them unreadable.",
                           hint="Set a separate Fernet key.", id="workpilot.W006"))
    if len(settings.SECRET_KEY) < 40:
        out.append(Error("SECRET_KEY is too short for production.", hint="Use at least 50 random characters.",
                         id="workpilot.E001"))
    return out
