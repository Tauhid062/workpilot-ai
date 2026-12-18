"""Phase 5: analytics come from stored rows only; simulated money is kept apart."""
import pytest

from apps.core import rbac

pytestmark = pytest.mark.django_db


def url(org, path):
    return f"/api/v1/organizations/{org.id}/{path}"


@pytest.fixture
def ws(company, auth_client):
    org, people = company
    owner = auth_client(people["owner"], org)
    client_rec = owner.post(url(org, "clients/"), {"name": "=HYPERLINK(\"x\")", "portal_user_ids": [str(people[rbac.CLIENT].id)]}).json()
    project = owner.post(url(org, "projects/"), {"name": "Shop", "client": client_rec["id"]}).json()
    return {"org": org, "people": people, "owner": owner, "client_rec": client_rec, "project": project,
            "dev": auth_client(people[rbac.DEVELOPER], org), "client": auth_client(people[rbac.CLIENT], org),
            "pm": auth_client(people[rbac.PROJECT_MANAGER], org)}


def invoice(ws, price="100"):
    inv = ws["owner"].post(url(ws["org"], "invoices/"), {"client": ws["client_rec"]["id"], "items": [
        {"description": "Work", "quantity": "10", "unit_price": price}]}, format="json").json()
    ws["owner"].post(url(ws["org"], f"invoices/{inv['id']}/send/"))
    return inv


def test_empty_workspace_reports_zeros_not_made_up_numbers(company, auth_client):
    org, people = company
    data = auth_client(people["owner"], org).get(url(org, "analytics/overview/")).json()
    assert data["revenue"]["received"] == [] and data["revenue"]["monthly"] == []
    assert data["tasks"]["completion_rate"] is None and data["projects"]["on_time_rate"] is None


def test_revenue_counts_real_payments_and_keeps_simulated_apart(ws):
    a, b = invoice(ws), invoice(ws)
    ws["owner"].post(url(ws["org"], f"invoices/{a['id']}/payments/"), {"amount": "400", "method": "bank_transfer"})
    assert ws["client"].post(url(ws["org"], f"invoices/{b['id']}/simulate-payment/"), {}, format="json").status_code == 201
    r = ws["owner"].get(url(ws["org"], "analytics/overview/"))
    assert r.status_code == 200
    rev = r.json()["revenue"]
    assert rev["received"] == [{"currency": "USD", "amount": "400.00"}]
    assert rev["simulated_received"] == [{"currency": "USD", "amount": "1000.00"}]
    assert rev["invoiced"] == [{"currency": "USD", "amount": "2000.00"}] and rev["invoices_issued"] == 2
    assert rev["outstanding"] == [{"currency": "USD", "amount": "600.00"}]
    assert len(rev["monthly"]) == 1 and rev["monthly"][0]["by_currency"] == {"USD": "400.00"}
    row = r.json()["clients"][0]
    assert row["paid_in_range"] == {"USD": "400.00"} and row["outstanding"] == {"USD": "600.00"}


def test_who_can_see_analytics(ws):
    assert ws["pm"].get(url(ws["org"], "analytics/overview/")).status_code == 200
    assert ws["dev"].get(url(ws["org"], "analytics/overview/")).status_code == 403
    assert ws["client"].get(url(ws["org"], "analytics/overview/")).status_code == 403


def test_other_workspace_cannot_read(ws, other_company, auth_client):
    org2, owner2 = other_company
    outsider = auth_client(owner2, org2)
    assert outsider.get(url(ws["org"], "analytics/overview/")).status_code in (403, 404)


def test_task_and_workload_numbers(ws):
    dev = ws["people"][rbac.DEVELOPER]
    for title in ("A", "B", "C"):
        ws["owner"].post(url(ws["org"], "tasks/"), {"project": ws["project"]["id"], "title": title, "assignee": str(dev.id)})
    t = ws["owner"].get(url(ws["org"], "tasks/")).json()["results"][0]
    ws["owner"].patch(url(ws["org"], f"tasks/{t['id']}/"), {"status": "done"})
    data = ws["owner"].get(url(ws["org"], "analytics/overview/")).json()
    assert data["tasks"]["created"] == 3 and data["tasks"]["completed"] == 1
    assert data["tasks"]["completion_rate"] == 33.3
    me = next(w for w in data["workload"] if w["user_id"] == str(dev.id))
    assert (me["open_tasks"], me["completed"]) == (2, 1)


def test_date_filters_are_checked(ws):
    assert ws["owner"].get(url(ws["org"], "analytics/overview/?from=2026-05-01&to=2026-01-01")).status_code == 400
    assert ws["owner"].get(url(ws["org"], "analytics/overview/?from=2020-01-01&to=2026-01-01")).status_code == 400
    assert ws["owner"].get(url(ws["org"], "analytics/overview/?from=nope")).status_code == 400
    r = ws["owner"].get(url(ws["org"], "analytics/overview/?from=2026-01-01&to=2026-01-31")).json()
    assert (r["from"], r["to"]) == ("2026-01-01", "2026-01-31")


def test_csv_and_pdf_exports(ws):
    a = invoice(ws)
    ws["owner"].post(url(ws["org"], f"invoices/{a['id']}/payments/"), {"amount": "250", "method": "cash"})
    r = ws["owner"].get(url(ws["org"], "analytics/export-csv/?section=summary"))
    assert r.status_code == 200 and r["Content-Type"].startswith("text/csv")
    body = r.content.decode()
    assert "Revenue received (real payments),USD 250.00" in body
    clients = ws["owner"].get(url(ws["org"], "analytics/export-csv/?section=clients")).content.decode()
    assert "'=HYPERLINK" in clients  # formula-looking names can't run in a spreadsheet
    assert ws["owner"].get(url(ws["org"], "analytics/export-csv/?section=secrets")).status_code == 400
    pdf = ws["owner"].get(url(ws["org"], "analytics/export-pdf/"))
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"
    assert ws["dev"].get(url(ws["org"], "analytics/export-pdf/")).status_code == 403
