from decimal import Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from apps.core.models import SoftDeleteModel, TimeStampedModel

MONEY = {"max_digits": 14, "decimal_places": 2}


class NumberSequence(models.Model):
    """Gap-free yearly numbers per workspace, like INV-2026-0007."""

    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE, related_name="+")
    kind = models.CharField(max_length=10)
    year = models.PositiveIntegerField()
    last = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["organization", "kind", "year"], name="unique_sequence")]


class Proposal(SoftDeleteModel):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        SENT = "sent", "Sent"
        ACCEPTED = "accepted", "Accepted"
        DECLINED = "declined", "Declined"
        EXPIRED = "expired", "Expired"
        WITHDRAWN = "withdrawn", "Withdrawn"

    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE, related_name="proposals")
    client = models.ForeignKey("clients.Client", on_delete=models.PROTECT, related_name="proposals")
    project = models.ForeignKey("projects.Project", null=True, blank=True, on_delete=models.SET_NULL, related_name="proposals")
    requirement = models.ForeignKey(
        "ai_assistant.ProjectRequirement", null=True, blank=True, on_delete=models.SET_NULL, related_name="proposals"
    )
    number = models.CharField(max_length=20)
    title = models.CharField(max_length=200)
    summary = models.TextField(blank=True)
    scope = models.TextField(blank=True)
    deliverables = models.JSONField(default=list, blank=True)  # [{title, description}]
    timeline = models.JSONField(default=list, blank=True)  # [{phase, duration_weeks, description}]
    pricing = models.JSONField(default=list, blank=True)  # [{description, quantity, unit_price, amount}]
    currency = models.CharField(max_length=3, default="USD")
    total = models.DecimalField(**MONEY, default=Decimal("0.00"))
    terms = models.TextField(blank=True)
    valid_until = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)
    sent_at = models.DateTimeField(null=True, blank=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    client_note = models.TextField(blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    ai_generated = models.BooleanField(default=False)
    provider = models.CharField(max_length=20, blank=True)
    model_name = models.CharField(max_length=60, blank=True)
    is_demo = models.BooleanField(default=False)

    class Meta:
        ordering = ("-created_at",)
        constraints = [models.UniqueConstraint(fields=["organization", "number"], name="unique_proposal_number")]
        indexes = [models.Index(fields=["organization", "status"])]

    def __str__(self):
        return f"{self.number} {self.title}"


class Invoice(SoftDeleteModel):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        SENT = "sent", "Sent"
        PARTIALLY_PAID = "partially_paid", "Partially paid"
        PAID = "paid", "Paid"
        OVERDUE = "overdue", "Overdue"
        CANCELLED = "cancelled", "Cancelled"

    class DiscountType(models.TextChoices):
        PERCENT = "percent", "Percent"
        AMOUNT = "amount", "Fixed amount"

    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE, related_name="invoices")
    client = models.ForeignKey("clients.Client", on_delete=models.PROTECT, related_name="invoices")
    project = models.ForeignKey("projects.Project", null=True, blank=True, on_delete=models.SET_NULL, related_name="invoices")
    proposal = models.ForeignKey(Proposal, null=True, blank=True, on_delete=models.SET_NULL, related_name="invoices")
    number = models.CharField(max_length=20)
    issue_date = models.DateField()
    due_date = models.DateField()
    currency = models.CharField(max_length=3, default="USD")
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.DRAFT)
    discount_type = models.CharField(max_length=8, choices=DiscountType.choices, default=DiscountType.PERCENT)
    discount_value = models.DecimalField(**MONEY, default=Decimal("0.00"), validators=[MinValueValidator(0)])
    tax_rate = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("0.00"),
                                   validators=[MinValueValidator(0), MaxValueValidator(100)])
    subtotal = models.DecimalField(**MONEY, default=Decimal("0.00"))
    discount_total = models.DecimalField(**MONEY, default=Decimal("0.00"))
    tax_total = models.DecimalField(**MONEY, default=Decimal("0.00"))
    total = models.DecimalField(**MONEY, default=Decimal("0.00"))
    amount_paid = models.DecimalField(**MONEY, default=Decimal("0.00"))
    balance_due = models.DecimalField(**MONEY, default=Decimal("0.00"))
    notes = models.TextField(blank=True)
    terms = models.TextField(blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ("-issue_date", "-created_at")
        constraints = [models.UniqueConstraint(fields=["organization", "number"], name="unique_invoice_number")]
        indexes = [models.Index(fields=["organization", "status"]), models.Index(fields=["organization", "due_date"])]

    def __str__(self):
        return self.number


class InvoiceItem(TimeStampedModel):
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name="items")
    position = models.PositiveIntegerField(default=0)
    description = models.CharField(max_length=300)
    quantity = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))])
    unit_price = models.DecimalField(**MONEY, validators=[MinValueValidator(0)])
    amount = models.DecimalField(**MONEY, default=Decimal("0.00"))

    class Meta:
        ordering = ("position", "created_at")


class Payment(TimeStampedModel):
    """A payment against an invoice. No card or bank details are ever stored;
    `reference` is a free-text note such as a transfer reference."""

    class Method(models.TextChoices):
        BANK_TRANSFER = "bank_transfer", "Bank transfer"
        CASH = "cash", "Cash"
        CHEQUE = "cheque", "Cheque"
        MOBILE = "mobile", "Mobile money"
        CARD = "card", "Card (Stripe)"
        OTHER = "other", "Other"
        SIMULATED = "simulated", "Simulated (test mode)"

    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE, related_name="payments")
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name="payments")
    amount = models.DecimalField(**MONEY, validators=[MinValueValidator(Decimal("0.01"))])
    method = models.CharField(max_length=16, choices=Method.choices, default=Method.BANK_TRANSFER)
    reference = models.CharField(max_length=120, blank=True)
    paid_at = models.DateTimeField()
    note = models.CharField(max_length=300, blank=True)
    is_simulated = models.BooleanField(default=False)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ("-paid_at",)
        indexes = [models.Index(fields=["organization", "paid_at"])]
