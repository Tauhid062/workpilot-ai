import pytest

from apps.clients.models import Client
from apps.core import rbac
from apps.organizations.models import OrganizationMembership
from apps.organizations.services import system_role
from apps.projects.models import ActivityLog, Task

pytestmark = pytest.mark.django_db


def url(org, path):
    return f"/api/v1/organizations/{org.id}/{path}"


@pytest.fixture
def setup(company, make_user, auth_client):
    org, people = company
    owner = auth_client(people["owner"], org)
    # A second client person, with their own client account.
    other_client_user = make_user("client2@acme.test", full_name="Other Client")
    OrganizationMembership.objects.create(organization=org, user=other_client_user, role=system_role(rbac.CLIENT))
    c1 = owner.post(
        url(org, "clients/"), {"name": "Greenleaf", "portal_user_ids": [str(people[rbac.CLIENT].id)]}
    ).json()
    c2 = owner.post(url(org, "clients/"), {"name": "MediSync", "portal_user_ids": [str(other_client_user.id)]}).json()
    p1 = owner.post(
        url(org, "projects/"),
        {
            "name": "Greenleaf Storefront",
            "client": c1["id"],
            "lead": str(people[rbac.PROJECT_MANAGER].id),
            "member_ids": [str(people[rbac.DEVELOPER].id)],
            "budget": "12000.00",
        },
    ).json()
    p2 = owner.post(url(org, "projects/"), {"name": "MediSync Portal", "client": c2["id"]}).json()
    return {
        "org": org,
        "people": people,
        "other_client": other_client_user,
        "owner": owner,
        "c1": c1,
        "c2": c2,
        "p1": p1,
        "p2": p2,
    }


def test_project_create_suggests_key_and_numbers_tasks(setup):
    org, owner, p1 = setup["org"], setup["owner"], setup["p1"]
    assert p1["key"] == "GS"
    assert p1["can_manage"] is True
    t1 = owner.post(url(org, "tasks/"), {"project": p1["id"], "title": "Build cart"}).json()
    t2 = owner.post(url(org, "tasks/"), {"project": p1["id"], "title": "Checkout"}).json()
    assert (t1["code"], t2["code"]) == ("GS-1", "GS-2")
    detail = owner.get(url(org, f"projects/{p1['id']}/")).json()
    assert detail["task_count"] == 2 and detail["progress"] == 0


def test_duplicate_key_is_rejected(setup):
    r = setup["owner"].post(url(setup["org"], "projects/"), {"name": "Another", "key": "GS"})
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "duplicate_key"


def test_developer_sees_only_member_projects(setup, auth_client):
    org, dev = setup["org"], auth_client(setup["people"][rbac.DEVELOPER], setup["org"])
    names = [p["name"] for p in dev.get(url(org, "projects/")).json()["results"]]
    assert names == ["Greenleaf Storefront"]
    assert dev.get(url(org, f"projects/{setup['p2']['id']}/")).status_code == 404
    assert dev.post(url(org, "tasks/"), {"project": setup["p2"]["id"], "title": "x"}).status_code == 400


def test_pm_sees_projects_they_lead_but_not_others(setup, auth_client):
    org = setup["org"]
    pm = auth_client(setup["people"][rbac.PROJECT_MANAGER], org)
    names = [p["name"] for p in pm.get(url(org, "projects/")).json()["results"]]
    assert names == ["Greenleaf Storefront"]


def test_assignee_can_move_but_not_retitle(setup, auth_client):
    org, owner, people = setup["org"], setup["owner"], setup["people"]
    dev_user = people[rbac.DEVELOPER]
    dev = auth_client(dev_user, org)
    mine = owner.post(
        url(org, "tasks/"), {"project": setup["p1"]["id"], "title": "Mine", "assignee": str(dev_user.id)}
    ).json()
    theirs = owner.post(url(org, "tasks/"), {"project": setup["p1"]["id"], "title": "Not mine"}).json()

    assert dev.patch(url(org, f"tasks/{mine['id']}/"), {"status": "in_progress"}).status_code == 200
    r = dev.patch(url(org, f"tasks/{mine['id']}/"), {"title": "Renamed"})
    assert r.status_code == 403
    assert dev.patch(url(org, f"tasks/{theirs['id']}/"), {"status": "done"}).status_code == 403
    assert dev.post(url(org, f"tasks/{theirs['id']}/move/"), {"status": "done"}).status_code == 403
    assert dev.delete(url(org, f"tasks/{mine['id']}/")).status_code == 403
    assert dev.get(url(org, f"tasks/{mine['id']}/")).json()["editable_fields"] == [
        "description",
        "estimate_hours",
        "start_date",
        "status",
    ]


def test_move_places_card_between_neighbours_and_logs_history(setup):
    org, owner, pid = setup["org"], setup["owner"], setup["p1"]["id"]
    a, b, c = (owner.post(url(org, "tasks/"), {"project": pid, "title": t}).json() for t in "abc")
    # Move c to the top of "todo", then between a and b.
    r = owner.post(url(org, f"tasks/{c['id']}/move/"), {"status": "todo", "before_id": a["id"]})
    assert r.status_code == 200
    order = [t["title"] for t in owner.get(url(org, f"tasks/?project={pid}&status=todo")).json()["results"]]
    assert order == ["c", "a", "b"]
    owner.post(url(org, f"tasks/{c['id']}/move/"), {"status": "todo", "after_id": a["id"], "before_id": b["id"]})
    order = [t["title"] for t in owner.get(url(org, f"tasks/?project={pid}&status=todo")).json()["results"]]
    assert order == ["a", "c", "b"]
    # Moving to a new column records a status change.
    owner.post(url(org, f"tasks/{c['id']}/move/"), {"status": "review"})
    history = owner.get(url(org, f"tasks/{c['id']}/activity/")).json()
    assert any(h["field"] == "status" and h["to_value"] == "In review" for h in history)
    bad = owner.post(url(org, f"tasks/{c['id']}/move/"), {"status": "done", "after_id": a["id"]})
    assert bad.status_code == 400


def test_done_sets_completed_at(setup):
    org, owner = setup["org"], setup["owner"]
    t = owner.post(url(org, "tasks/"), {"project": setup["p1"]["id"], "title": "Ship"}).json()
    done = owner.patch(url(org, f"tasks/{t['id']}/"), {"status": "done"}).json()
    assert done["completed_at"] is not None
    again = owner.patch(url(org, f"tasks/{t['id']}/"), {"status": "todo"}).json()
    assert again["completed_at"] is None


def test_subtasks_and_comments(setup, auth_client):
    org, owner, people = setup["org"], setup["owner"], setup["people"]
    dev = auth_client(people[rbac.DEVELOPER], org)
    t = owner.post(
        url(org, "tasks/"),
        {"project": setup["p1"]["id"], "title": "QA", "assignee": str(people[rbac.DEVELOPER].id)},
    ).json()
    sub = dev.post(url(org, f"tasks/{t['id']}/subtasks/"), {"title": "Write tests"}).json()
    assert dev.patch(url(org, f"subtasks/{sub['id']}/"), {"is_done": True}).json()["is_done"] is True
    task = owner.get(url(org, f"tasks/{t['id']}/")).json()
    assert (task["subtask_count"], task["subtask_done"]) == (1, 1)

    c = dev.post(url(org, f"tasks/{t['id']}/comments/"), {"body": "On it"}).json()
    assert owner.patch(url(org, f"comments/{c['id']}/"), {"body": "hijack"}).status_code == 403
    assert dev.patch(url(org, f"comments/{c['id']}/"), {"body": "On it today"}).json()["edited_at"]
    assert dev.post(url(org, f"tasks/{t['id']}/comments/"), {"body": "  "}).status_code == 400


def test_client_sees_only_their_projects_and_no_internal_data(setup, auth_client):
    org, owner, people = setup["org"], setup["owner"], setup["people"]
    client = auth_client(people[rbac.CLIENT], org)
    listed = client.get(url(org, "projects/")).json()["results"]
    assert [p["name"] for p in listed] == ["Greenleaf Storefront"]
    assert "budget" not in listed[0]
    assert client.get(url(org, f"projects/{setup['p2']['id']}/")).status_code == 404

    t = owner.post(url(org, "tasks/"), {"project": setup["p1"]["id"], "title": "Design"}).json()
    hidden = owner.post(url(org, "tasks/"), {"project": setup["p2"]["id"], "title": "Secret"}).json()
    owner.post(url(org, f"tasks/{t['id']}/comments/"), {"body": "Margin is thin", "is_internal": True})
    owner.post(url(org, f"tasks/{t['id']}/comments/"), {"body": "Mockups attached"})

    assert client.get(url(org, f"tasks/{hidden['id']}/")).status_code == 404
    bodies = [c["body"] for c in client.get(url(org, f"tasks/{t['id']}/comments/")).json()]
    assert bodies == ["Mockups attached"]
    assert client.get(url(org, f"tasks/{t['id']}/")).json()["comment_count"] == 1
    # Budget changes are internal history.
    owner.patch(url(org, f"projects/{setup['p1']['id']}/"), {"budget": "15000.00"})
    feed = client.get(url(org, f"projects/{setup['p1']['id']}/activity/")).json()["results"]
    assert not any(a["field"] == "budget" for a in feed)

    # A client's comment is never internal; they can't create or edit tasks.
    mine = client.post(url(org, f"tasks/{t['id']}/comments/"), {"body": "Looks good", "is_internal": True}).json()
    assert mine["is_internal"] is False
    assert client.post(url(org, "tasks/"), {"project": setup["p1"]["id"], "title": "x"}).status_code == 403
    assert client.patch(url(org, f"tasks/{t['id']}/"), {"status": "done"}).status_code == 403
    assert client.get(url(org, "clients/")).status_code == 403


def test_other_workspace_cannot_reach_projects_or_link_clients(setup, other_company, auth_client):
    org = setup["org"]
    other_org, other_owner = other_company
    outsider = auth_client(other_owner, other_org)
    assert outsider.get(url(org, "projects/")).status_code == 404
    assert outsider.get(url(org, f"tasks/?project={setup['p1']['id']}")).status_code == 404
    # Pointing your own project at someone else's client fails validation.
    r = outsider.post(url(other_org, "projects/"), {"name": "Steal", "client": setup["c1"]["id"]})
    assert r.status_code == 400
    r = outsider.post(url(other_org, "projects/"), {"name": "Steal", "lead": str(setup["people"]["owner"].id)})
    assert r.status_code == 400


def test_portal_users_must_be_client_members(setup):
    org, owner, people = setup["org"], setup["owner"], setup["people"]
    r = owner.patch(url(org, f"clients/{setup['c1']['id']}/"), {"portal_user_ids": [str(people[rbac.DEVELOPER].id)]})
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "not_client_member"


def test_milestones_need_permission(setup, auth_client):
    org, people = setup["org"], setup["people"]
    pm = auth_client(people[rbac.PROJECT_MANAGER], org)
    dev = auth_client(people[rbac.DEVELOPER], org)
    body = {"project": setup["p1"]["id"], "title": "Beta", "due_date": "2027-02-01"}
    assert pm.post(url(org, "milestones/"), body).status_code == 201
    assert dev.post(url(org, "milestones/"), body).status_code == 403
    # PM can't add milestones to a project they can't see.
    assert pm.post(url(org, "milestones/"), {**body, "project": setup["p2"]["id"]}).status_code == 400


def test_client_requests(setup, auth_client):
    org, owner, people = setup["org"], setup["owner"], setup["people"]
    client = auth_client(people[rbac.CLIENT], org)
    other = auth_client(setup["other_client"], org)
    r = client.post(url(org, "client-requests/"), {"client": setup["c1"]["id"], "title": "Add Apple Pay"})
    assert r.status_code == 201
    # Can't file a request as someone else's account.
    r2 = client.post(url(org, "client-requests/"), {"client": setup["c2"]["id"], "title": "Sneaky"})
    assert r2.status_code == 403
    assert other.get(url(org, "client-requests/")).json()["count"] == 0
    rid = r.json()["id"]
    assert client.post(url(org, f"client-requests/{rid}/answer/"), {"status": "accepted"}).status_code == 403
    ans = owner.post(url(org, f"client-requests/{rid}/answer/"), {"status": "accepted", "response": "Next sprint"})
    assert ans.json()["status"] == "accepted"
    assert owner.post(url(org, f"client-requests/{rid}/answer/"), {"status": "declined"}).status_code == 400


def test_portal_and_dashboard(setup, auth_client):
    org, owner, people = setup["org"], setup["owner"], setup["people"]
    client = auth_client(people[rbac.CLIENT], org)
    dev = auth_client(people[rbac.DEVELOPER], org)
    owner.post(
        url(org, "tasks/"),
        {
            "project": setup["p1"]["id"],
            "title": "Late one",
            "assignee": str(people[rbac.DEVELOPER].id),
            "due_date": "2020-01-01",
            "estimate_hours": "6",
        },
    )
    portal = client.get(url(org, "portal/")).json()
    assert [p["name"] for p in portal["projects"]] == ["Greenleaf Storefront"]
    assert owner.get(url(org, "portal/")).status_code == 403

    d = dev.get(url(org, "dashboard/")).json()
    assert d["stats"]["my_open_tasks"] == 1 and d["stats"]["my_overdue_tasks"] == 1
    assert "workload" not in d
    od = owner.get(url(org, "dashboard/")).json()
    assert od["stats"]["total_projects"] == 2 and od["stats"]["active_clients"] == 2
    dev_row = next(r for r in od["workload"] if r["user"]["email"] == "developer@acme.test")
    assert dev_row["open_hours"] == 6.0 and dev_row["overdue"] == 1
    assert client.get(url(org, "dashboard/")).json()["stats"]["total_projects"] == 1
    assert client.get(url(org, "workload/")).status_code == 403


def test_member_skills(setup, auth_client):
    org, people = setup["org"], setup["people"]
    dev_user = people[rbac.DEVELOPER]
    dev = auth_client(dev_user, org)
    mine = OrganizationMembership.objects.get(organization=org, user=dev_user)
    pm_m = OrganizationMembership.objects.get(organization=org, user=people[rbac.PROJECT_MANAGER])
    r = dev.patch(url(org, f"workload/{mine.id}/"), {"skills": ["React", "react", " Django "]})
    assert r.json()["skills"] == ["React", "Django"]
    assert dev.patch(url(org, f"workload/{pm_m.id}/"), {"skills": ["x"]}).status_code == 403
    rows = dev.get(url(org, "workload/")).json()
    assert all(r["role"] != rbac.CLIENT for r in rows)


def test_deleting_project_hides_its_tasks(setup):
    org, owner = setup["org"], setup["owner"]
    t = owner.post(url(org, "tasks/"), {"project": setup["p1"]["id"], "title": "gone"}).json()
    assert owner.delete(url(org, f"projects/{setup['p1']['id']}/")).status_code == 204
    assert owner.get(url(org, f"tasks/{t['id']}/")).status_code == 404
    assert Task.all_objects.filter(pk=t["id"]).exists()
    assert Client.objects.filter(pk=setup["c1"]["id"]).exists()
    assert ActivityLog.objects.filter(verb="project.created").count() == 2
