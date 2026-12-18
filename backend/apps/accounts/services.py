from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import signing
from django.db import transaction
from django.utils import timezone

from apps.core import audit
from apps.core.exceptions import ServiceError

from . import tokens
from .tasks import send_email_task

User = get_user_model()


def _queue_email(to, subject, body):
    transaction.on_commit(lambda: send_email_task.delay(to, subject, body))


def send_verification_email(user):
    token = tokens.make_email_verification_token(user)
    link = f"{settings.FRONTEND_URL}/verify-email?token={token}"
    _queue_email(
        user.email,
        "Confirm your email for WorkPilot AI",
        f"Hi {user.full_name},\n\nConfirm your email address to finish setting up WorkPilot AI:\n{link}\n\n"
        "The link expires in 3 days. If you didn't create an account, you can ignore this email.",
    )


@transaction.atomic
def register_user(*, email, password, full_name, request=None):
    if User.objects.filter(email__iexact=email).exists():
        raise ServiceError("An account with this email already exists.", code="email_taken")
    user = User.objects.create_user(email=email, password=password, full_name=full_name.strip())
    send_verification_email(user)
    audit.record("auth.registered", request=request, actor=user, target=user)
    return user


@transaction.atomic
def verify_email(token: str, request=None):
    try:
        data = tokens.read_email_verification_token(token)
    except signing.SignatureExpired:
        raise ServiceError("This verification link has expired. Request a new one.", code="token_expired")
    except signing.BadSignature:
        raise ServiceError("This verification link is not valid.", code="token_invalid")
    user = User.objects.filter(pk=data.get("uid"), email__iexact=data.get("email", "")).first()
    if user is None:
        raise ServiceError("This verification link is not valid.", code="token_invalid")
    if user.email_verified_at is None:
        user.email_verified_at = timezone.now()
        user.save(update_fields=["email_verified_at", "updated_at"])
        audit.record("auth.email_verified", request=request, actor=user, target=user)
    return user


def request_password_reset(email: str, request=None):
    """Always succeeds from the caller's point of view, so it can't be used to
    discover which emails have accounts."""
    user = User.objects.filter(email__iexact=email, is_active=True).first()
    if user is None:
        return
    token = tokens.password_reset_token.make_token(user)
    link = f"{settings.FRONTEND_URL}/reset-password?uid={tokens.encode_uid(user)}&token={token}"
    _queue_email(
        user.email,
        "Reset your WorkPilot AI password",
        f"Hi {user.full_name},\n\nSomeone asked to reset the password for this account. "
        f"If it was you, choose a new password here:\n{link}\n\n"
        "If you didn't ask for this, you can ignore this email. Your password won't change.",
    )
    audit.record("auth.password_reset_requested", request=request, actor=user, target=user)


@transaction.atomic
def reset_password(*, uid, token, new_password, request=None):
    from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken

    try:
        user = User.objects.get(pk=tokens.decode_uid(uid))
    except (User.DoesNotExist, ValueError, TypeError, OverflowError):
        raise ServiceError("This reset link is not valid.", code="token_invalid")
    except Exception:  # malformed base64 / uuid
        raise ServiceError("This reset link is not valid.", code="token_invalid")
    if not tokens.password_reset_token.check_token(user, token):
        raise ServiceError("This reset link is not valid or has expired.", code="token_invalid")
    user.set_password(new_password)
    user.save(update_fields=["password", "updated_at"])
    # Sign the user out everywhere.
    for outstanding in OutstandingToken.objects.filter(user=user):
        BlacklistedToken.objects.get_or_create(token=outstanding)
    audit.record("auth.password_reset", request=request, actor=user, target=user)
    return user


@transaction.atomic
def complete_onboarding(user, *, account_type, work_type="", team_size="", goals=None,
                        organization_name="", request=None):
    from apps.organizations.models import Organization
    from apps.organizations.services import create_organization

    user.account_type = account_type
    user.work_type = work_type
    user.team_size = team_size
    user.goals = goals or []
    user.onboarding_completed_at = timezone.now()
    user.save()

    org = None
    if account_type in (User.AccountType.FREELANCER, User.AccountType.COMPANY_OWNER):
        kind = (
            Organization.Kind.FREELANCER
            if account_type == User.AccountType.FREELANCER
            else Organization.Kind.COMPANY
        )
        name = organization_name.strip() or (
            f"{user.full_name.split(' ')[0]}'s workspace" if kind == Organization.Kind.FREELANCER else ""
        )
        if not name:
            raise ServiceError("Give your company workspace a name.", code="organization_name_required")
        org = create_organization(
            user=user,
            name=name,
            kind=kind,
            work_type=work_type,
            team_size=team_size,
            plan=Organization.Plan.FREE,
            request=request,
        )
    audit.record("auth.onboarding_completed", request=request, actor=user, target=user, account_type=account_type)
    return org
