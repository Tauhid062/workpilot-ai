"""Encryption for tokens and secrets kept in the database.

Tokens are encrypted with Fernet (AES-128-CBC + HMAC-SHA256). The key comes
from INTEGRATIONS_ENCRYPTION_KEY; when that is empty a key is derived from
DJANGO_SECRET_KEY so development works without extra setup.
"""
import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured


def _fernet():
    key = settings.INTEGRATIONS_ENCRYPTION_KEY
    if not key:
        key = base64.urlsafe_b64encode(hashlib.sha256(("workpilot-integrations:" + settings.SECRET_KEY).encode()).digest())
    try:
        return Fernet(key)
    except (ValueError, TypeError) as exc:
        raise ImproperlyConfigured("INTEGRATIONS_ENCRYPTION_KEY must be a Fernet key (32 url-safe base64 bytes).") from exc


def encrypt(value: str) -> str:
    return _fernet().encrypt(value.encode()).decode() if value else ""


def decrypt(value: str) -> str:
    if not value:
        return ""
    try:
        return _fernet().decrypt(value.encode()).decode()
    except InvalidToken:
        return ""


def sha256(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()
