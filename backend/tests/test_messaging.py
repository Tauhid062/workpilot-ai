"""Phase 6: project messages between the team and clients."""
import pytest

from apps.core import rbac
from apps.notifications.models import Notification
from apps.organizations.models import OrganizationMembership
from apps.organizations.services import system_role

pytestmark = pytest.mark.django_db


def url(org, path):
    return f"/api/v1/organizations/{org.id}/{path}"


@pytest.fixture
def ws(company, auth_client, make_user):
    org, people = company
    owner = auth_client(people["owner"], org)
    other_user = make_user("other-client@acme.test", full_name="Other Client")
    OrganizationMembership.objects.create(organization=org, user=other_user, role=system_role(rbac.CLIENT))
    mine = owner.post(url(org, "clients/"), {"name": "Greenleaf", "portal_user_ids": [str(people[rbac.CLIENT].id)]}).json()
    theirs = owner.post(url(org, "clients/"), {"name": "Orbit", "portal_user_ids": [str(other_user.id)]}).json()
    p1 = owner.post(url(org, "projects/"), {"name": "Store", "client": mine["id"],
                                            "lead": str(people[rbac.PROJECT_MANAGER].id)}).json()
    p2 = owner.post(url(org, "projects/"), {"name": "Orbit app", "client": theirs["id"]}).json()
    return {"org": org, "people": people, "owner": owner, "p1": p1, "p2": p2,
            "pm": auth_client(people[rbac.PROJECT_MANAGER], org), "client": auth_client(people[rbac.CLIENT], org),
            "other": auth_client(other_user, org)}


def test_client_and_team_talk_and_clients_stay_apart(ws):
    org = ws["org"]
    r = ws["client"].post(url(org, "message-threads/"), {"project": ws["p1"]["id"], "subject": "Logo", "body": "New logo?"},
                          format="json")
    assert r.status_code == 201, r.content
    thread = r.json()
    assert Notification.objects.filter(user=ws["people"][rbac.PROJECT_MANAGER], kind="message").exists()
    # The PM sees one unread message and answers.
    listed = ws["pm"].get(url(org, "message-threads/")).json()["results"]
    assert listed[0]["unread_count"] == 1 and ws["pm"].get(url(org, "message-threads/unread/")).json()["unread"] == 1
    msgs = ws["pm"].get(url(org, f"message-threads/{thread['id']}/messages/")).json()
    assert msgs[0]["author_is_client"] is True and msgs[0]["is_mine"] is False
    assert ws["pm"].get(url(org, "message-threads/unread/")).json()["unread"] == 0
    reply = ws["pm"].post(url(org, f"message-threads/{thread['id']}/messages/"), {"body": "Yes, Friday."}, format="json")
    assert reply.status_code == 201
    assert Notification.objects.filter(user=ws["people"][rbac.CLIENT], kind="message", title__contains="Logo").exists()
    # Another client can't see it or post to it, or start one on a project that isn't theirs.
    assert ws["other"].get(url(org, "message-threads/")).json()["count"] == 0
    assert ws["other"].get(url(org, f"message-threads/{thread['id']}/messages/")).status_code == 404
    assert ws["other"].post(url(org, f"message-threads/{thread['id']}/messages/"), {"body": "hi"}, format="json").status_code == 404
    assert ws["client"].post(url(org, "message-threads/"), {"project": ws["p2"]["id"], "subject": "x", "body": "y"},
                             format="json").status_code == 404


def test_empty_message_refused(ws):
    r = ws["client"].post(url(ws["org"], "message-threads/"), {"project": ws["p1"]["id"], "subject": "x", "body": "   "},
                          format="json")
    assert r.status_code == 400
