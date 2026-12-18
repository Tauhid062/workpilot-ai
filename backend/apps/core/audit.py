"""Small helper so every service records audit events the same way."""
from .models import AuditLog

SENSITIVE_KEYS = {"password", "token", "secret", "refresh", "access"}


def _client_ip(request):
    if request is None:
        return None
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


def record(action, *, request=None, actor=None, organization=None, target=None, **metadata):
    if actor is None and request is not None and getattr(request, "user", None) is not None:
        actor = request.user if request.user.is_authenticated else None
    clean = {k: v for k, v in metadata.items() if k.lower() not in SENSITIVE_KEYS}
    return AuditLog.objects.create(
        organization=organization,
        actor=actor,
        action=action,
        target_type=target.__class__.__name__ if target is not None else "",
        target_id=str(getattr(target, "pk", "")) if target is not None else "",
        target_label=str(target)[:255] if target is not None else "",
        metadata=clean,
        ip_address=_client_ip(request),
        user_agent=(request.META.get("HTTP_USER_AGENT", "")[:255] if request else ""),
    )
