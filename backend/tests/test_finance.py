"""Phase 5: proposals, invoices, payments and their PDFs."""
from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.core import rbac
from apps.finance import money, services
from apps.finance.models import Invoice, Payment
from apps.notifications.models import Notification
from apps.workflows.models import Workflow, WorkflowExecution

pytestmark = pytest.mark.django_db
D = Decimal


def url(org, path):
    return f"/api/v1/organizations/{org.id}/{path}"


# --- pure arithmetic ---------------------------------------------------------------
def test_line_amounts_round_half_up():
    assert money.line_amount("3", "19.995") == D("59.99")  # 59.985 -> 59.99
    assert money.line_amount("0.5", "0.05") == D("0.03")  # 0.025 -> 0.03


def test_percent_discount_then_tax():
    t = money.compute([("10", "100.00"), ("2.5", "40.00")], discount_type="percent", discount_value="10", tax_rate="15")
    assert t.subtotal == D("1100.00")
    assert t.discount_total == D("110.00")
    assert t.tax_total == D("148.50")  # 15% of 990
    assert t.total == D("1138.50")


def test_fixed_discount_never_above_subtotal_and_zero_tax():
    t = money.compute([("1", "50")], discount_type="amount", discount_value="80", tax_rate="0")
    assert (t.subtotal, t.discount_total, t.tax_total, t.total) == (D("50.00"), D("50.00"), D("0.00"), D("0.00"))


def test_tax_rounding_on_odd_cents():
    t = money.compute([("1", "33.33"), ("1", "33.33"), ("1", "33.34")], tax_rate="7.5")
    assert t.subtotal == D("100.00") and t.tax_total == D("7.50") and t.total == D("107.50")
    t = money.compute([("3", "0.10")], tax_rate="5")
    assert t.total == D("0.32")  # 0.30 + 0.015 -> 0.02


@pytest.mark.parametrize("kwargs", [{"discount_type": "percent", "discount_value": "101"},
                                    {"discount_value": "-1"}, {"tax_rate": "101"}, {"tax_rate": "-2"}])
def test_bad_rates_are_refused(kwargs):
    with pytest.raises(ValueError):
        money.compute([("1", "10")], **kwargs)


def test_balance_never_negative():
    assert money.balance("100", "120") == D("0.00")
    assert money.balance("100", "40.10") == D("59.90")


# --- API ---------------------------------------------------------------------------
@pytest.fixture
def ws(company, auth_client):
    org, people = company
    owner = auth_client(people["owner"], org)
    client_rec = owner.post(url(org, "clients/"), {"name": "Greenleaf", "email": "billing@greenleaf.test",
                                                   "portal_user_ids": [str(people[rbac.CLIENT].id)]}).json()
    other_client = owner.post(url(org, "clients/"), {"name": "Orbit"}).json()
    project = owner.post(url(org, "projects/"), {"name": "Greenleaf Storefront", "client": client_rec["id"],
                                                 "lead": str(people[rbac.PROJECT_MANAGER].id)}).json()
    return {
        "org": org, "people": people, "owner": owner, "client_rec": client_rec, "other_client": other_client,
        "project": project, "pm": auth_client(people[rbac.PROJECT_MANAGER], org),
        "dev": auth_client(people[rbac.DEVELOPER], org), "client": auth_client(people[rbac.CLIENT], org),
    }


def new_invoice(ws, **extra):
    body = {
        "client": ws["client_rec"]["id"], "project": ws["project"]["id"], "tax_rate": "15", "discount_type": "percent",
        "discount_value": "10", "items": [{"description": "Design", "quantity": "10", "unit_price": "100"},
                                          {"description": "Hosting", "quantity": "2.5", "unit_price": "40"}],
        **extra,
    }
    return ws["owner"].post(url(ws["org"], "invoices/"), body, format="json")


def test_create_invoice_computes_totals_on_server(ws):
    r = new_invoice(ws, total="1.00", subtotal="1.00")  # sent totals are ignored
    assert r.status_code == 201, r.content
    inv = r.json()
    assert inv["number"].startswith(f"INV-{timezone.localdate().year}-") and inv["number"].endswith("0001")
    assert (inv["subtotal"], inv["discount_total"], inv["tax_total"], inv["total"], inv["balance_due"]) == (
        "1100.00", "110.00", "148.50", "1138.50", "1138.50")
    assert [i["amount"] for i in inv["items"]] == ["1000.00", "100.00"]
    assert inv["status"] == "draft"
    assert new_invoice(ws).json()["number"].endswith("0002")


def test_invoice_permissions_and_client_scope(ws):
    inv = new_invoice(ws).json()
    assert ws["dev"].get(url(ws["org"], "invoices/")).status_code == 403
    assert ws["pm"].get(url(ws["org"], "invoices/")).status_code == 200  # can view
    assert new_invoice({**ws, "owner": ws["pm"]}).status_code == 403  # can't manage
    # Clients don't see drafts.
    assert ws["client"].get(url(ws["org"], "invoices/")).json()["count"] == 0
    assert ws["client"].get(url(ws["org"], f"invoices/{inv['id']}/")).status_code == 404
    r = ws["owner"].post(url(ws["org"], f"invoices/{inv['id']}/send/"))
    assert r.status_code == 200 and r.json()["status"] == "sent"
    assert ws["client"].get(url(ws["org"], "invoices/")).json()["count"] == 1
    assert Notification.objects.filter(user=ws["people"][rbac.CLIENT], kind="invoice").exists()
    # Another client's invoice stays hidden from this client.
    other = new_invoice(ws, client=ws["other_client"]["id"], project=None).json()
    ws["owner"].post(url(ws["org"], f"invoices/{other['id']}/send/"))
    assert ws["client"].get(url(ws["org"], f"invoices/{other['id']}/")).status_code == 404
    # Clients can't record payments or edit.
    assert ws["client"].post(url(ws["org"], f"invoices/{inv['id']}/payments/"), {"amount": "10", "method": "cash"}).status_code == 403
    assert ws["client"].patch(url(ws["org"], f"invoices/{inv['id']}/"), {"notes": "x"}, format="json").status_code == 403


def test_cross_workspace_client_is_refused(ws, other_company, auth_client):
    org2, owner2 = other_company
    c2 = auth_client(owner2, org2)
    foreign = c2.post(url(org2, "clients/"), {"name": "Foreign"}).json()
    r = new_invoice(ws, client=foreign["id"], project=None)
    assert r.status_code == 400
    inv = new_invoice(ws).json()
    assert c2.get(url(org2, f"invoices/{inv['id']}/")).status_code == 404


def test_payments_move_status_and_refuse_overpayment(ws):
    inv = new_invoice(ws).json()
    iurl = url(ws["org"], f"invoices/{inv['id']}/")
    assert ws["owner"].post(iurl + "payments/", {"amount": "100", "method": "cash"}).json()["error"]["code"] == "not_payable"
    ws["owner"].post(iurl + "send/")
    r = ws["owner"].post(iurl + "payments/", {"amount": "500", "method": "bank_transfer", "reference": "TRX-1"})
    assert r.status_code == 201
    assert (r.json()["status"], r.json()["amount_paid"], r.json()["balance_due"]) == ("partially_paid", "500.00", "638.50")
    r = ws["owner"].post(iurl + "payments/", {"amount": "700", "method": "cash"})
    assert r.json()["error"]["code"] == "overpayment"
    assert ws["owner"].post(iurl + "payments/", {"amount": "10", "method": "simulated"}).status_code == 400
    r = ws["owner"].post(iurl + "payments/", {"amount": "638.50", "method": "cash"})
    assert r.json()["status"] == "paid" and r.json()["paid_at"]
    # Paid invoices are locked; removing a payment reopens it.
    assert ws["owner"].patch(iurl, {"tax_rate": "0"}, format="json").json()["error"]["code"] == "paid"
    pay_id = r.json()["payments"][0]["id"]
    r = ws["owner"].delete(iurl + f"payments/{pay_id}/")
    assert r.json()["status"] == "partially_paid"
    assert ws["owner"].post(iurl + "cancel/").json()["error"]["code"] == "has_payments"


def test_editing_a_sent_invoice_recalculates(ws):
    inv = new_invoice(ws).json()
    iurl = url(ws["org"], f"invoices/{inv['id']}/")
    ws["owner"].post(iurl + "send/")
    r = ws["owner"].patch(iurl, {"tax_rate": "0", "discount_value": "0"}, format="json")
    assert r.json()["total"] == "1100.00" and r.json()["status"] == "sent"
    assert ws["owner"].patch(iurl, {"client": ws["other_client"]["id"]}, format="json").json()["error"]["code"] == "locked"


def test_simulated_payment_is_labelled_and_can_be_turned_off(ws, settings):
    inv = new_invoice(ws).json()
    iurl = url(ws["org"], f"invoices/{inv['id']}/")
    ws["owner"].post(iurl + "send/")
    r = ws["client"].post(iurl + "simulate-payment/", {}, format="json")
    assert r.status_code == 201, r.content
    data = r.json()
    assert data["status"] == "paid" and data["has_simulated_payments"] is True
    pay = data["payments"][0]
    assert pay["is_simulated"] is True and pay["method"] == "simulated" and "No money moved" in pay["note"]
    assert Payment.objects.get(pk=pay["id"]).reference == "TEST-MODE"
    settings.PAYMENTS_MODE = "off"
    inv2 = new_invoice(ws).json()
    ws["owner"].post(url(ws["org"], f"invoices/{inv2['id']}/send/"))
    r = ws["client"].post(url(ws["org"], f"invoices/{inv2['id']}/simulate-payment/"), {}, format="json")
    assert r.status_code == 400 and r.json()["error"]["code"] == "payments_off"


def test_overdue_is_marked_by_the_clock(ws):
    inv = new_invoice(ws, issue_date=str(timezone.localdate() - timedelta(days=30)),
                      due_date=str(timezone.localdate() - timedelta(days=1))).json()
    ws["owner"].post(url(ws["org"], f"invoices/{inv['id']}/send/"))
    assert Invoice.objects.get(pk=inv["id"]).status == "overdue"  # derived at send time
    Invoice.objects.filter(pk=inv["id"]).update(status="sent")
    changed = services.mark_overdue()
    assert [i.number for i in changed] == [inv["number"]]


def test_invoice_pdf(ws):
    inv = new_invoice(ws, notes="Thanks <b>for</b> your business").json()
    r = ws["pm"].get(url(ws["org"], f"invoices/{inv['id']}/pdf/"))
    assert r.status_code == 200 and r["Content-Type"] == "application/pdf"
    assert r.content.startswith(b"%PDF") and len(r.content) > 1500


def test_proposal_ai_draft_send_accept_and_invoice(ws):
    brief = "Online store for handmade soap with customer accounts, a catalogue, a cart and an admin dashboard."
    r = ws["owner"].post(url(ws["org"], "proposals/generate/"),
                         {"client": ws["client_rec"]["id"], "brief": brief, "budget": "5000"}, format="json")
    assert r.status_code == 201, r.content
    p = r.json()
    assert p["status"] == "draft" and p["is_demo"] and p["ai_generated"]
    assert p["number"].startswith("PRO-") and D(p["total"]) > 0
    assert D(p["total"]) == sum(D(row["amount"]) for row in p["pricing"])
    purl = url(ws["org"], f"proposals/{p['id']}/")
    assert ws["client"].get(purl).status_code == 404  # drafts are private
    assert ws["pm"].post(purl + "send/").status_code == 403  # PM can view, not manage
    assert ws["owner"].post(purl + "send/").json()["status"] == "sent"
    assert ws["owner"].post(purl + "decide/", {"accept": True}, format="json").status_code == 403  # team can't decide for client
    r = ws["client"].post(purl + "decide/", {"accept": True, "note": "Looks good"}, format="json")
    assert r.status_code == 200 and r.json()["status"] == "accepted" and r.json()["client_note"] == "Looks good"
    assert Notification.objects.filter(user=ws["people"]["owner"], kind="proposal").exists()
    assert ws["client"].post(purl + "decide/", {"accept": False}, format="json").json()["error"]["code"] == "not_sent"
    r = ws["owner"].post(purl + "create-invoice/")
    assert r.status_code == 201
    inv = ws["owner"].get(url(ws["org"], f"invoices/{r.json()['id']}/")).json()
    assert inv["total"] == p["total"] and inv["proposal_number"] == p["number"]
    assert ws["pm"].get(purl + "pdf/").content.startswith(b"%PDF")


def test_expired_proposal_cannot_be_accepted(ws):
    p = ws["owner"].post(url(ws["org"], "proposals/"), {
        "client": ws["client_rec"]["id"], "title": "Maintenance", "pricing": [{"description": "Support", "quantity": "12", "unit_price": "99.99"}],
        "valid_until": str(timezone.localdate() - timedelta(days=1)),
    }, format="json").json()
    assert p["total"] == "1199.88"
    purl = url(ws["org"], f"proposals/{p['id']}/")
    ws["owner"].post(purl + "send/")
    r = ws["client"].post(purl + "decide/", {"accept": True}, format="json")
    assert r.json()["error"]["code"] == "expired"
    assert ws["owner"].get(purl).json()["status"] == "expired"


def test_payment_workflow_runs(ws, django_capture_on_commit_callbacks):
    graph = {
        "nodes": [
            {"id": "t", "type": "payment.received", "position": {"x": 0, "y": 0}, "config": {}},
            {"id": "c", "type": "condition.invoice_status", "position": {"x": 0, "y": 0}, "config": {"status": "paid"}},
            {"id": "n", "type": "action.notify", "position": {"x": 0, "y": 0},
             "config": {"to": "owners", "title": "{{invoice.number}} is paid"}},
        ],
        "edges": [{"id": "1", "source": "t", "target": "c", "sourceHandle": "next"},
                  {"id": "2", "source": "c", "target": "n", "sourceHandle": "true"}],
    }
    r = ws["owner"].post(url(ws["org"], "workflows/"), {"name": "Paid alert", "graph": graph}, format="json")
    assert r.status_code == 201, r.content
    wf = r.json()
    assert ws["owner"].post(url(ws["org"], f"workflows/{wf['id']}/activate/")).status_code == 200
    inv = new_invoice(ws).json()
    iurl = url(ws["org"], f"invoices/{inv['id']}/")
    ws["owner"].post(iurl + "send/")
    with django_capture_on_commit_callbacks(execute=True):
        ws["owner"].post(iurl + "payments/", {"amount": "1138.50", "method": "bank_transfer"})
    run = WorkflowExecution.objects.get(workflow_id=wf["id"])
    assert run.status == WorkflowExecution.Status.SUCCEEDED, run.error
    assert Notification.objects.filter(user=ws["people"]["owner"], title=f"{inv['number']} is paid").exists()
    assert Workflow.objects.get(pk=wf["id"]).trigger_type == "payment.received"
