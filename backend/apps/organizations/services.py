"""Business rules for workspaces, memberships and invitations.

Views call these functions; they never touch the ORM rules directly. Every
function that changes state runs in a transaction and records an audit event.
"""
from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.text import slugify

from apps.accounts.tasks import send_email_task
from apps.core import audit, rbac
from apps.core.exceptions import ServiceError

from .models import Invitation, Organization, OrganizationMembership, Permission, Role


# --- RBAC seeding ------------------------------------------------------------
def sync_rbac(permission_model=Permission, role_model=Role):
    """Create or update system permissions and roles from apps.core.rbac.

    Accepts models so the data migration can pass historical models."""
    perms = {}
    for codename, (module, description) in rbac.PERMISSIONS.items():
        perm, _ = permission_model.objects.update_or_create(
            codename=codename, defaults={"module": module, "description": description}
        )
        perms[codename] = perm
    permission_model.objects.exclude(codename__in=rbac.PERMISSIONS.keys()).delete()

    for key, (name, description, codenames) in rbac.ROLES.items():
        role, _ = role_model.objects.update_or_create(
            key=key,
            organization=None,
            defaults={"name": name, "description": description, "is_system": True},
        )
        role.permissions.set([perms[c] for c in codenames])


def system_role(key: str) -> Role:
    try:
        return Role.objects.get(key=key, organization__isnull=True)
    except Role.DoesNotExist:
        sync_rbac()
        return Role.objects.get(key=key, organization__isnull=True)


# --- Workspaces --------------------------------------------------------------
def _unique_slug(name: str) -> str:
    base = slugify(name)[:120] or "workspace"
    slug, n = base, 2
    while Organization.all_objects.filter(slug=slug).exists():
        slug = f"{base}-{n}"
        n += 1
    return slug


@transaction.atomic
def create_organization(*, user, name, kind=Organization.Kind.COMPANY, request=None, **fields):
    org = Organization.objects.create(
        name=name.strip(), slug=_unique_slug(name), kind=kind, created_by=user, **fields
    )
    role_key = rbac.FREELANCER if kind == Organization.Kind.FREELANCER else rbac.OWNER
    OrganizationMembership.objects.create(organization=org, user=user, role=system_role(role_key))
    user.last_active_organization = org
    user.save(update_fields=["last_active_organization", "updated_at"])
    audit.record("organization.created", request=request, actor=user, organization=org, target=org)
    return org


@transaction.atomic
def update_organization(org, *, request, **changes):
    for field, value in changes.items():
        setattr(org, field, value)
    org.save()
    audit.record("organization.updated", request=request, organization=org, target=org, fields=sorted(changes))
    return org


@transaction.atomic
def delete_organization(org, *, request):
    org.soft_delete()
    audit.record("organization.deleted", request=request, organization=org, target=org)


def _admin_count(org) -> int:
    return OrganizationMembership.objects.filter(
        organization=org, role__key__in=rbac.ADMIN_ROLES, status=OrganizationMembership.Status.ACTIVE
    ).count()


# --- Members -----------------------------------------------------------------
@transaction.atomic
def change_member_role(membership, *, new_role_key, actor_membership, request):
    if new_role_key not in rbac.ROLES:
        raise ServiceError("Unknown role.", code="invalid_role")
    if membership.pk == actor_membership.pk:
        raise ServiceError("You can't change your own role.", code="self_role_change")
    if not rbac.can_assign(actor_membership.role.key, new_role_key):
        raise ServiceError("You can't give this role.", code="role_not_assignable", status_code=403)
    if not rbac.can_assign(actor_membership.role.key, membership.role.key):
        raise ServiceError("You can't change this member's role.", code="role_not_assignable", status_code=403)
    old = membership.role.key
    if old == rbac.CLIENT and new_role_key != rbac.CLIENT:
        from apps.billing import limits

        limits.check(membership.organization, "members")
    membership.role = system_role(new_role_key)
    membership.save(update_fields=["role", "updated_at"])
    audit.record(
        "member.role_changed",
        request=request,
        organization=membership.organization,
        target=membership.user,
        old_role=old,
        new_role=new_role_key,
    )
    return membership


@transaction.atomic
def remove_member(membership, *, actor_membership, request):
    org = membership.organization
    is_self = membership.pk == actor_membership.pk
    if not is_self and not rbac.can_assign(actor_membership.role.key, membership.role.key):
        raise ServiceError("You can't remove this member.", code="cannot_remove", status_code=403)
    if membership.role.key in rbac.ADMIN_ROLES and _admin_count(org) <= 1:
        raise ServiceError(
            "A workspace needs at least one owner. Make someone else an owner first.",
            code="last_owner",
        )
    user = membership.user
    membership.delete()
    if user.last_active_organization_id == org.id:
        user.last_active_organization = None
        user.save(update_fields=["last_active_organization", "updated_at"])
    audit.record("member.left" if is_self else "member.removed", request=request, organization=org, target=user)


# --- Invitations ---------------------------------------------------------------
def _send_invitation_email(invitation, raw_token, inviter):
    link = f"{settings.FRONTEND_URL}/invite/{raw_token}"
    body = (
        f"{inviter.full_name} invited you to join {invitation.organization.name} on WorkPilot AI "
        f"as {invitation.role.name}.\n\n"
        + (f'Message: "{invitation.message}"\n\n' if invitation.message else "")
        + f"Accept the invitation: {link}\n\nThis link expires on {invitation.expires_at:%B %d, %Y}."
    )
    transaction.on_commit(
        lambda: send_email_task.delay(invitation.email, f"Join {invitation.organization.name} on WorkPilot AI", body)
    )


@transaction.atomic
def create_invitation(*, organization, email, role_key, actor_membership, message="", request=None):
    email = email.strip().lower()
    if role_key not in rbac.ROLES:
        raise ServiceError("Unknown role.", code="invalid_role")
    if not rbac.can_assign(actor_membership.role.key, role_key):
        raise ServiceError("You can't invite people with this role.", code="role_not_assignable", status_code=403)
    if OrganizationMembership.objects.filter(organization=organization, user__email__iexact=email).exists():
        raise ServiceError("This person is already a member.", code="already_member")
    if role_key != rbac.CLIENT:
        from apps.billing import limits

        limits.check(organization, "members")

    Invitation.objects.filter(
        organization=organization, email=email, status=Invitation.Status.PENDING, expires_at__lte=timezone.now()
    ).update(status=Invitation.Status.EXPIRED)

    raw, hashed = Invitation.generate_token()
    try:
        with transaction.atomic():
            invitation = Invitation.objects.create(
                organization=organization,
                email=email,
                role=system_role(role_key),
                token_hash=hashed,
                message=message,
                invited_by=actor_membership.user,
                expires_at=timezone.now() + Invitation.DEFAULT_TTL,
            )
    except IntegrityError:
        raise ServiceError("An invitation is already pending for this email.", code="invite_pending")

    _send_invitation_email(invitation, raw, actor_membership.user)
    audit.record(
        "invitation.created", request=request, organization=organization, target=invitation, role=role_key
    )
    invitation.raw_token = raw  # only available at creation time
    return invitation


@transaction.atomic
def resend_invitation(invitation, *, request):
    if invitation.status != Invitation.Status.PENDING:
        raise ServiceError("Only pending invitations can be resent.", code="not_pending")
    raw, hashed = Invitation.generate_token()
    invitation.token_hash = hashed
    invitation.expires_at = timezone.now() + Invitation.DEFAULT_TTL
    invitation.save(update_fields=["token_hash", "expires_at", "updated_at"])
    _send_invitation_email(invitation, raw, request.user)
    audit.record("invitation.resent", request=request, organization=invitation.organization, target=invitation)
    return invitation


@transaction.atomic
def revoke_invitation(invitation, *, request):
    if invitation.status != Invitation.Status.PENDING:
        raise ServiceError("Only pending invitations can be revoked.", code="not_pending")
    invitation.status = Invitation.Status.REVOKED
    invitation.save(update_fields=["status", "updated_at"])
    audit.record("invitation.revoked", request=request, organization=invitation.organization, target=invitation)


def get_invitation_by_token(raw_token: str) -> Invitation:
    invitation = (
        Invitation.objects.select_related("organization", "role", "invited_by")
        .filter(token_hash=Invitation.hash_token(raw_token), organization__deleted_at__isnull=True)
        .first()
    )
    if invitation is None:
        raise ServiceError("This invitation link is not valid.", code="invalid_invitation", status_code=404)
    return invitation


def accept_invitation(raw_token: str, *, user, request=None):
    return accept_invitation_obj(get_invitation_by_token(raw_token), user=user, request=request)


@transaction.atomic
def accept_invitation_obj(invitation, *, user, request=None):
    invitation = Invitation.objects.select_for_update().select_related("organization", "role").get(pk=invitation.pk)
    if invitation.status != Invitation.Status.PENDING:
        raise ServiceError("This invitation is no longer active.", code="invitation_inactive")
    if invitation.is_expired:
        invitation.status = Invitation.Status.EXPIRED
        invitation.save(update_fields=["status", "updated_at"])
        raise ServiceError("This invitation has expired. Ask for a new one.", code="invitation_expired")
    if invitation.email.lower() != user.email.lower():
        raise ServiceError(
            "This invitation was sent to a different email address.", code="invitation_email_mismatch", status_code=403
        )

    membership, created = OrganizationMembership.objects.get_or_create(
        organization=invitation.organization,
        user=user,
        defaults={"role": invitation.role, "invited_by": invitation.invited_by},
    )
    invitation.status = Invitation.Status.ACCEPTED
    invitation.accepted_at = timezone.now()
    invitation.accepted_by = user
    invitation.save(update_fields=["status", "accepted_at", "accepted_by", "updated_at"])

    # Accepting an invite proves the user controls the address.
    fields = ["last_active_organization", "updated_at"]
    user.last_active_organization = invitation.organization
    if user.email_verified_at is None:
        user.email_verified_at = timezone.now()
        fields.append("email_verified_at")
    user.save(update_fields=fields)

    audit.record(
        "invitation.accepted", request=request, actor=user, organization=invitation.organization, target=invitation
    )
    return membership
