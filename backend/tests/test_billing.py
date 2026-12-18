"""Phase 5: plans, server-side limits and simulated billing history."""
import pytest

from apps.billing.limits import ai_token_limit
from apps.billing.models import BillingRecord
from apps.core import rbac

pytestmark = pytest.mark.django_db

GRAPH = {"nodes": [{"id": "t", "type": "task.created", "position": {"x": 0, "y": 0}, "config": {}},
                   {"id": "n", "type": "action.notify", "position": {"x": 0, "y": 0}, "config": {"to": "owners", "title": "x"}}],
         "edges": [{"id": "e1", "source": "t", "target": "n", "sourceHandle": "next"}]}


def url(org, path):
    return f"/api/v1/organizations/{org.id}/{path}"


@pytest.fixture
def ws(company, auth_client, settings):
    settings.BILLING_ENFORCE_LIMITS = True
    org, people = company
    return {"org": org, "people": people, "owner": auth_client(people["owner"], org),
            "dev": auth_client(people[rbac.DEVELOPER], org), "client": auth_client(people[rbac.CLIENT], org)}


def change(ws, plan, who="owner"):
    return ws[who].post(url(ws["org"], "billing/change-plan/"), {"plan": plan})


def test_free_plan_limits_projects_on_the_server(ws):
    for i in range(3):
        assert ws["owner"].post(url(ws["org"], "projects/"), {"name": f"P{i}"}).status_code == 201
    r = ws["owner"].post(url(ws["org"], "projects/"), {"name": "One too many"})
    assert r.status_code == 402 and r.json()["error"]["code"] == "plan_limit"
    assert "Free plan allows 3 open projects" in r.json()["error"]["message"]
    assert change(ws, "professional").status_code == 200
    assert ws["owner"].post(url(ws["org"], "projects/"), {"name": "Now fine"}).status_code == 201


def test_member_seats_count_team_not_clients(ws):
    # Owner, PM and developer fill the Free plan's 3 seats.
    r = ws["owner"].post(url(ws["org"], "invitations/"), {"email": "new@acme.test", "role": rbac.DEVELOPER})
    assert r.status_code == 402
    r = ws["owner"].post(url(ws["org"], "invitations/"), {"email": "buyer@shop.test", "role": rbac.CLIENT})
    assert r.status_code == 201, r.content  # client-portal users don't take a seat


def test_active_workflow_limit(ws):
    def make():
        wf = ws["owner"].post(url(ws["org"], "workflows/"), {"name": "Flow", "graph": GRAPH}, format="json").json()
        return ws["owner"].post(url(ws["org"], f"workflows/{wf['id']}/activate/"))

    assert make().status_code == 200
    r = make()
    assert r.status_code == 402 and r.json()["error"]["code"] == "plan_limit"


def test_analytics_export_is_a_paid_feature(ws):
    r = ws["owner"].get(url(ws["org"], "analytics/export-csv/"))
    assert r.status_code == 402 and r.json()["error"]["code"] == "plan_feature"
    assert ws["owner"].get(url(ws["org"], "analytics/overview/")).status_code == 200  # viewing stays free
    assert change(ws, "freelancer").json()["error"]["code"] == "over_new_limit"  # 3 team members, plan allows 2
    assert change(ws, "professional").status_code == 200
    assert ws["owner"].get(url(ws["org"], "analytics/export-csv/")).status_code == 200


def test_plan_change_history_is_labelled_simulated(ws):
    r = change(ws, "professional")
    assert r.status_code == 200, r.content
    data = r.json()
    assert data["plan"] == "professional" and data["is_simulated"] is True and data["limits"]["projects"] == 50
    hist = ws["owner"].get(url(ws["org"], "billing/history/")).json()
    charge = next(h for h in hist if h["kind"] == "charge")
    assert charge["is_simulated"] and charge["amount"] == "29.00" and "No money moved" in charge["description"]
    assert change(ws, "professional").json()["error"]["code"] == "same_plan"
    assert change(ws, "enterprise").json()["error"]["code"] == "contact_sales"
    assert change(ws, "platinum").json()["error"]["code"] == "bad_plan"


def test_only_billing_managers_change_plans(ws):
    assert change(ws, "agency", who="dev").status_code == 403
    assert ws["dev"].get(url(ws["org"], "billing/")).status_code == 403
    assert ws["client"].get(url(ws["org"], "billing/plans/")).status_code == 200  # anyone can read the catalog


def test_paid_plans_refused_when_payments_are_off(ws, settings):
    settings.PAYMENTS_MODE = "off"
    assert change(ws, "agency").json()["error"]["code"] == "payments_off"
    assert not BillingRecord.objects.filter(organization=ws["org"]).exists()


def test_downgrade_refused_while_over_the_new_limit(ws):
    change(ws, "agency")
    for i in range(4):
        ws["owner"].post(url(ws["org"], "projects/"), {"name": f"P{i}"})
    r = change(ws, "free")
    assert r.status_code == 400 and r.json()["error"]["code"] == "over_new_limit"
    assert "4 open projects" in r.json()["error"]["message"]


def test_ai_allowance_follows_plan_and_setting(ws, settings):
    settings.AI_MONTHLY_TOKEN_LIMIT = 0
    assert ai_token_limit(ws["org"].id) == 50_000
    settings.AI_MONTHLY_TOKEN_LIMIT = 10_000
    assert ai_token_limit(ws["org"].id) == 10_000  # the lower one wins


def test_admin_can_set_enterprise(ws, auth_client, django_user_model):
    root = django_user_model.objects.create_superuser(email="root@example.com", password="x", full_name="Root")
    r = auth_client(root).post(f"/api/v1/admin/organizations/{ws['org'].id}/set-plan/", {"plan": "enterprise"})
    assert r.status_code == 200 and r.json()["plan"] == "enterprise"
    rec = BillingRecord.objects.get(organization=ws["org"])
    assert rec.kind == "admin_change" and rec.amount == 0
    assert ws["owner"].post(f"/api/v1/admin/organizations/{ws['org'].id}/set-plan/", {"plan": "agency"}).status_code == 403
