"""Query budgets for the main list screens.

Each list must cost a fixed number of queries however many rows it returns,
so an N+1 regression fails here instead of in production.
"""
import pytest
from django.core.management import call_command
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

pytestmark = pytest.mark.django_db

ENDPOINTS = [
    "projects/", "tasks/?page_size=100", "clients/", "invoices/", "invoices/summary/",
    "proposals/", "bugs/", "milestones/", "client-requests/", "workflows/", "workflow-runs/",
    "workflow-approvals/", "members/", "audit-logs/", "notifications/", "message-threads/",
    "github-activity/", "ai/requirements/", "ai/plans/", "ai/communication/",
    "ai/assistant/conversations/", "ai/status/", "ai/usage/", "analytics/overview/",
]
BUDGET = 12
# The dashboard runs a fixed set of aggregate queries (one per figure), not one per row.
SPECIAL = {"analytics/overview/": 45}


@pytest.fixture
def demo():
    call_command("seed_demo", force=True)
    from apps.accounts.models import User
    from apps.organizations.models import OrganizationMembership
    from apps.projects.models import Project

    owner = User.objects.get(email="owner@demo.workpilot.dev")
    org_id = OrganizationMembership.objects.filter(user=owner).values_list("organization_id", flat=True).first()
    client = APIClient()
    client.force_authenticate(owner)
    base = f"/api/v1/organizations/{org_id}/"
    # Give the message list real rows, so a per-thread query would show.
    for project in Project.objects.filter(organization_id=org_id)[:3]:
        for n in range(3):
            r = client.post(base + "message-threads/",
                            {"project": str(project.id), "subject": f"Thread {n}", "body": "Hello"}, format="json")
            assert r.status_code == 201, r.content
    return client, base


def count(client, url):
    with CaptureQueriesContext(connection) as q:
        r = client.get(url)
    return r, len(q)


@pytest.mark.parametrize("endpoint", ENDPOINTS)
def test_list_query_budget(demo, endpoint):
    client, base = demo
    r, n = count(client, base + endpoint)
    assert r.status_code == 200, (endpoint, r.status_code)
    assert n <= SPECIAL.get(endpoint, BUDGET), f"{endpoint} used {n} queries"


def test_task_list_cost_does_not_grow_with_rows(demo):
    client, base = demo
    _, few = count(client, base + "tasks/?page_size=5")
    _, many = count(client, base + "tasks/?page_size=100")
    assert many == few


def test_thread_list_cost_does_not_grow_with_rows(demo):
    client, base = demo
    _, before = count(client, base + "message-threads/")
    project = client.get(base + "projects/").json()["results"][0]["id"]
    for n in range(5):
        r = client.post(base + "message-threads/", {"project": project, "subject": f"More {n}", "body": "x"}, format="json")
        assert r.status_code == 201
    _, after = count(client, base + "message-threads/")
    assert after == before


def test_dashboard_cost_does_not_grow_with_rows(demo):
    client, base = demo
    _, before = count(client, base + "analytics/overview/")
    project = client.get(base + "projects/").json()["results"][0]["id"]
    for n in range(10):
        r = client.post(base + "tasks/", {"project": project, "title": f"Extra {n}"}, format="json")
        assert r.status_code == 201, r.content
    _, after = count(client, base + "analytics/overview/")
    assert after == before
