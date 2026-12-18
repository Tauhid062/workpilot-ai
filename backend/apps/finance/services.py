"""Proposals, invoices and payments. Totals are always worked out here from the
line items; nothing the browser sends as a total is trusted."""
import json
from datetime import date, timedelta
from decimal import Decimal

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.ai_assistant import usage
from apps.ai_assistant.models import ProjectRequirement
from apps.core import audit
from apps.core.exceptions import ServiceError
from apps.notifications.models import Notification
from apps.notifications.services import members_with_perm, notify
from apps.projects import access
from apps.workflows import events

from . import money, prompts, schemas
from .models import Invoice, InvoiceItem, NumberSequence, Payment, Proposal

IS = Invoice.Status
PS = Proposal.Status
MAX_ITEMS = 100


# --- helpers ------------------------------------------------------------------------
def payments_mode():
    """'stripe' uses Stripe Checkout; 'simulated' lets people try the pay flow with no money
    moving; 'off' hides it.
    A real provider is never faked."""
    return getattr(settings, "PAYMENTS_MODE", "off")


def next_number(organization_id, kind, prefix, width):
    year = timezone.localdate().year
    seq, _ = NumberSequence.objects.select_for_update().get_or_create(organization_id=organization_id, kind=kind, year=year)
    seq.last += 1
    seq.save(update_fields=["last"])
    return f"{prefix}-{year}-{seq.last:0{width}d}"


def _client_ids(membership):
    return list(membership.user.client_accounts.filter(organization_id=membership.organization_id).values_list("pk", flat=True))


def _check_client(membership, client):
    if client.organization_id != membership.organization_id or client.deleted_at:
        raise ServiceError("Client not found.", code="not_found", status_code=404)


def _check_project(membership, project, client):
    if project is None:
        return
    if not access.visible_projects(membership).filter(pk=project.pk).exists():
        raise ServiceError("Project not found.", code="not_found", status_code=404)
    if project.client_id and client and project.client_id != client.pk:
        raise ServiceError("That project belongs to another client.", code="bad_project")


def _portal_users(client):
    return list(client.portal_users.values_list("pk", flat=True))


def _finance_team(org_id):
    return members_with_perm(org_id, "invoices.manage")


# --- invoices -----------------------------------------------------------------------
def visible_invoices(membership):
    qs = Invoice.objects.filter(organization_id=membership.organization_id)
    if not membership.has_perm("invoices.view"):
        return qs.none()
    if access.is_client(membership):
        return qs.filter(client_id__in=_client_ids(membership)).exclude(status=IS.DRAFT)
    return qs


def derive_status(inv, today=None):
    if inv.status in (IS.DRAFT, IS.CANCELLED):
        return inv.status
    today = today or timezone.localdate()
    if inv.total > 0 and inv.amount_paid >= inv.total:
        return IS.PAID
    if inv.due_date < today:
        return IS.OVERDUE
    if inv.amount_paid > 0:
        return IS.PARTIALLY_PAID
    return IS.SENT


def _apply_items(inv, items):
    if not items:
        raise ServiceError("Add at least one line item.", code="no_items")
    if len(items) > MAX_ITEMS:
        raise ServiceError(f"An invoice can have at most {MAX_ITEMS} lines.", code="too_many_items")
    inv.items.all().delete()
    rows = [
        InvoiceItem(invoice=inv, position=i, description=it["description"], quantity=it["quantity"],
                    unit_price=it["unit_price"], amount=money.line_amount(it["quantity"], it["unit_price"]))
        for i, it in enumerate(items)
    ]
    InvoiceItem.objects.bulk_create(rows)
    recalc(inv, items=[(r.quantity, r.unit_price) for r in rows])


def recalc(inv, items=None):
    if items is None:
        items = list(inv.items.values_list("quantity", "unit_price"))
    try:
        t = money.compute(items, discount_type=inv.discount_type, discount_value=inv.discount_value, tax_rate=inv.tax_rate)
    except ValueError as exc:
        raise ServiceError(str(exc), code="bad_amount") from exc
    inv.subtotal, inv.discount_total, inv.tax_total, inv.total = t.subtotal, t.discount_total, t.tax_total, t.total
    inv.balance_due = money.balance(inv.total, inv.amount_paid)
    if inv.amount_paid > inv.total and inv.status != IS.DRAFT:
        raise ServiceError("The new total is below what has already been paid.", code="below_paid")


@transaction.atomic
def create_invoice(*, membership, client, items, request=None, project=None, proposal=None, issue_date=None,
                   due_date=None, **fields):
    _check_client(membership, client)
    _check_project(membership, project, client)
    if proposal is not None and (proposal.organization_id != membership.organization_id or proposal.client_id != client.pk):
        raise ServiceError("That proposal belongs to another client.", code="bad_proposal")
    issue_date = issue_date or timezone.localdate()
    due_date = due_date or issue_date + timedelta(days=14)
    if due_date < issue_date:
        raise ServiceError("The due date can't be before the issue date.", code="bad_dates")
    inv = Invoice.objects.create(
        organization_id=membership.organization_id, client=client, project=project, proposal=proposal,
        number=next_number(membership.organization_id, "invoice", "INV", 4), issue_date=issue_date, due_date=due_date,
        currency=fields.pop("currency", None) or membership.organization.currency, created_by=membership.user, **fields,
    )
    _apply_items(inv, items)
    inv.save()
    audit.record("invoice.created", request=request, organization=membership.organization, target=inv, total=str(inv.total))
    events.emit("invoice.created", organization_id=inv.organization_id,
                objects={"invoice": inv, "client": client, "project": project}, actor=membership.user, key=f"invoice:{inv.pk}")
    return inv


def _editable(inv):
    if inv.status == IS.CANCELLED:
        raise ServiceError("A cancelled invoice can't be changed.", code="cancelled")
    if inv.status == IS.PAID:
        raise ServiceError("A paid invoice can't be changed.", code="paid")


@transaction.atomic
def update_invoice(inv, *, membership, request=None, items=None, **changes):
    _editable(inv)
    if inv.status != IS.DRAFT:
        locked = {"client", "currency"} & set(changes)
        if locked:
            raise ServiceError("Client and currency can only change while the invoice is a draft.", code="locked")
    if "client" in changes:
        _check_client(membership, changes["client"])
    if "project" in changes:
        _check_project(membership, changes["project"], changes.get("client", inv.client))
    for key, value in changes.items():
        setattr(inv, key, value)
    if inv.due_date < inv.issue_date:
        raise ServiceError("The due date can't be before the issue date.", code="bad_dates")
    if items is not None:
        _apply_items(inv, items)
    else:
        recalc(inv)
    inv.status = derive_status(inv)
    inv.save()
    audit.record("invoice.updated", request=request, organization=membership.organization, target=inv, fields=sorted(changes))
    return inv


@transaction.atomic
def send_invoice(inv, *, membership, request=None):
    if inv.status != IS.DRAFT:
        raise ServiceError("Only a draft invoice can be sent.", code="not_draft")
    if inv.total <= 0:
        raise ServiceError("The invoice total must be above zero.", code="zero_total")
    inv.status = IS.SENT
    inv.sent_at = timezone.now()
    inv.status = derive_status(inv)
    inv.save()
    audit.record("invoice.sent", request=request, organization=membership.organization, target=inv)
    notify(organization_id=inv.organization_id, users=_portal_users(inv.client), kind=Notification.Kind.INVOICE,
           title=f"New invoice {inv.number}", body=f"{inv.currency} {inv.total} due {inv.due_date:%d %b %Y}",
           link=f"/app/portal/invoices/{inv.pk}")
    if inv.client.email:
        from apps.accounts.tasks import send_email_task

        body = (
            f"Hello {inv.client.name},\n\n{membership.organization.name} has sent you invoice {inv.number} for "
            f"{inv.currency} {inv.total}, due on {inv.due_date:%d %B %Y}.\n\n"
            "You can view it in your client portal on WorkPilot AI.\n"
        )
        address = inv.client.email
        transaction.on_commit(lambda: send_email_task.delay(address, f"Invoice {inv.number} from {membership.organization.name}", body))
    return inv


@transaction.atomic
def cancel_invoice(inv, *, membership, request=None):
    if inv.status == IS.CANCELLED:
        return inv
    if inv.amount_paid > 0:
        raise ServiceError("An invoice with payments on it can't be cancelled.", code="has_payments")
    inv.status = IS.CANCELLED
    inv.cancelled_at = timezone.now()
    inv.balance_due = Decimal("0.00")
    inv.save()
    audit.record("invoice.cancelled", request=request, organization=membership.organization, target=inv)
    return inv


def delete_invoice(inv, *, membership, request=None):
    if inv.status != IS.DRAFT:
        raise ServiceError("Only drafts can be deleted. Cancel a sent invoice instead.", code="not_draft")
    inv.soft_delete()
    audit.record("invoice.deleted", request=request, organization=membership.organization, target=inv)


@transaction.atomic
def record_payment(inv, *, membership, amount, method, paid_at=None, reference="", note="", simulated=False, request=None):
    inv = Invoice.objects.select_for_update().get(pk=inv.pk)
    if inv.status in (IS.DRAFT, IS.CANCELLED):
        raise ServiceError("Payments can only be recorded on a sent invoice.", code="not_payable")
    amount = money.q(amount)
    if amount <= 0:
        raise ServiceError("The amount must be above zero.", code="bad_amount")
    if amount > inv.balance_due:
        raise ServiceError(f"That's more than the {inv.currency} {inv.balance_due} still due.", code="overpayment")
    if simulated and method != Payment.Method.SIMULATED:
        method = Payment.Method.SIMULATED
    if not simulated and method == Payment.Method.SIMULATED:
        raise ServiceError("Simulated payments come only from the test checkout.", code="bad_method")
    pay = Payment.objects.create(
        organization_id=inv.organization_id, invoice=inv, amount=amount, method=method, reference=reference[:120],
        note=note[:300], paid_at=paid_at or timezone.now(), is_simulated=simulated, recorded_by=membership.user,
    )
    inv.amount_paid = money.q(inv.amount_paid + amount)
    inv.balance_due = money.balance(inv.total, inv.amount_paid)
    inv.status = derive_status(inv)
    if inv.status == IS.PAID:
        inv.paid_at = pay.paid_at
    inv.save()
    label = "Simulated payment" if simulated else "Payment"
    audit.record("payment.simulated" if simulated else "payment.recorded", request=request,
                 organization=membership.organization, target=inv, amount=str(amount), method=method)
    notify(organization_id=inv.organization_id, users=[u for u in _finance_team(inv.organization_id) if u != membership.user_id],
           kind=Notification.Kind.PAYMENT, title=f"{label} on {inv.number}: {inv.currency} {amount}",
           body=f"{inv.client.name}. Balance now {inv.currency} {inv.balance_due}.", link=f"/app/invoices/{inv.pk}")
    if not access.is_client(membership):
        notify(organization_id=inv.organization_id, users=_portal_users(inv.client), kind=Notification.Kind.PAYMENT,
               title=f"{label} recorded on {inv.number}", body=f"{inv.currency} {amount}",
               link=f"/app/portal/invoices/{inv.pk}")
    events.emit("payment.received", organization_id=inv.organization_id,
                objects={"payment": pay, "invoice": inv, "client": inv.client, "project": inv.project},
                actor=membership.user, key=f"payment:{pay.pk}")
    return pay


def simulate_payment(inv, *, membership, amount=None, request=None):
    """Test-mode checkout. Only works when PAYMENTS_MODE is 'simulated'; the
    payment is stored as simulated and shown that way everywhere."""
    if payments_mode() != "simulated":
        raise ServiceError("Online payment isn't set up for this workspace.", code="payments_off", status_code=400)
    if access.is_client(membership) and inv.client_id not in _client_ids(membership):
        raise ServiceError("Invoice not found.", code="not_found", status_code=404)
    return record_payment(inv, membership=membership, amount=amount or inv.balance_due, method=Payment.Method.SIMULATED,
                          reference="TEST-MODE", note="Simulated payment. No money moved.", simulated=True, request=request)


@transaction.atomic
def delete_payment(pay, *, membership, request=None):
    inv = Invoice.objects.select_for_update().get(pk=pay.invoice_id)
    inv.amount_paid = money.q(inv.amount_paid - pay.amount)
    inv.balance_due = money.balance(inv.total, inv.amount_paid)
    inv.paid_at = None
    inv.status = derive_status(inv)
    inv.save()
    audit.record("payment.deleted", request=request, organization=membership.organization, target=inv, amount=str(pay.amount))
    pay.delete()
    return inv


def mark_overdue(today=None):
    """Called by the beat clock. Returns invoices that just became overdue."""
    today = today or timezone.localdate()
    changed = []
    qs = Invoice.objects.filter(status__in=[IS.SENT, IS.PARTIALLY_PAID], due_date__lt=today).select_related("client")
    for inv in qs:
        inv.status = IS.OVERDUE
        inv.save(update_fields=["status", "updated_at"])
        changed.append(inv)
    return changed


# --- proposals ----------------------------------------------------------------------
def visible_proposals(membership):
    qs = Proposal.objects.filter(organization_id=membership.organization_id)
    if not membership.has_perm("proposals.view"):
        return qs.none()
    if access.is_client(membership):
        return qs.filter(client_id__in=_client_ids(membership)).exclude(status__in=[PS.DRAFT, PS.WITHDRAWN])
    return qs


def _pricing(rows):
    out = []
    for r in rows or []:
        out.append({"description": str(r["description"])[:300], "quantity": str(money.q(r["quantity"])),
                    "unit_price": str(money.q(r["unit_price"])), "amount": str(money.line_amount(r["quantity"], r["unit_price"]))})
    return out, money.q(sum((Decimal(r["amount"]) for r in out), Decimal("0")))


@transaction.atomic
def create_proposal(*, membership, client, request=None, project=None, requirement=None, pricing=None, ai=None, **fields):
    _check_client(membership, client)
    _check_project(membership, project, client)
    if requirement is not None and requirement.organization_id != membership.organization_id:
        raise ServiceError("Requirement analysis not found.", code="not_found", status_code=404)
    rows, total = _pricing(pricing)
    p = Proposal.objects.create(
        organization_id=membership.organization_id, client=client, project=project, requirement=requirement,
        number=next_number(membership.organization_id, "proposal", "PRO", 3), pricing=rows, total=total,
        currency=fields.pop("currency", None) or membership.organization.currency, created_by=membership.user,
        **(ai or {}), **fields,
    )
    audit.record("proposal.created", request=request, organization=membership.organization, target=p)
    return p


@transaction.atomic
def update_proposal(p, *, membership, request=None, pricing=None, **changes):
    if p.status != PS.DRAFT:
        raise ServiceError("Only a draft proposal can be edited. Withdraw it and make a new one.", code="not_draft")
    if "client" in changes:
        _check_client(membership, changes["client"])
    if "project" in changes:
        _check_project(membership, changes["project"], changes.get("client", p.client))
    for k, v in changes.items():
        setattr(p, k, v)
    if pricing is not None:
        p.pricing, p.total = _pricing(pricing)
    p.save()
    audit.record("proposal.updated", request=request, organization=membership.organization, target=p)
    return p


@transaction.atomic
def send_proposal(p, *, membership, request=None):
    if p.status != PS.DRAFT:
        raise ServiceError("Only a draft proposal can be sent.", code="not_draft")
    if not p.client.portal_users.exists() and not p.client.email:
        raise ServiceError("Add a portal user or an email to this client first, so they can see the proposal.", code="no_contact")
    p.status = PS.SENT
    p.sent_at = timezone.now()
    if not p.valid_until:
        p.valid_until = timezone.localdate() + timedelta(days=30)
    p.save()
    audit.record("proposal.sent", request=request, organization=membership.organization, target=p)
    notify(organization_id=p.organization_id, users=_portal_users(p.client), kind=Notification.Kind.PROPOSAL,
           title=f"New proposal: {p.title}", body=f"{p.currency} {p.total}. Please review and accept or decline.",
           link=f"/app/portal/proposals/{p.pk}")
    return p


def decide_proposal(p, *, membership, accept: bool, note="", request=None):
    if not access.is_client(membership) or p.client_id not in _client_ids(membership):
        raise ServiceError("Only the client can accept or decline a proposal.", code="forbidden", status_code=403)
    if p.status != PS.SENT:
        raise ServiceError("This proposal isn't waiting for a decision.", code="not_sent")
    if p.valid_until and p.valid_until < timezone.localdate():
        p.status = PS.EXPIRED
        p.save(update_fields=["status", "updated_at"])  # kept: the expiry is a fact, not part of the refused action
        raise ServiceError("This proposal has expired. Ask for a new one.", code="expired")
    with transaction.atomic():
        return _record_decision(p, membership=membership, accept=accept, note=note, request=request)


def _record_decision(p, *, membership, accept, note, request):
    p.status = PS.ACCEPTED if accept else PS.DECLINED
    p.decided_at = timezone.now()
    p.decided_by = membership.user
    p.client_note = note[:2000]
    p.save()
    audit.record(f"proposal.{p.status}", request=request, organization=membership.organization, target=p)
    team = set(_finance_team(p.organization_id)) | ({p.created_by_id} if p.created_by_id else set())
    notify(organization_id=p.organization_id, users=team, kind=Notification.Kind.PROPOSAL,
           title=f"{p.client.name} {p.status} {p.number}", body=note[:300] or p.title, link=f"/app/proposals/{p.pk}")
    return p


def withdraw_proposal(p, *, membership, request=None):
    if p.status not in (PS.DRAFT, PS.SENT):
        raise ServiceError("Only a draft or sent proposal can be withdrawn.", code="bad_status")
    p.status = PS.WITHDRAWN
    p.save(update_fields=["status", "updated_at"])
    audit.record("proposal.withdrawn", request=request, organization=membership.organization, target=p)
    return p


def expire_proposals(today=None):
    today = today or timezone.localdate()
    return Proposal.objects.filter(status=PS.SENT, valid_until__lt=today).update(status=PS.EXPIRED, updated_at=timezone.now())


@transaction.atomic
def invoice_from_proposal(p, *, membership, request=None):
    if p.status != PS.ACCEPTED:
        raise ServiceError("Only an accepted proposal can become an invoice.", code="not_accepted")
    items = [{"description": r["description"], "quantity": Decimal(r["quantity"]), "unit_price": Decimal(r["unit_price"])}
             for r in p.pricing]
    return create_invoice(membership=membership, client=p.client, project=p.project, proposal=p, items=items,
                          currency=p.currency, terms=p.terms[:4000], notes=f"Based on proposal {p.number}.", request=request)


def _tag(name, text):
    return f"<{name}>\n{(text or '').strip()}\n</{name}>"


def generate_proposal(*, membership, client, request=None, project=None, requirement=None, brief="", budget=None,
                      currency=None):
    """Writes a proposal draft with AI from a requirement analysis or a brief.
    The draft is saved as a draft; nothing is sent."""
    _check_client(membership, client)
    _check_project(membership, project, client)
    if requirement is not None:
        if requirement.organization_id != membership.organization_id:
            raise ServiceError("Requirement analysis not found.", code="not_found", status_code=404)
        if requirement.status == ProjectRequirement.Status.DRAFT and not requirement.analysis:
            raise ServiceError("That analysis has no results yet.", code="empty_analysis")
    if not requirement and len((brief or "").strip()) < 20:
        raise ServiceError("Pick a requirement analysis or describe the work in a few sentences.", code="too_short")
    if len(brief or "") > 8000:
        raise ServiceError("Keep the brief under 8000 characters.", code="too_long")
    currency = currency or membership.organization.currency
    analysis = requirement.analysis if requirement else {}
    ctx = {"client": client.name, "company": client.company, "brief": brief, "analysis": analysis,
           "budget": float(budget) if budget else None, "currency": currency,
           "project": project.name if project else "", "sender": membership.organization.name}
    prompt = f"Client: {client.name}{' (' + client.company + ')' if client.company else ''}\nCurrency: {currency}\n"
    if budget:
        prompt += f"The client's stated budget: {currency} {budget}\n"
    if brief:
        prompt += "Brief:\n" + _tag("client_text", brief) + "\n"
    if analysis:
        prompt += "Requirement analysis:\n" + _tag("source_text", json.dumps(analysis, ensure_ascii=False)[:20000]) + "\n"
    result = usage.generate(
        membership, feature="proposals", task="proposal", system=prompts.PROPOSAL, prompt=prompt,
        schema=schemas.PROPOSAL, context=ctx, what="proposal",
    )
    d = result.data
    return create_proposal(
        membership=membership, client=client, project=project, requirement=requirement, request=request,
        title=d["title"][:200], summary=d["summary"], scope=d["scope"], deliverables=d["deliverables"],
        timeline=d["timeline"], pricing=d["pricing"], terms=d["terms"], currency=currency,
        valid_until=timezone.localdate() + timedelta(days=30),
        ai={"ai_generated": True, "provider": result.provider, "model_name": result.model[:60], "is_demo": result.is_demo},
    )


def today() -> date:
    return timezone.localdate()
