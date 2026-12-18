from decimal import Decimal

from rest_framework import serializers

from apps.ai_assistant.models import ProjectRequirement
from apps.clients.models import Client
from apps.projects.models import Project
from apps.projects.serializers import ClientMiniSerializer, ScopedSerializerMixin, UserMiniSerializer

from .models import Invoice, InvoiceItem, Payment, Proposal

MONEY = {"max_digits": 14, "decimal_places": 2}


class InvoiceProjectRef(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    key = serializers.CharField()


class InvoiceItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = InvoiceItem
        fields = ("id", "description", "quantity", "unit_price", "amount")
        read_only_fields = ("id", "amount")


class ItemInput(serializers.Serializer):
    description = serializers.CharField(max_length=300)
    quantity = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=Decimal("0.01"))
    unit_price = serializers.DecimalField(**MONEY, min_value=Decimal("0"))


class PaymentSerializer(serializers.ModelSerializer):
    recorded_by = UserMiniSerializer(read_only=True)
    method_label = serializers.CharField(source="get_method_display", read_only=True)

    class Meta:
        model = Payment
        fields = ("id", "amount", "method", "method_label", "reference", "paid_at", "note", "is_simulated", "recorded_by", "created_at")


class PaymentInput(serializers.Serializer):
    amount = serializers.DecimalField(**MONEY, min_value=Decimal("0.01"))
    method = serializers.ChoiceField(choices=[c for c in Payment.Method.choices if c[0] != "simulated"])
    paid_at = serializers.DateTimeField(required=False)
    reference = serializers.CharField(max_length=120, required=False, allow_blank=True, default="")
    note = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")


class SimulatedPaymentInput(serializers.Serializer):
    amount = serializers.DecimalField(**MONEY, min_value=Decimal("0.01"), required=False)


class InvoiceSerializer(serializers.ModelSerializer):
    client = ClientMiniSerializer(read_only=True)
    project = InvoiceProjectRef(read_only=True, allow_null=True)
    proposal_number = serializers.CharField(source="proposal.number", read_only=True, default=None)
    has_simulated_payments = serializers.BooleanField(read_only=True, default=False)

    class Meta:
        model = Invoice
        fields = (
            "id", "number", "client", "project", "proposal", "proposal_number", "issue_date", "due_date", "currency",
            "status", "discount_type", "discount_value", "tax_rate", "subtotal", "discount_total", "tax_total", "total",
            "amount_paid", "balance_due", "sent_at", "paid_at", "has_simulated_payments", "created_at", "updated_at",
        )


class InvoiceDetailSerializer(InvoiceSerializer):
    items = InvoiceItemSerializer(many=True, read_only=True)
    payments = PaymentSerializer(many=True, read_only=True)

    class Meta(InvoiceSerializer.Meta):
        fields = InvoiceSerializer.Meta.fields + ("notes", "terms", "items", "payments")


class InvoiceWriteSerializer(ScopedSerializerMixin, serializers.ModelSerializer):
    client = serializers.PrimaryKeyRelatedField(queryset=Client.objects.all())
    project = serializers.PrimaryKeyRelatedField(queryset=Project.objects.all(), allow_null=True, required=False)
    items = ItemInput(many=True, required=False, max_length=100)
    currency = serializers.RegexField(r"^[A-Z]{3}$", required=False)
    issue_date = serializers.DateField(required=False)
    due_date = serializers.DateField(required=False)

    class Meta:
        model = Invoice
        fields = ("client", "project", "issue_date", "due_date", "currency", "discount_type", "discount_value",
                  "tax_rate", "notes", "terms", "items")

    def validate(self, attrs):
        if self.instance is None and not attrs.get("items"):
            raise serializers.ValidationError({"items": "Add at least one line item."})
        return attrs


class ProposalSerializer(serializers.ModelSerializer):
    client = ClientMiniSerializer(read_only=True)
    project = InvoiceProjectRef(read_only=True, allow_null=True)
    decided_by = UserMiniSerializer(read_only=True, allow_null=True)
    requirement_title = serializers.CharField(source="requirement.title", read_only=True, default=None)

    class Meta:
        model = Proposal
        fields = (
            "id", "number", "client", "project", "requirement", "requirement_title", "title", "summary", "scope",
            "deliverables", "timeline", "pricing", "currency", "total", "terms", "valid_until", "status", "sent_at",
            "decided_at", "decided_by", "client_note", "ai_generated", "provider", "model_name", "is_demo",
            "created_at", "updated_at",
        )


class DeliverableInput(serializers.Serializer):
    title = serializers.CharField(max_length=200)
    description = serializers.CharField(max_length=2000, allow_blank=True)


class TimelineInput(serializers.Serializer):
    phase = serializers.CharField(max_length=200)
    duration_weeks = serializers.FloatField(min_value=0, max_value=520)
    description = serializers.CharField(max_length=2000, allow_blank=True)


class ProposalWriteSerializer(ScopedSerializerMixin, serializers.ModelSerializer):
    client = serializers.PrimaryKeyRelatedField(queryset=Client.objects.all())
    project = serializers.PrimaryKeyRelatedField(queryset=Project.objects.all(), allow_null=True, required=False)
    requirement = serializers.PrimaryKeyRelatedField(queryset=ProjectRequirement.objects.all(), allow_null=True, required=False)
    deliverables = DeliverableInput(many=True, required=False, max_length=30)
    timeline = TimelineInput(many=True, required=False, max_length=20)
    pricing = ItemInput(many=True, required=False, max_length=50)
    currency = serializers.RegexField(r"^[A-Z]{3}$", required=False)

    class Meta:
        model = Proposal
        fields = ("client", "project", "requirement", "title", "summary", "scope", "deliverables", "timeline", "pricing",
                  "currency", "terms", "valid_until")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        m = self.context.get("membership")
        if m is not None:
            self.fields["requirement"].queryset = ProjectRequirement.objects.filter(organization_id=m.organization_id)


class ProposalGenerateSerializer(ScopedSerializerMixin, serializers.Serializer):
    client = serializers.PrimaryKeyRelatedField(queryset=Client.objects.all())
    project = serializers.PrimaryKeyRelatedField(queryset=Project.objects.all(), allow_null=True, required=False)
    requirement = serializers.PrimaryKeyRelatedField(queryset=ProjectRequirement.objects.all(), allow_null=True, required=False)
    brief = serializers.CharField(required=False, allow_blank=True, default="", max_length=8000)
    budget = serializers.DecimalField(**MONEY, required=False, allow_null=True, min_value=Decimal("0"))
    currency = serializers.RegexField(r"^[A-Z]{3}$", required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        m = self.context.get("membership")
        if m is not None:
            self.fields["requirement"].queryset = ProjectRequirement.objects.filter(organization_id=m.organization_id)


class ProposalDecisionSerializer(serializers.Serializer):
    accept = serializers.BooleanField()
    note = serializers.CharField(max_length=2000, required=False, allow_blank=True, default="")
