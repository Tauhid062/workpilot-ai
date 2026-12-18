from django.db.models import Exists, OuterRef
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.projects.views import OrgScopedMixin

from . import pdf, services
from . import serializers as s
from .models import Payment


def _pdf_response(data, filename):
    resp = HttpResponse(data, content_type="application/pdf")
    resp["Content-Disposition"] = f'attachment; filename="{filename}"'
    return resp


class InvoiceViewSet(OrgScopedMixin, viewsets.ModelViewSet):
    """Invoices. The team with invoices.manage creates and sends them; clients
    see their own sent invoices in the portal and can use the test checkout
    when PAYMENTS_MODE is 'simulated'."""

    permission_map = {
        "list": "invoices.view", "retrieve": "invoices.view", "pdf": "invoices.view", "summary": "invoices.view",
        "create": "invoices.manage", "partial_update": "invoices.manage", "destroy": "invoices.manage",
        "send": "invoices.manage", "cancel": "invoices.manage", "payments": "invoices.manage",
        "delete_payment": "invoices.manage", "simulate_payment": "invoices.view",
    }
    http_method_names = ["get", "post", "patch", "delete"]
    search_fields = ["number", "client__name", "notes"]
    ordering_fields = ["issue_date", "due_date", "total", "balance_due", "number", "created_at"]
    filterset_fields = ["status", "client", "project"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return services.Invoice.objects.none()
        sim = Payment.objects.filter(invoice=OuterRef("pk"), is_simulated=True)
        return (
            services.visible_invoices(self.membership)
            .select_related("client", "project", "proposal", "organization")
            .annotate(has_simulated_payments=Exists(sim))
        )

    def get_serializer_class(self):
        if self.action in ("create", "partial_update"):
            return s.InvoiceWriteSerializer
        return s.InvoiceDetailSerializer if self.action == "retrieve" else s.InvoiceSerializer

    def _detail(self, inv, code=status.HTTP_200_OK):
        inv = self.get_queryset().prefetch_related("items", "payments__recorded_by").get(pk=inv.pk)
        return Response(s.InvoiceDetailSerializer(inv, context=self.get_serializer_context()).data, status=code)

    def retrieve(self, request, *args, **kwargs):
        return self._detail(self.get_object())

    def create(self, request, *args, **kwargs):
        ser = self.get_serializer(data=request.data)
        ser.is_valid(raise_exception=True)
        inv = services.create_invoice(membership=self.membership, request=request, **ser.validated_data)
        return self._detail(inv, status.HTTP_201_CREATED)

    def partial_update(self, request, *args, **kwargs):
        inv = self.get_object()
        ser = self.get_serializer(inv, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        services.update_invoice(inv, membership=self.membership, request=request, **ser.validated_data)
        return self._detail(inv)

    def perform_destroy(self, instance):
        services.delete_invoice(instance, membership=self.membership, request=self.request)

    @extend_schema(request=None, responses=s.InvoiceDetailSerializer)
    @action(detail=True, methods=["post"])
    def send(self, request, pk=None, org_pk=None):
        inv = services.send_invoice(self.get_object(), membership=self.membership, request=request)
        return self._detail(inv)

    @extend_schema(request=None, responses=s.InvoiceDetailSerializer)
    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None, org_pk=None):
        inv = services.cancel_invoice(self.get_object(), membership=self.membership, request=request)
        return self._detail(inv)

    @extend_schema(request=s.PaymentInput, responses=s.InvoiceDetailSerializer)
    @action(detail=True, methods=["post"])
    def payments(self, request, pk=None, org_pk=None):
        inv = self.get_object()
        ser = s.PaymentInput(data=request.data)
        ser.is_valid(raise_exception=True)
        services.record_payment(inv, membership=self.membership, request=request, **ser.validated_data)
        return self._detail(inv, status.HTTP_201_CREATED)

    @extend_schema(request=None, responses=s.InvoiceDetailSerializer)
    @action(detail=True, methods=["delete"], url_path=r"payments/(?P<payment_pk>[0-9a-f-]+)")
    def delete_payment(self, request, pk=None, org_pk=None, payment_pk=None):
        inv = self.get_object()
        pay = get_object_or_404(Payment, pk=payment_pk, invoice=inv)
        services.delete_payment(pay, membership=self.membership, request=request)
        return self._detail(inv)

    @extend_schema(request=s.SimulatedPaymentInput, responses=s.InvoiceDetailSerializer)
    @action(detail=True, methods=["post"], url_path="simulate-payment")
    def simulate_payment(self, request, pk=None, org_pk=None):
        inv = self.get_object()
        ser = s.SimulatedPaymentInput(data=request.data)
        ser.is_valid(raise_exception=True)
        services.simulate_payment(inv, membership=self.membership, amount=ser.validated_data.get("amount"), request=request)
        return self._detail(inv, status.HTTP_201_CREATED)

    @extend_schema(responses={(200, "application/pdf"): bytes})
    @action(detail=True, methods=["get"])
    def pdf(self, request, pk=None, org_pk=None):
        inv = self.get_queryset().prefetch_related("items", "payments").get(pk=self.get_object().pk)
        return _pdf_response(pdf.invoice_pdf(inv), f"{inv.number}.pdf")

    @extend_schema(responses=s.SimulatedPaymentInput)
    @action(detail=False, methods=["get"])
    def summary(self, request, org_pk=None):
        from django.db.models import Count, Sum

        qs = self.filter_queryset(self.get_queryset()).exclude(status__in=["draft", "cancelled"])
        by_cur = {}
        for row in qs.values("currency").annotate(n=Count("id"), total=Sum("total"), paid=Sum("amount_paid"), due=Sum("balance_due")):
            by_cur[row["currency"]] = {"count": row["n"], "total": str(row["total"]), "paid": str(row["paid"]), "due": str(row["due"])}
        overdue = qs.filter(status="overdue")
        return Response({
            "by_currency": by_cur,
            "overdue_count": overdue.count(),
            "payments_mode": services.payments_mode(),
        })


class ProposalViewSet(OrgScopedMixin, viewsets.ModelViewSet):
    permission_map = {
        "list": "proposals.view", "retrieve": "proposals.view", "pdf": "proposals.view", "decide": "proposals.view",
        "create": "proposals.manage", "partial_update": "proposals.manage", "destroy": "proposals.manage",
        "send": "proposals.manage", "withdraw": "proposals.manage", "generate": "proposals.manage",
        "create_invoice": "invoices.manage",
    }
    http_method_names = ["get", "post", "patch", "delete"]
    search_fields = ["number", "title", "client__name"]
    ordering_fields = ["created_at", "total", "valid_until", "number"]
    filterset_fields = ["status", "client", "project"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return services.Proposal.objects.none()
        return services.visible_proposals(self.membership).select_related(
            "client", "project", "decided_by", "requirement", "organization"
        )

    def get_serializer_class(self):
        if self.action in ("create", "partial_update"):
            return s.ProposalWriteSerializer
        return s.ProposalSerializer

    def _out(self, p, code=status.HTTP_200_OK):
        p = self.get_queryset().get(pk=p.pk)
        return Response(s.ProposalSerializer(p, context=self.get_serializer_context()).data, status=code)

    def create(self, request, *args, **kwargs):
        ser = self.get_serializer(data=request.data)
        ser.is_valid(raise_exception=True)
        return self._out(services.create_proposal(membership=self.membership, request=request, **ser.validated_data),
                         status.HTTP_201_CREATED)

    def partial_update(self, request, *args, **kwargs):
        p = self.get_object()
        ser = self.get_serializer(p, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        return self._out(services.update_proposal(p, membership=self.membership, request=request, **ser.validated_data))

    def perform_destroy(self, instance):
        if instance.status != services.PS.DRAFT:
            raise services.ServiceError("Only drafts can be deleted. Withdraw a sent proposal instead.", code="not_draft")
        instance.soft_delete()

    @extend_schema(request=s.ProposalGenerateSerializer, responses=s.ProposalSerializer)
    @action(detail=False, methods=["post"])
    def generate(self, request, org_pk=None):
        ser = s.ProposalGenerateSerializer(data=request.data, context=self.get_serializer_context())
        ser.is_valid(raise_exception=True)
        return self._out(services.generate_proposal(membership=self.membership, request=request, **ser.validated_data),
                         status.HTTP_201_CREATED)

    @extend_schema(request=None, responses=s.ProposalSerializer)
    @action(detail=True, methods=["post"])
    def send(self, request, pk=None, org_pk=None):
        return self._out(services.send_proposal(self.get_object(), membership=self.membership, request=request))

    @extend_schema(request=None, responses=s.ProposalSerializer)
    @action(detail=True, methods=["post"])
    def withdraw(self, request, pk=None, org_pk=None):
        return self._out(services.withdraw_proposal(self.get_object(), membership=self.membership, request=request))

    @extend_schema(request=s.ProposalDecisionSerializer, responses=s.ProposalSerializer)
    @action(detail=True, methods=["post"])
    def decide(self, request, pk=None, org_pk=None):
        ser = s.ProposalDecisionSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        return self._out(services.decide_proposal(self.get_object(), membership=self.membership, request=request,
                                                  **ser.validated_data))

    @extend_schema(request=None, responses=s.InvoiceDetailSerializer)
    @action(detail=True, methods=["post"], url_path="create-invoice")
    def create_invoice(self, request, pk=None, org_pk=None):
        inv = services.invoice_from_proposal(self.get_object(), membership=self.membership, request=request)
        return Response({"id": str(inv.pk), "number": inv.number}, status=status.HTTP_201_CREATED)

    @extend_schema(responses={(200, "application/pdf"): bytes})
    @action(detail=True, methods=["get"])
    def pdf(self, request, pk=None, org_pk=None):
        p = self.get_object()
        return _pdf_response(pdf.proposal_pdf(p), f"{p.number}.pdf")
