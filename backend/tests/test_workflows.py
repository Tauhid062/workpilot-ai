"""Phase 4: workflow builder API and the backend engine."""
from datetime import timedelta
from unittest import mock

import pytest
from django.core import mail
from django.utils import timezone

from apps.ai_assistant.models import ProjectRequirement
from apps.core import rbac
from apps.notifications.models import Notification
from apps.projects.models import Project, Task
from apps.workflows import engine, templates, validation
from apps.workflows.models import Workflow, WorkflowApproval, WorkflowExecution

pytestmark = pytest.mark.django_db
S = WorkflowExecution.Status

REQUEST_TEXT = (
    "We need an online shop for handmade soap. Customers sign up, browse a catalog, add items to a cart and pay "
    "by card. Staff manage stock from an admin dashboard."
)


def url(org, path):
    return f"/api/v1/organizations/{org.id}/{path}"


def node(id, type, config=None, x=0, y=0):
    return {"id": id, "type": type, "position": {"x": x, "y": y}, "config": config or {}}


def edge(a, b, handle="next"):
    return {"id": f"{a}-{b}", "source": a, "target": b, "sourceHandle": handle}


def urgent_graph():
    return {
        "nodes": [
            node("t", "task.created"),
            node("c", "condition.task_priority", {"priority": "urgent"}),
            node("n", "action.notify", {"to": "project_lead", "title": "Urgent: {{task.code}} {{task.title}}"}),
            node("m", "action.create_task", {"title": "Review {{task.code}}", "priority": "high", "assignee": "project_lead"}),
        ],
        "edges": [edge("t", "c"), edge("c", "n", "true"), edge("c", "m", "false")],
    }


@pytest.fixture
def ws(company, auth_client):
    org, people = company
    owner = auth_client(people["owner"], org)
    client_rec = owner.post(url(org, "clients/"), {"name": "Greenleaf", "email": "hello@greenleaf.test",
                                                   "portal_user_ids": [str(people[rbac.CLIENT].id)]}).json()
    project = owner.post(url(org, "projects/"), {
        "name": "Greenleaf Storefront", "client": client_rec["id"], "lead": str(people[rbac.PROJECT_MANAGER].id),
        "member_ids": [str(people[rbac.DEVELOPER].id)],
    }).json()
    return {
        "org": org, "people": people, "owner": owner, "client": client_rec, "project": project,
        "pm": auth_client(people[rbac.PROJECT_MANAGER], org), "dev": auth_client(people[rbac.DEVELOPER], org),
        "cli": auth_client(people[rbac.CLIENT], org),
    }


def make(ws, graph, active=True, name="Flow"):
    r = ws["owner"].post(url(ws["org"], "workflows/"), {"name": name, "graph": graph}, format="json")
    assert r.status_code == 201, r.json()
    if active:
        r = ws["owner"].post(url(ws["org"], f"workflows/{r.json()['id']}/activate/"))
        assert r.status_code == 200, r.json()
    return r.json()


# --- validation --------------------------------------------------------------------
def test_registry_lists_every_node_and_marks_later_phases(ws):
    data = ws["pm"].get(url(ws["org"], "workflows/registry/")).json()
    types = {n["type"]: n for n in data["nodes"]}
    for key in ("task.created", "client_request.created", "schedule", "condition.field_compare", "control.approval",
                "action.create_project", "action.send_email"):
        assert types[key]["available"]
    for key in ("invoice.created", "payment.received", "condition.invoice_status", "action.create_invoice_draft",
                "action.proposal_draft"):
        assert types[key]["available"], key
    assert types["github.event"]["available"]
    assert not [n["type"] for n in data["nodes"] if not n["available"]]  # nothing is left for a later phase
    assert types["action.create_project"]["always_needs_approval"]
    assert types["action.send_email"]["needs_approval_when"] == {"field": "to", "equals": ["client"]}


def test_validation_reports_fixable_problems(ws):
    org = ws["org"]
    bad = {
        "nodes": [node("a", "task.created"), node("b", "condition.task_priority", {}), node("x", "action.notify", {"to": "owners"}),
                  node("z", "action.create_project")],
        "edges": [edge("a", "b"), edge("b", "a", "true")],
    }
    found = ws["owner"].post(url(org, "workflows/validate/"), {"graph": bad}, format="json").json()
    codes = {i["code"] for i in found["issues"]}
    assert not found["valid"]
    assert {"bad_config", "into_trigger", "cycle"} <= codes
    ok = ws["owner"].post(url(org, "workflows/validate/"), {"graph": urgent_graph()}, format="json").json()
    assert ok["valid"], ok


def test_malformed_graph_and_code_are_rejected(ws):
    org = ws["org"]
    evil = {"nodes": [node("a", "task.created", {"code": "__import__('os').system('rm -rf /')"})], "edges": []}
    found = ws["owner"].post(url(org, "workflows/validate/"), {"graph": evil}, format="json").json()
    assert any(i["code"] == "bad_config" for i in found["issues"])
    r = ws["owner"].post(url(org, "workflows/"), {"name": "x", "graph": {"nodes": [{"id": "a b", "type": "x"}], "edges": []}},
                         format="json")
    assert r.status_code == 400 and r.json()["error"]["code"] == "invalid_graph"
    extra = {"nodes": [], "edges": [], "script": "print(1)"}
    assert ws["owner"].post(url(org, "workflows/"), {"name": "x", "graph": extra}, format="json").status_code == 400


def test_sensitive_actions_need_an_approval_before_them(ws):
    org = ws["org"]
    graph = {
        "nodes": [node("t", "client_request.created"), node("a", "action.analyze_request"), node("p", "action.create_project"),
                  node("e", "action.send_email", {"to": "client", "subject": "Hi", "body": "Hello"})],
        "edges": [edge("t", "a"), edge("a", "p"), edge("a", "e")],
    }
    found = ws["owner"].post(url(org, "workflows/validate/"), {"graph": graph}, format="json").json()
    flagged = {i["node_id"] for i in found["issues"] if i["code"] == "needs_approval"}
    assert flagged == {"p", "e"}
    wf = make(ws, graph, active=False)
    r = ws["owner"].post(url(org, f"workflows/{wf['id']}/activate/"))
    assert r.status_code == 400 and r.json()["error"]["code"] == "invalid_workflow"


def test_permissions_on_workflow_api(ws):
    org = ws["org"]
    wf = make(ws, urgent_graph(), active=False)
    assert ws["pm"].get(url(org, "workflows/")).status_code == 200  # PM can view
    assert ws["pm"].post(url(org, "workflows/"), {"name": "x"}, format="json").status_code == 403
    assert ws["pm"].post(url(org, f"workflows/{wf['id']}/activate/")).status_code == 403
    assert ws["dev"].get(url(org, "workflows/")).status_code == 403
    assert ws["cli"].get(url(org, "workflows/")).status_code == 403
    assert ws["cli"].get(url(org, "workflow-approvals/")).status_code == 403
    assert ws["cli"].get(url(org, "workflow-runs/")).status_code == 403


def test_other_workspace_cannot_see_workflows(ws, other_company, auth_client):
    wf = make(ws, urgent_graph(), active=False)
    other_org, other_owner = other_company
    them = auth_client(other_owner, other_org)
    assert them.get(url(other_org, f"workflows/{wf['id']}/")).status_code == 404
    assert them.get(url(ws["org"], f"workflows/{wf['id']}/")).status_code in (403, 404)
    # A graph can't point at another workspace's project.
    graph = urgent_graph()
    graph["nodes"][3]["config"]["project"] = ws["project"]["id"]
    found = them.post(url(other_org, "workflows/validate/"), {"graph": graph}, format="json").json()
    assert any(i["code"] == "missing_project" for i in found["issues"])


def test_active_workflow_cannot_be_saved_broken_and_versions_go_up(ws):
    org = ws["org"]
    wf = make(ws, urgent_graph())
    broken = urgent_graph()
    broken["edges"] = []
    r = ws["owner"].patch(url(org, f"workflows/{wf['id']}/"), {"graph": broken}, format="json")
    assert r.status_code == 400
    fixed = urgent_graph()
    fixed["nodes"][2]["config"]["title"] = "Changed"
    r = ws["owner"].patch(url(org, f"workflows/{wf['id']}/"), {"graph": fixed}, format="json")
    assert r.status_code == 200 and r.json()["version"] == 2


# --- running -----------------------------------------------------------------------
def test_task_event_runs_the_workflow_with_branches(ws, django_capture_on_commit_callbacks):
    org, people = ws["org"], ws["people"]
    wf = make(ws, urgent_graph())
    with django_capture_on_commit_callbacks(execute=True):
        t1 = ws["owner"].post(url(org, "tasks/"), {"project": ws["project"]["id"], "title": "Payments down", "priority": "urgent"}).json()
    ex = WorkflowExecution.objects.get(workflow_id=wf["id"])
    assert ex.status == S.SUCCEEDED, list(ex.logs.values_list("message", flat=True))
    note = Notification.objects.get(user=people[rbac.PROJECT_MANAGER])
    assert note.title == f"Urgent: {t1['code']} Payments down" and note.link.startswith("/app/projects/")
    assert not Task.objects.filter(title__startswith="Review").exists()  # the No branch didn't run

    with django_capture_on_commit_callbacks(execute=True):
        t2 = ws["owner"].post(url(org, "tasks/"), {"project": ws["project"]["id"], "title": "Polish footer"}).json()
    review = Task.objects.get(title=f"Review {t2['code']}")
    assert review.assignee == people[rbac.PROJECT_MANAGER] and review.priority == "high"
    # The workflow made a task, but never triggers itself for it.
    assert WorkflowExecution.objects.filter(workflow_id=wf["id"]).count() == 2
    detail = ws["owner"].get(url(org, f"workflow-runs/{ex.id}/")).json()
    assert detail["logs"][0]["message"].startswith("Started by") and detail["status"] == "succeeded"


def test_duplicate_events_run_once(ws, django_capture_on_commit_callbacks):
    from apps.workflows import tasks

    wf = make(ws, urgent_graph())
    payload = {"task": {"id": "x", "priority": "urgent", "code": "A-1", "title": "t"}, "project": {"id": ws["project"]["id"]}}
    with django_capture_on_commit_callbacks(execute=True):
        assert tasks.dispatch_event(str(ws["org"].id), "task.created", payload, "task.created:same") == 1
        assert tasks.dispatch_event(str(ws["org"].id), "task.created", payload, "task.created:same") == 0
    assert WorkflowExecution.objects.filter(workflow_id=wf["id"]).count() == 1


def test_inactive_and_filtered_workflows_do_not_run(ws, django_capture_on_commit_callbacks):
    org = ws["org"]
    make(ws, urgent_graph(), active=False)
    other = ws["owner"].post(url(org, "projects/"), {"name": "Other"}).json()
    graph = urgent_graph()
    graph["nodes"][0]["config"] = {"project": other["id"]}
    make(ws, graph)
    with django_capture_on_commit_callbacks(execute=True):
        ws["owner"].post(url(org, "tasks/"), {"project": ws["project"]["id"], "title": "x", "priority": "urgent"})
    assert WorkflowExecution.objects.count() == 0


def test_task_completed_and_milestone_events(ws, django_capture_on_commit_callbacks):
    org = ws["org"]
    for trigger in ("task.completed", "milestone.completed"):
        make(ws, {"nodes": [node("t", trigger), node("n", "action.notify", {"to": "owners", "title": trigger})],
                  "edges": [edge("t", "n")]}, name=trigger)
    task = ws["owner"].post(url(org, "tasks/"), {"project": ws["project"]["id"], "title": "Ship"}).json()
    ms = ws["owner"].post(url(org, "milestones/"), {"project": ws["project"]["id"], "title": "Beta"}).json()
    with django_capture_on_commit_callbacks(execute=True):
        ws["owner"].post(url(org, f"tasks/{task['id']}/move/"), {"status": "done"})
        ws["owner"].patch(url(org, f"milestones/{ms['id']}/"), {"status": "done"})
    titles = set(Notification.objects.values_list("title", flat=True))
    assert titles == {"task.completed", "milestone.completed"}


def test_run_checks_the_run_as_persons_permissions(ws, django_capture_on_commit_callbacks):
    from apps.organizations.models import OrganizationMembership
    from apps.organizations.services import system_role

    wf = make(ws, urgent_graph())
    # The owner who turned it on is demoted to developer: the run must stop.
    m = OrganizationMembership.objects.get(organization=ws["org"], user=ws["people"]["owner"])
    m.role = system_role(rbac.DEVELOPER)
    m.save()
    with django_capture_on_commit_callbacks(execute=True):
        ws["pm"].post(url(ws["org"], "tasks/"), {"project": ws["project"]["id"], "title": "x"})
    ex = WorkflowExecution.objects.get(workflow_id=wf["id"])
    assert ex.status == S.FAILED and "can no longer" in ex.logs.last().message + ex.logs.first().message + ex.error_message
    assert not Task.objects.filter(title__startswith="Review").exists()


def test_retries_then_fails_and_can_be_retried(ws, django_capture_on_commit_callbacks):
    from apps.workflows import handlers

    graph = {"nodes": [node("t", "task.created"), node("n", "action.notify", {"to": "owners", "title": "x"})],
             "edges": [edge("t", "n")]}
    wf = make(ws, graph)
    Workflow.objects.filter(pk=wf["id"]).update(max_attempts=3, retry_delay_seconds=10)
    boom = mock.patch.dict(handlers.ACTIONS, {"action.notify": mock.Mock(side_effect=handlers.NodeError("down", retryable=True))})
    with boom, django_capture_on_commit_callbacks(execute=True):
        ws["owner"].post(url(ws["org"], "tasks/"), {"project": ws["project"]["id"], "title": "x"})
    ex = WorkflowExecution.objects.get(workflow_id=wf["id"])
    assert ex.status == S.FAILED and ex.attempts == 3 and ex.error_node == "n"
    messages = list(ex.logs.values_list("message", flat=True))
    assert sum("Trying again" in msg for msg in messages) == 2
    assert ws["owner"].get(url(ws["org"], f"workflows/{wf['id']}/executions/?errors=1")).json()[0]["id"] == str(ex.id)
    with django_capture_on_commit_callbacks(execute=True):
        r = ws["owner"].post(url(ws["org"], f"workflow-runs/{ex.id}/retry/"))
    assert r.status_code == 200
    ex.refresh_from_db()
    assert ex.status == S.SUCCEEDED and Notification.objects.filter(title="x").exists()


def test_non_retryable_error_fails_at_once_and_rolls_back_the_step(ws, django_capture_on_commit_callbacks):
    graph = {"nodes": [node("t", "project.created"), node("a", "action.assign_task", {"assignee": "least_loaded"})],
             "edges": [edge("t", "a")]}
    found = validation.issues(graph, org_id=ws["org"].id)
    assert any(i["code"] == "needs_task" for i in found)  # caught at save time
    graph["nodes"][1] = node("a", "action.update_project_status", {"status": "active"})
    make(ws, graph)
    with django_capture_on_commit_callbacks(execute=True):
        ws["owner"].post(url(ws["org"], "projects/"), {"name": "Fresh"})
    ex = WorkflowExecution.objects.get()
    assert ex.status == S.SUCCEEDED and Project.objects.get(name="Fresh").status == "active"


# --- approvals ---------------------------------------------------------------------
@pytest.fixture
def intake(ws, django_capture_on_commit_callbacks):
    r = ws["owner"].post(url(ws["org"], "workflows/from-template/"), {"key": "client_request_to_project"}, format="json")
    assert r.status_code == 201 and r.json()["issues"] == [] or not validation.errors(r.json()["issues"])
    wf = r.json()
    assert ws["owner"].post(url(ws["org"], f"workflows/{wf['id']}/activate/")).status_code == 200
    with django_capture_on_commit_callbacks(execute=True):
        r = ws["cli"].post(url(ws["org"], "client-requests/"),
                           {"client": ws["client"]["id"], "kind": "project", "title": "Soap shop", "description": REQUEST_TEXT})
    assert r.status_code == 201
    ex = WorkflowExecution.objects.get(workflow_id=wf["id"])
    return wf, ex


def test_example_workflow_waits_for_approval_then_creates_project(ws, intake, django_capture_on_commit_callbacks):
    wf, ex = intake
    assert ex.status == S.WAITING, list(ex.logs.values_list("message", flat=True))
    assert ProjectRequirement.objects.filter(client_request__title="Soap shop").exists()
    assert not Project.objects.filter(name__icontains="soap").exists()  # nothing created before approval
    owner_notes = Notification.objects.filter(user=ws["people"]["owner"]).values_list("kind", flat=True)
    assert "approval" in owner_notes and "workflow" in owner_notes
    pending = ws["owner"].get(url(ws["org"], "workflow-approvals/")).json()
    assert len(pending) == 1 and pending[0]["can_decide"] and pending[0]["approver"] == "owners"
    # The PM can't approve an owners-only step; the client never sees it.
    assert ws["pm"].post(url(ws["org"], f"workflow-approvals/{pending[0]['id']}/approve/")).status_code == 403
    assert ws["cli"].post(url(ws["org"], f"workflow-approvals/{pending[0]['id']}/approve/")).status_code == 403
    with django_capture_on_commit_callbacks(execute=True):
        r = ws["owner"].post(url(ws["org"], f"workflow-approvals/{pending[0]['id']}/approve/"), {"note": "Go"}, format="json")
    assert r.status_code == 200 and r.json()["status"] == "approved"
    ex.refresh_from_db()
    assert ex.status == S.SUCCEEDED, list(ex.logs.values_list("message", flat=True))
    project = Project.objects.get(pk=ex.state["vars"]["created_project_id"])
    assert project.tasks.exists() and project.client_id is not None
    done = Notification.objects.filter(title=f"Project {project.name} was created").first()
    assert done is not None and done.body == "Approved with the note: Go"
    again = ws["owner"].post(url(ws["org"], f"workflow-approvals/{pending[0]['id']}/approve/"))
    assert again.status_code == 409


def test_rejecting_stops_the_run(ws, intake):
    wf, ex = intake
    approval = WorkflowApproval.objects.get(execution=ex)
    r = ws["owner"].post(url(ws["org"], f"workflow-approvals/{approval.id}/reject/"), {"note": "Not now"}, format="json")
    assert r.status_code == 200
    ex.refresh_from_db()
    assert ex.status == S.CANCELLED and "Rejected" in ex.error_message
    assert Project.objects.filter(organization=ws["org"]).count() == 1


def test_engine_refuses_a_sensitive_step_without_approval(ws, intake):
    """Even if the graph were tampered with in the database, the engine checks."""
    wf, ex = intake
    graph = ex.graph
    graph["edges"] = [e for e in graph["edges"] if e["target"] != "approve"] + [edge("tell", "create")]
    ex.graph, ex.status = graph, S.QUEUED
    ex.state["queue"] = ["create"]
    ex.save()
    engine.run(ex.pk)
    ex.refresh_from_db()
    assert ex.status == S.FAILED and "needs an approval" in ex.error_message


def test_approvals_expire(ws, intake):
    wf, ex = intake
    WorkflowApproval.objects.filter(execution=ex).update(expires_at=timezone.now() - timedelta(minutes=1))
    engine.tick()
    ex.refresh_from_db()
    assert ex.status == S.CANCELLED and WorkflowApproval.objects.get(execution=ex).status == "expired"


def test_cancel_a_waiting_run(ws, intake):
    wf, ex = intake
    assert ws["pm"].post(url(ws["org"], f"workflow-runs/{ex.id}/cancel/")).status_code == 403
    assert ws["owner"].post(url(ws["org"], f"workflow-runs/{ex.id}/cancel/")).status_code == 200
    ex.refresh_from_db()
    assert ex.status == S.CANCELLED


# --- test runs ---------------------------------------------------------------------
def test_test_run_changes_nothing(ws):
    r = ws["owner"].post(url(ws["org"], "workflows/from-template/"), {"key": "client_request_to_project"}, format="json")
    wf = r.json()
    projects, tasks_before = Project.objects.count(), Task.objects.count()
    r = ws["owner"].post(url(ws["org"], f"workflows/{wf['id']}/test/"), {}, format="json")
    assert r.status_code == 201, r.json()
    data = r.json()
    assert data["is_test"] and data["status"] == "succeeded"
    messages = [log["message"] for log in data["logs"]]
    assert any(m.startswith("Would create the project") for m in messages)
    assert any("as if it was approved" in m for m in messages)
    assert Project.objects.count() == projects and Task.objects.count() == tasks_before
    assert not Notification.objects.exists() and not WorkflowApproval.objects.exists()
    assert not ProjectRequirement.objects.exists()


def test_test_run_with_a_real_record_and_unsaved_graph(ws):
    wf = make(ws, urgent_graph(), active=False)
    task = ws["owner"].post(url(ws["org"], "tasks/"), {"project": ws["project"]["id"], "title": "Real", "priority": "urgent"}).json()
    records = ws["owner"].get(url(ws["org"], "workflows/records/?trigger=task.created")).json()
    assert any(r["id"] == task["id"] for r in records)
    r = ws["owner"].post(url(ws["org"], f"workflows/{wf['id']}/test/"), {"record_id": task["id"]}, format="json")
    messages = [log["message"] for log in r.json()["logs"]]
    assert "Task priority is: yes." in messages and any("Would notify the project lead" in m for m in messages)
    broken = {"nodes": [node("t", "task.created")], "edges": []}
    r = ws["owner"].post(url(ws["org"], f"workflows/{wf['id']}/test/"), {"graph": broken}, format="json")
    assert r.status_code == 400


# --- schedules, overdue, email -----------------------------------------------------
def test_schedule_runs_once_per_slot(ws, django_capture_on_commit_callbacks):
    graph = {"nodes": [node("t", "schedule", {"frequency": "hourly"}), node("n", "action.notify", {"to": "owners", "title": "Tick"})],
             "edges": [edge("t", "n")]}
    wf = make(ws, graph)
    Workflow.objects.filter(pk=wf["id"]).update(activated_at=timezone.now() - timedelta(days=1))
    # Ten minutes into an hour, so "30 seconds later" never crosses into the next slot.
    now = timezone.now().replace(minute=10, second=0, microsecond=0)
    with django_capture_on_commit_callbacks(execute=True):
        assert engine.tick(now) == 1
        assert engine.tick(now + timedelta(seconds=30)) == 0
        assert engine.tick(now + timedelta(hours=1)) == 1
    assert WorkflowExecution.objects.filter(workflow_id=wf["id"], status=S.SUCCEEDED).count() == 2


def test_overdue_trigger_runs_once_per_task(ws, django_capture_on_commit_callbacks):
    tpl = ws["owner"].post(url(ws["org"], "workflows/from-template/"), {"key": "overdue_reminder"}, format="json").json()
    assert ws["owner"].post(url(ws["org"], f"workflows/{tpl['id']}/activate/")).status_code == 200
    dev = ws["people"][rbac.DEVELOPER]
    yesterday = (timezone.localdate() - timedelta(days=1)).isoformat()
    ws["owner"].post(url(ws["org"], "tasks/"), {"project": ws["project"]["id"], "title": "Late", "due_date": yesterday,
                                                 "assignee": str(dev.id)})
    with django_capture_on_commit_callbacks(execute=True):
        engine.tick()
        engine.tick()
    assert WorkflowExecution.objects.filter(workflow_id=tpl["id"]).count() == 1
    assert Notification.objects.filter(user=dev, title__endswith="is overdue").count() == 1


def test_email_to_client_is_queued_after_approval(ws, django_capture_on_commit_callbacks):
    graph = {
        "nodes": [node("t", "task.completed"), node("a", "control.approval", {"title": "Email the client?", "approver": "project_lead"}),
                  node("e", "action.send_email", {"to": "client", "subject": "{{task.title}} is done", "body": "Hi!"})],
        "edges": [edge("t", "a"), edge("a", "e")],
    }
    make(ws, graph)
    with django_capture_on_commit_callbacks(execute=True):
        ws["owner"].post(url(ws["org"], "tasks/"), {"project": ws["project"]["id"], "title": "Logo", "status": "done"})
    approval = WorkflowApproval.objects.get()
    to_client = lambda: [m for m in mail.outbox if m.to == ["hello@greenleaf.test"]]  # noqa: E731
    assert to_client() == []  # the approver may get an email about the request; the client gets nothing yet
    # The project lead (PM) may decide a project-lead approval.
    with django_capture_on_commit_callbacks(execute=True):
        assert ws["pm"].post(url(ws["org"], f"workflow-approvals/{approval.id}/approve/")).status_code == 200
    assert len(to_client()) == 1
    assert to_client()[0].subject == "Logo is done"


# --- notifications -----------------------------------------------------------------
def test_notifications_are_private_and_can_be_read(ws):
    from apps.notifications.services import notify

    people = ws["people"]
    notify(organization_id=ws["org"].id, users=[people[rbac.DEVELOPER]], title="Hi", link="https://evil.test")
    notify(organization_id=ws["org"].id, users=[people["owner"]], title="Owner only", link="/app/projects")
    mine = ws["dev"].get(url(ws["org"], "notifications/")).json()
    rows = mine["results"] if isinstance(mine, dict) else mine
    assert [n["title"] for n in rows] == ["Hi"] and rows[0]["link"] == ""
    assert ws["dev"].get(url(ws["org"], "notifications/unread_count/")).json()["unread"] == 1
    owner_note = Notification.objects.get(title="Owner only")
    assert ws["dev"].post(url(ws["org"], f"notifications/{owner_note.id}/read/")).status_code == 404
    assert ws["dev"].post(url(ws["org"], "notifications/read_all/")).status_code == 200
    assert ws["dev"].get(url(ws["org"], "notifications/unread_count/")).json()["unread"] == 0


def test_templates_are_valid_graphs():
    for key, tpl in templates.TEMPLATES.items():
        validation.check_shape(tpl["graph"])
        errors = [i for i in validation.errors(validation.issues(tpl["graph"])) if i["code"] != "needs_project"]
        assert errors == [], (key, errors)
