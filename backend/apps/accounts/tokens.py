"""Signed, expiring tokens for email links. Nothing secret is stored in the DB:
verification tokens are signed with SECRET_KEY, and reset tokens use Django's
generator, which is invalidated as soon as the password changes."""
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.core import signing
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode

VERIFY_SALT = "workpilot.email-verify"
VERIFY_MAX_AGE = 60 * 60 * 72  # 3 days

password_reset_token = PasswordResetTokenGenerator()


def make_email_verification_token(user) -> str:
    return signing.dumps({"uid": str(user.pk), "email": user.email}, salt=VERIFY_SALT)


def read_email_verification_token(token: str) -> dict:
    """Raises signing.BadSignature / SignatureExpired."""
    return signing.loads(token, salt=VERIFY_SALT, max_age=VERIFY_MAX_AGE)


def encode_uid(user) -> str:
    return urlsafe_base64_encode(force_bytes(user.pk))


def decode_uid(uidb64: str) -> str:
    return force_str(urlsafe_base64_decode(uidb64))
