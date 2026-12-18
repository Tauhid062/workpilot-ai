from django.conf import settings
from django.db import models

from apps.core.models import TimeStampedModel

from . import crypto


class Integration(TimeStampedModel):
    """One connected service per workspace. Tokens are stored encrypted and are
    never serialized to the frontend."""

    class Provider(models.TextChoices):
        GITHUB = "github", "GitHub"

    class Status(models.TextChoices):
        CONNECTED = "connected", "Connected"
        ERROR = "error", "Needs attention"

    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE, related_name="integrations")
    provider = models.CharField(max_length=20, choices=Provider.choices)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.CONNECTED)
    account_login = models.CharField(max_length=120, blank=True)
    account_id = models.CharField(max_length=60, blank=True)
    scopes = models.CharField(max_length=300, blank=True)
    access_token_encrypted = models.TextField(blank=True)
    webhook_secret_encrypted = models.TextField(blank=True)
    connected_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    last_error = models.CharField(max_length=300, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["organization", "provider"], name="unique_integration_provider")]

    def __str__(self):
        return f"{self.get_provider_display()} for {self.organization_id}"

    @property
    def access_token(self):
        return crypto.decrypt(self.access_token_encrypted)

    @access_token.setter
    def access_token(self, value):
        self.access_token_encrypted = crypto.encrypt(value)

    @property
    def webhook_secret(self):
        return crypto.decrypt(self.webhook_secret_encrypted)

    @webhook_secret.setter
    def webhook_secret(self, value):
        self.webhook_secret_encrypted = crypto.encrypt(value)


class GitHubRepository(TimeStampedModel):
    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE, related_name="github_repositories")
    integration = models.ForeignKey(Integration, on_delete=models.CASCADE, related_name="repositories")
    github_id = models.BigIntegerField()
    full_name = models.CharField(max_length=200)
    html_url = models.URLField(max_length=300)
    is_private = models.BooleanField(default=False)
    default_branch = models.CharField(max_length=120, blank=True)
    project = models.ForeignKey("projects.Project", null=True, blank=True, on_delete=models.SET_NULL,
                                related_name="github_repositories")
    webhook_id = models.BigIntegerField(null=True, blank=True)
    last_synced_at = models.DateTimeField(null=True, blank=True)
    last_event_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("full_name",)
        constraints = [models.UniqueConstraint(fields=["organization", "github_id"], name="unique_org_github_repo")]
        indexes = [models.Index(fields=["github_id"])]

    def __str__(self):
        return self.full_name


class GitHubActivity(TimeStampedModel):
    class Kind(models.TextChoices):
        COMMIT = "commit", "Commit"
        PULL_REQUEST = "pull_request", "Pull request"
        ISSUE = "issue", "Issue"

    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE, related_name="+")
    repository = models.ForeignKey(GitHubRepository, on_delete=models.CASCADE, related_name="activity")
    kind = models.CharField(max_length=14, choices=Kind.choices)
    external_id = models.CharField(max_length=80, help_text="Commit SHA, or the PR or issue number.")
    number = models.PositiveIntegerField(null=True, blank=True)
    title = models.CharField(max_length=300)
    url = models.URLField(max_length=400)
    author = models.CharField(max_length=120, blank=True)
    state = models.CharField(max_length=20, blank=True, help_text="open, closed or merged; empty for commits.")
    occurred_at = models.DateTimeField()
    tasks = models.ManyToManyField("projects.Task", blank=True, related_name="github_activity")

    class Meta:
        ordering = ("-occurred_at",)
        constraints = [models.UniqueConstraint(fields=["repository", "kind", "external_id"], name="unique_github_activity")]
        indexes = [models.Index(fields=["organization", "-occurred_at"])]

    def __str__(self):
        return self.title


class CalendarFeed(TimeStampedModel):
    """A private calendar subscription URL for one person in one workspace.
    Only a hash of the token is stored; the URL is shown once when created."""

    membership = models.OneToOneField("organizations.OrganizationMembership", on_delete=models.CASCADE,
                                      related_name="calendar_feed")
    token_hash = models.CharField(max_length=64, unique=True)
    last_fetched_at = models.DateTimeField(null=True, blank=True)


class EmailDelivery(TimeStampedModel):
    """Log of emails sent from approved drafts."""

    class Status(models.TextChoices):
        SENT = "sent", "Sent"
        FAILED = "failed", "Failed"

    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE, related_name="email_deliveries")
    draft = models.ForeignKey("ai_assistant.CommunicationDraft", null=True, on_delete=models.SET_NULL, related_name="deliveries")
    recipients = models.JSONField(default=list)
    subject = models.CharField(max_length=200)
    status = models.CharField(max_length=8, choices=Status.choices)
    error = models.CharField(max_length=300, blank=True)
    backend = models.CharField(max_length=40, blank=True)
    sent_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ("-created_at",)


class StripeCheckout(TimeStampedModel):
    """A Stripe Checkout Session for an invoice. The payment is recorded only
    when Stripe's signed webhook says the session was paid."""

    class Status(models.TextChoices):
        OPEN = "open", "Open"
        PAID = "paid", "Paid"
        EXPIRED = "expired", "Expired"

    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE, related_name="+")
    invoice = models.ForeignKey("finance.Invoice", on_delete=models.CASCADE, related_name="checkouts")
    session_id = models.CharField(max_length=200, unique=True)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.CharField(max_length=3)
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.OPEN)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    payment = models.OneToOneField("finance.Payment", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
