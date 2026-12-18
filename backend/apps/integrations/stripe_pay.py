"""Stripe Checkout for invoices (PAYMENTS_MODE=stripe).

Clients pay on Stripe's hosted page, so card details never touch this server.
A payment is recorded only from Stripe's signed `checkout.session.completed`
webhook, never from the browser coming back to the success URL.
"""
import hashlib
import hmac
import json
import logging
import time
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.db import transaction

from apps.core import audit
from apps.core.exceptions import ServiceError
from apps.finance import services as finance
from apps.finance.models import Invoice, Payment
from apps.notifications.models import Notification
from apps.notifications.services import notify
from apps.organizations.models import OrganizationMembership
from apps.projects import access

from . import http
from .models import StripeCheckout

log = logging.getLogger(__name__)
TOLERANCE = 300
ZERO_DECIMAL = {"BIF", "CLP", "DJF", "GNF", "JPY", "KMF", "KRW", "MGA", "PYG", "RWF", "UGX", "VND", "VUV", "XAF", "XOF", "XPF"}
PAYABLE = (Invoice.Status.SENT, Invoice.Status.PARTIALLY_PAID, Invoice.Status.OVERDUE)


def to_minor(amount: Decimal, currency: str) -> int:
    factor = 1 if currency.upper() in ZERO_DECIMAL else 100
    return int((Decimal(amount) * factor).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def from_minor(value: int, currency: str) -> Decimal:
    factor = 1 if currency.upper() in ZERO_DECIMAL else 100
    return (Decimal(value) / factor).quantize(Decimal("0.01"))


def _invoice_path(inv, *, client):
    return f"/app/portal/invoices/{inv.pk}" if client else f"/app/invoices/{inv.pk}"


def create_checkout(inv, *, membership, request=None):
    if finance.payments_mode() != "stripe":
        raise ServiceError("Card payment isn't set up for this workspace.", code="payments_off", status_code=400)
    if inv.status not in PAYABLE or inv.balance_due <= 0:
        raise ServiceError("This invoice has nothing left to pay.", code="not_payable")
    path = _invoice_path(inv, client=access.is_client(membership))
    form = {
        "mode": "payment",
        "client_reference_id": str(inv.pk),
        "success_url": f"{settings.FRONTEND_URL}{path}?checkout=done",
        "cancel_url": f"{settings.FRONTEND_URL}{path}?checkout=cancelled",
        "line_items[0][quantity]": "1",
        "line_items[0][price_data][currency]": inv.currency.lower(),
        "line_items[0][price_data][unit_amount]": str(to_minor(inv.balance_due, inv.currency)),
        "line_items[0][price_data][product_data][name]": f"Invoice {inv.number}",
        "metadata[invoice_id]": str(inv.pk),
        "metadata[organization_id]": str(inv.organization_id),
    }
    if inv.client.email:
        form["customer_email"] = inv.client.email
    try:
        body, _ = http.request("POST", f"{settings.STRIPE_API_BASE}/v1/checkout/sessions", form=form,
                               headers={"Authorization": f"Bearer {settings.STRIPE_SECRET_KEY}"})
    except http.ProviderError as exc:
        raise ServiceError(f"Stripe couldn't start the checkout: {exc}", code="stripe_error", status_code=502) from exc
    checkout = StripeCheckout.objects.create(organization_id=inv.organization_id, invoice=inv, session_id=body["id"],
                                             amount=inv.balance_due, currency=inv.currency, created_by=membership.user)
    audit.record("payment.checkout_started", request=request, organization=membership.organization, target=inv,
                 amount=str(inv.balance_due))
    return checkout, body["url"]


def verify_signature(body: bytes, header: str, secret: str, now=None) -> bool:
    parts = {}
    for item in (header or "").split(","):
        k, _, v = item.partition("=")
        parts.setdefault(k.strip(), []).append(v.strip())
    try:
        ts = int(parts.get("t", ["0"])[0])
    except ValueError:
        return False
    if abs((now or time.time()) - ts) > TOLERANCE:
        return False
    expected = hmac.new(secret.encode(), f"{ts}.".encode() + body, hashlib.sha256).hexdigest()
    return any(hmac.compare_digest(expected, sig) for sig in parts.get("v1", []))


def _recorder(checkout):
    qs = OrganizationMembership.objects.select_related("organization", "role", "user").filter(
        organization_id=checkout.organization_id, status=OrganizationMembership.Status.ACTIVE)
    return qs.filter(user_id=checkout.created_by_id).first() or qs.filter(role__key="owner").first()


def handle_webhook(body: bytes, header: str):
    if not settings.STRIPE_WEBHOOK_SECRET or not verify_signature(body, header, settings.STRIPE_WEBHOOK_SECRET):
        return 400, "Bad signature."
    try:
        event = json.loads(body)
    except ValueError:
        return 400, "Not JSON."
    kind = event.get("type", "")
    session = (event.get("data") or {}).get("object") or {}
    if kind in ("checkout.session.completed", "checkout.session.async_payment_succeeded"):
        if session.get("payment_status") != "paid":
            return 200, "Waiting for the payment to clear."
        return _paid(session)
    if kind in ("checkout.session.expired", "checkout.session.async_payment_failed"):
        StripeCheckout.objects.filter(session_id=session.get("id"), status=StripeCheckout.Status.OPEN).update(
            status=StripeCheckout.Status.EXPIRED)
    return 200, "ignored"


@transaction.atomic
def _paid(session):
    checkout = (StripeCheckout.objects.select_for_update().select_related("invoice__client")
                .filter(session_id=session.get("id")).first())
    if checkout is None:
        return 200, "Unknown session."
    if checkout.status == StripeCheckout.Status.PAID:
        return 200, "Already recorded."
    inv = checkout.invoice
    currency = (session.get("currency") or checkout.currency).upper()
    if currency != inv.currency.upper():
        log.error("stripe session %s paid in %s for a %s invoice", checkout.session_id, currency, inv.currency)
        return 200, "Currency mismatch; left for a person to check."
    paid = from_minor(int(session.get("amount_total") or 0), currency)
    membership = _recorder(checkout)
    inv.refresh_from_db()
    amount = min(paid, inv.balance_due)
    pay = None
    if amount > 0:
        pay = finance.record_payment(inv, membership=membership, amount=amount, method=Payment.Method.CARD,
                                     reference=str(session.get("payment_intent") or checkout.session_id)[:120],
                                     note="Paid by card through Stripe Checkout.")
    if paid > amount:
        notify(organization_id=inv.organization_id, users=finance._finance_team(inv.organization_id),
               kind=Notification.Kind.PAYMENT, title=f"Card payment on {inv.number} was more than the balance",
               body=f"Stripe took {currency} {paid}; {currency} {amount} was applied. Refund the rest in Stripe.",
               link=f"/app/invoices/{inv.pk}")
    checkout.status, checkout.payment = StripeCheckout.Status.PAID, pay
    checkout.save(update_fields=["status", "payment", "updated_at"])
    return 200, "recorded"
