from django.conf import settings
from django.db import models

from apps.core.models import TimeStampedModel


class Subscription(TimeStampedModel):
    """The billing period for a workspace. The plan itself is Organization.plan.

    No card or bank detail is ever stored here or anywhere else."""

    organization = models.OneToOneField("organizations.Organization", on_delete=models.CASCADE, related_name="subscription")
    current_period_start = models.DateField()
    current_period_end = models.DateField()
    is_simulated = models.BooleanField(default=True, help_text="True while no real payment provider is connected.")

    def __str__(self):
        return f"{self.organization_id} until {self.current_period_end}"


class BillingRecord(TimeStampedModel):
    """One line of billing history. Simulated lines are labelled and moved no money."""

    class Kind(models.TextChoices):
        PLAN_CHANGE = "plan_change", "Plan change"
        CHARGE = "charge", "Charge"
        ADMIN_CHANGE = "admin_change", "Changed by an administrator"

    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE, related_name="billing_records")
    kind = models.CharField(max_length=16, choices=Kind.choices)
    from_plan = models.CharField(max_length=20, blank=True)
    plan = models.CharField(max_length=20)
    amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    currency = models.CharField(max_length=3, default="USD")
    period_start = models.DateField(null=True, blank=True)
    period_end = models.DateField(null=True, blank=True)
    description = models.CharField(max_length=300)
    is_simulated = models.BooleanField(default=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ("-created_at",)
