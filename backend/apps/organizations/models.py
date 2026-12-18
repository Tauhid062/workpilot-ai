import hashlib
import secrets
from datetime import timedelta

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone

from apps.core.models import SoftDeleteModel, TimeStampedModel


class Organization(SoftDeleteModel):
    class Kind(models.TextChoices):
        COMPANY = "company", "Company"
        FREELANCER = "freelancer", "Freelancer workspace"

    class Plan(models.TextChoices):
        FREE = "free", "Free"
        FREELANCER = "freelancer", "Freelancer"
        PROFESSIONAL = "professional", "Professional"
        AGENCY = "agency", "Agency"
        ENTERPRISE = "enterprise", "Enterprise"

    name = models.CharField(max_length=120)
    slug = models.SlugField(max_length=140, unique=True)
    kind = models.CharField(max_length=20, choices=Kind.choices, default=Kind.COMPANY)
    plan = models.CharField(max_length=20, choices=Plan.choices, default=Plan.FREE)
    work_type = models.CharField(max_length=120, blank=True)
    team_size = models.CharField(max_length=10, blank=True)
    website = models.URLField(blank=True)
    logo_url = models.URLField(blank=True)
    timezone = models.CharField(max_length=64, default="UTC")
    currency = models.CharField(max_length=3, default="USD")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        ordering = ("name",)

    def __str__(self):
        return self.name


class Permission(models.Model):
    codename = models.CharField(max_length=60, unique=True)
    module = models.CharField(max_length=40)
    description = models.CharField(max_length=200)

    class Meta:
        ordering = ("module", "codename")

    def __str__(self):
        return self.codename


class Role(TimeStampedModel):
    """System roles have organization=NULL. Custom per-workspace roles can be
    added later without schema changes."""

    organization = models.ForeignKey(
        Organization, null=True, blank=True, on_delete=models.CASCADE, related_name="custom_roles"
    )
    key = models.CharField(max_length=40)
    name = models.CharField(max_length=80)
    description = models.CharField(max_length=255, blank=True)
    is_system = models.BooleanField(default=False)
    permissions = models.ManyToManyField(Permission, related_name="roles", blank=True)

    class Meta:
        ordering = ("name",)
        constraints = [
            models.UniqueConstraint(
                fields=["key"], condition=Q(organization__isnull=True), name="unique_system_role_key"
            ),
            models.UniqueConstraint(
                fields=["organization", "key"],
                condition=Q(organization__isnull=False),
                name="unique_org_role_key",
            ),
        ]

    def __str__(self):
        return self.name


class OrganizationMembership(TimeStampedModel):
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        SUSPENDED = "suspended", "Suspended"

    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="memberships")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="memberships")
    role = models.ForeignKey(Role, on_delete=models.PROTECT, related_name="memberships")
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.ACTIVE)
    title = models.CharField(max_length=120, blank=True)
    skills = models.JSONField(default=list, blank=True)
    weekly_capacity_hours = models.PositiveSmallIntegerField(default=40)
    invited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        ordering = ("created_at",)
        constraints = [
            models.UniqueConstraint(fields=["organization", "user"], name="unique_membership"),
        ]
        indexes = [models.Index(fields=["user", "status"])]

    def __str__(self):
        return f"{self.user} @ {self.organization} ({self.role.key})"

    @property
    def is_active(self):
        return self.status == self.Status.ACTIVE

    def permission_codenames(self) -> set[str]:
        if not hasattr(self, "_perm_cache"):
            self._perm_cache = set(self.role.permissions.values_list("codename", flat=True))
        return self._perm_cache

    def has_perm(self, codename: str) -> bool:
        return self.is_active and codename in self.permission_codenames()


def _hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


class Invitation(TimeStampedModel):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        ACCEPTED = "accepted", "Accepted"
        REVOKED = "revoked", "Revoked"
        EXPIRED = "expired", "Expired"

    DEFAULT_TTL = timedelta(days=7)

    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="invitations")
    email = models.EmailField()
    role = models.ForeignKey(Role, on_delete=models.PROTECT, related_name="+")
    token_hash = models.CharField(max_length=64, unique=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    message = models.CharField(max_length=500, blank=True)
    invited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="sent_invitations"
    )
    expires_at = models.DateTimeField()
    accepted_at = models.DateTimeField(null=True, blank=True)
    accepted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        ordering = ("-created_at",)
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "email"],
                condition=Q(status="pending"),
                name="unique_pending_invitation",
            ),
        ]
        indexes = [models.Index(fields=["email", "status"])]

    def __str__(self):
        return f"Invite {self.email} → {self.organization}"

    @staticmethod
    def generate_token() -> tuple[str, str]:
        raw = secrets.token_urlsafe(32)
        return raw, _hash_token(raw)

    @staticmethod
    def hash_token(raw: str) -> str:
        return _hash_token(raw)

    @property
    def is_expired(self) -> bool:
        return timezone.now() >= self.expires_at

    @property
    def is_usable(self) -> bool:
        return self.status == self.Status.PENDING and not self.is_expired
