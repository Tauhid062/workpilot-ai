"""Phase 5: bug and QA tracking."""
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.ai_assistant.models import UsageRecord
from apps.core import rbac
from apps.notifications.models import Notification
from apps.qa.models import BugReport

pytestmark = pytest.mark.django_db
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def url(org, path):
    return f"/api/v1/organizations/{org.id}/{path}"


@pytest.fixture(autouse=True)
def media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path


@pytest.fixture
def ws(company, auth_client):
    org, people = company
    owner = auth_client(people["owner"], org)
    client_rec = owner.post(url(org, "clients/"), {"name": "Greenleaf", "email": "hi@greenleaf.test",
                                                   "portal_user_ids": [str(people[rbac.CLIENT].id)]}).json()
    project = owner.post(url(org, "projects/"), {
        "name": "Greenleaf Storefront", "key": "GLS", "client": client_rec["id"],
        "lead": str(people[rbac.PROJECT_MANAGER].id), "member_ids": [str(people[rbac.DEVELOPER].id)],
    }).json()
    return {
        "org": org, "people": people, "owner": owner, "project": project,
        "pm": auth_client(people[rbac.PROJECT_MANAGER], org),
        "dev": auth_client(people[rbac.DEVELOPER], org),
        "client": auth_client(people[rbac.CLIENT], org),
    }


def report(c, ws, **extra):
    body = {"project": ws["project"]["id"], "title": "Checkout button does nothing on mobile",
            "description": "Tapping pay does nothing.", "severity": "high", **extra}
    return c.post(url(ws["org"], "bugs/"), body, format="json")


def test_developer_reports_and_numbers_are_per_project(ws):
    r = report(ws["dev"], ws, priority="urgent")
    assert r.status_code == 201, r.content
    bug = r.json()
    assert bug["code"] == "GLS-B1" and bug["status"] == "open"
    assert bug["priority"] == "medium"  # reporters can't set priority
    assert report(ws["dev"], ws, title="Second bug about login").json()["code"] == "GLS-B2"
    # The project lead (bugs.manage) heard about a high-severity bug.
    assert Notification.objects.filter(user=ws["people"][rbac.PROJECT_MANAGER], kind="bug").exists()


def test_clients_never_see_bugs(ws):
    report(ws["dev"], ws)
    assert ws["client"].get(url(ws["org"], "bugs/")).status_code == 403
    assert report(ws["client"], ws).status_code == 403


def test_other_workspace_cannot_reach_bug(ws, other_company, auth_client):
    bug = report(ws["dev"], ws).json()
    org2, owner2 = other_company
    c = auth_client(owner2, org2)
    assert c.get(url(ws["org"], f"bugs/{bug['id']}/")).status_code in (403, 404)
    assert c.get(url(org2, f"bugs/{bug['id']}/")).status_code == 404


def test_status_workflow_and_permissions(ws):
    p = ws["people"]
    bug = report(ws["dev"], ws).json()
    burl = url(ws["org"], f"bugs/{bug['id']}/")
    # Developer can't assign or triage.
    assert ws["dev"].patch(burl, {"assignee": str(p[rbac.DEVELOPER].id)}, format="json").status_code == 403
    r = ws["pm"].patch(burl, {"assignee": str(p[rbac.DEVELOPER].id), "priority": "high"}, format="json")
    assert r.status_code == 200 and r.json()["status"] == "assigned"
    # A client can't be an assignee.
    assert ws["pm"].patch(burl, {"assignee": str(p[rbac.CLIENT].id)}, format="json").status_code == 400
    # Illegal jump.
    r = ws["dev"].post(burl + "status/", {"status": "fixed"})
    assert r.status_code == 400 and r.json()["error"]["code"] == "bad_transition"
    assert ws["dev"].post(burl + "status/", {"status": "in_progress"}).status_code == 200
    r = ws["dev"].post(burl + "status/", {"status": "fixed"})
    assert r.json()["error"]["code"] == "needs_resolution"
    r = ws["dev"].post(burl + "status/", {"status": "fixed", "resolution": "Fixed the tap handler."})
    assert r.status_code == 200 and r.json()["fixed_at"]
    # Developer can't close; manager retests and closes.
    assert ws["dev"].post(burl + "status/", {"status": "closed"}).status_code == 403
    assert ws["pm"].post(burl + "status/", {"status": "retesting"}).status_code == 200
    assert ws["pm"].post(burl + "status/", {"status": "closed"}).json()["status"] == "closed"
    # The reporter can reopen; the assignee hears about it.
    r = ws["dev"].post(burl + "status/", {"status": "reopened"})
    assert r.status_code == 200 and r.json()["closed_at"] is None
    statuses = [a["meta"].get("new") for a in ws["dev"].get(burl).json()["activity"] if a["verb"] == "status"]
    assert statuses == ["in_progress", "fixed", "retesting", "closed", "reopened"]


def test_screenshot_upload_checks_real_type(ws):
    bug = report(ws["dev"], ws).json()
    aurl = url(ws["org"], f"bugs/{bug['id']}/attachments/")
    fake = SimpleUploadedFile("shot.png", b"<script>alert(1)</script>", content_type="image/png")
    r = ws["dev"].post(aurl, {"file": fake}, format="multipart")
    assert r.status_code == 400 and r.json()["error"]["code"] == "bad_file_type"
    big = SimpleUploadedFile("big.png", PNG + b"\x00" * (5 * 1024 * 1024), content_type="image/png")
    assert ws["dev"].post(aurl, {"file": big}, format="multipart").json()["error"]["code"] == "file_too_large"
    r = ws["dev"].post(aurl, {"file": SimpleUploadedFile("my shot.png", PNG, content_type="image/png")}, format="multipart")
    assert r.status_code == 201, r.content
    att = r.json()
    assert att["url"].startswith("/api/v1/")
    got = ws["pm"].get(att["url"])
    assert got.status_code == 200 and got["Content-Type"] == "image/png"
    assert b"".join(got.streaming_content).startswith(b"\x89PNG")
    assert ws["client"].get(att["url"]).status_code == 403


def test_similar_bugs_and_ai_assist_in_demo_mode(ws):
    report(ws["dev"], ws)
    report(ws["dev"], ws, title="Profile photo upload is misaligned", description="Avatar sits too far left.")
    body = {"project": ws["project"]["id"], "title": "checkout pay button not working on mobile",
            "description": "nothing happens when i tap pay"}
    sim = ws["dev"].post(url(ws["org"], "bugs/similar/"), body, format="json").json()
    assert [x["code"] for x in sim] == ["GLS-B1"]
    r = ws["dev"].post(url(ws["org"], "bugs/assist/"), body, format="json")
    assert r.status_code == 200, r.content
    data = r.json()
    assert data["is_demo"] is True
    sug = data["suggestion"]
    assert sug["severity"] == "high" and sug["severity_reason"]
    assert len(sug["test_cases"]) >= 2 and sug["steps_to_reproduce"]
    assert "Exact steps" in sug["missing_information"][0]
    assert data["similar"][0]["code"] == "GLS-B1"
    assert UsageRecord.objects.filter(feature="qa", succeeded=True).count() == 1


def test_qa_summary_uses_real_counts(ws):
    for i in range(3):
        report(ws["dev"], ws, title=f"Crash number {i} on save", severity="critical")
    r = ws["pm"].post(url(ws["org"], "bugs/qa-summary/"), {"project": ws["project"]["id"]}, format="json")
    assert r.status_code == 200, r.content
    data = r.json()
    assert data["facts"]["open"] == 3 and data["facts"]["open_by_severity"]["critical"] == 3
    assert data["facts"]["unassigned_open"] == 3
    assert "3 critical" in data["summary"]
    stats = ws["pm"].get(url(ws["org"], "bugs/stats/")).json()
    assert stats["open"] == 3 and stats["by_status"]["open"] == 3


def test_delete_needs_manage(ws):
    bug = report(ws["dev"], ws).json()
    burl = url(ws["org"], f"bugs/{bug['id']}/")
    assert ws["dev"].delete(burl).status_code == 403
    assert ws["owner"].delete(burl).status_code == 204
    assert BugReport.all_objects.get(pk=bug["id"]).deleted_at is not None
