"""Phase 5: notification preferences, email, live socket and daily reminders."""
from asgiref.sync import async_to_sync
from datetime import timedelta

import pytest
from asgiref.testing import ApplicationCommunicator
from django.core import mail
from django.utils import timezone

from apps.core import rbac
from apps.notifications import reminders
from apps.notifications.models import Notification, NotificationPreference
from apps.notifications.services import notify

pytestmark = pytest.mark.django_db


class Socket(ApplicationCommunicator):
    """A small websocket test client (channels.testing needs daphne, which we don't ship)."""

    def __init__(self, app, path, origin=b"http://localhost"):
        p, _, q = path.partition("?")
        super().__init__(app, {"type": "websocket", "path": p, "query_string": q.encode(), "headers": [(b"origin", origin)],
                               "subprotocols": []})

    async def connect(self):
        await self.send_input({"type": "websocket.connect"})
        reply = await self.receive_output(2)
        return reply["type"] == "websocket.accept", reply

    async def receive_json_from(self):
        import json

        return json.loads((await self.receive_output(2))["text"])

    async def disconnect(self):
        await self.send_input({"type": "websocket.disconnect", "code": 1000})
        await self.wait(1)


def url(org, path):
    return f"/api/v1/organizations/{org.id}/{path}"


@pytest.fixture
def team(company, auth_client):
    org, people = company
    owner = auth_client(people["owner"], org)
    project = owner.post(url(org, "projects/"), {"name": "Storefront"}).json()
    return {"org": org, "people": people, "owner": owner, "project": project,
            "dev": auth_client(people[rbac.DEVELOPER], org)}


def test_preferences_default_and_update(team):
    r = team["dev"].get(url(team["org"], "notifications/preferences/"))
    assert r.status_code == 200
    prefs = {p["kind"]: p for p in r.json()}
    assert prefs["task"]["in_app"] and not prefs["task"]["email"]
    assert prefs["invoice"]["email"]  # money matters email by default
    r = team["dev"].put(url(team["org"], "notifications/preferences/"),
                        {"preferences": [{"kind": "task", "in_app": False, "email": True}]}, format="json")
    assert r.status_code == 200
    prefs = {p["kind"]: p for p in r.json()}
    assert prefs["task"] == {"kind": "task", "label": "Task assigned", "in_app": False, "email": True}
    bad = team["dev"].put(url(team["org"], "notifications/preferences/"),
                          {"preferences": [{"kind": "nope", "in_app": True, "email": True}]}, format="json")
    assert bad.status_code == 400


def test_notify_follows_preferences(team, django_capture_on_commit_callbacks):
    org, dev, owner = team["org"], team["people"][rbac.DEVELOPER], team["people"]["owner"]
    NotificationPreference.objects.create(organization=org, user=dev, kind="task", in_app=False, email=True)
    with django_capture_on_commit_callbacks(execute=True):
        rows = notify(organization_id=org.id, users=[dev, owner], kind=Notification.Kind.TASK, title="Hello", link="/app/tasks")
    assert [r.user_id for r in rows] == [owner.id]  # dev switched in-app off
    assert [m.to for m in mail.outbox] == [[dev.email]]  # only dev asked for email
    assert "/app/tasks" in mail.outbox[0].body


def test_outside_links_are_dropped(team):
    rows = notify(organization_id=team["org"].id, users=[team["people"]["owner"]], title="x", link="https://evil.test/app/")
    assert rows[0].link == ""


def test_assigning_and_commenting_notify_the_right_people(team, django_capture_on_commit_callbacks):
    org, dev = team["org"], team["people"][rbac.DEVELOPER]
    with django_capture_on_commit_callbacks(execute=True):
        task = team["owner"].post(url(org, "tasks/"),
                                  {"project": team["project"]["id"], "title": "Checkout page", "assignee": str(dev.id)}).json()
    n = Notification.objects.get(user=dev, kind="task")
    assert n.title.endswith("was assigned to you") and n.link == f"/app/tasks?task={task['id']}"
    with django_capture_on_commit_callbacks(execute=True):
        r = team["owner"].post(url(org, f"tasks/{task['id']}/comments/"), {"body": "Can you look at this today?"})
    assert r.status_code == 201, r.content
    assert Notification.objects.filter(user=dev, kind="comment").count() == 1
    assert not Notification.objects.filter(user=team["people"]["owner"], kind="comment").exists()  # not to the author


def test_mark_all_read(team):
    owner = team["people"]["owner"]
    notify(organization_id=team["org"].id, users=[owner], title="a")
    notify(organization_id=team["org"].id, users=[owner], title="b")
    c = team["owner"]
    assert c.get(url(team["org"], "notifications/unread_count/")).json()["unread"] == 2
    assert c.post(url(team["org"], "notifications/read_all/")).json()["unread"] == 0
    assert c.get(url(team["org"], "notifications/unread_count/")).json()["unread"] == 0


def test_daily_reminders_go_out_once(team, django_capture_on_commit_callbacks):
    org, dev = team["org"], team["people"][rbac.DEVELOPER]
    tomorrow = timezone.localdate() + timedelta(days=1)
    r = team["owner"].post(url(org, "tasks/"), {"project": team["project"]["id"], "title": "Ship it",
                                               "assignee": str(dev.id), "due_date": tomorrow.isoformat()})
    assert r.status_code == 201, r.content
    first = reminders.run_daily()
    assert first["task_reminders"] == 1
    assert Notification.objects.filter(user=dev, kind="deadline").count() == 1
    again = reminders.run_daily()
    assert again["task_reminders"] == 0  # same day, no repeat
    assert Notification.objects.filter(user=dev, kind="deadline").count() == 1


def test_socket_ticket_is_one_use_and_pushes(team, monkeypatch):
    from config.asgi import application

    # Channels closes "old" DB connections around each call; in a test that
    # would close the test transaction's own connection.
    monkeypatch.setattr("channels.db.close_old_connections", lambda: None)

    r = team["dev"].post(url(team["org"], "notifications/socket-ticket/"))
    assert r.status_code == 200
    ticket = r.json()["ticket"]

    async def run():
        bad = Socket(application, "/ws/notifications/?ticket=wrong")
        ok, _ = await bad.connect()
        assert not ok
        good = Socket(application, f"/ws/notifications/?ticket={ticket}")
        ok, _ = await good.connect()
        assert ok
        assert (await good.receive_json_from())["type"] == "ready"
        from channels.layers import get_channel_layer

        from apps.notifications.services import group_name

        await get_channel_layer().group_send(
            group_name(team["people"][rbac.DEVELOPER].id, team["org"].id),
            {"type": "notify.message", "id": "1", "kind": "task", "title": "Hi", "body": "", "link": ""},
        )
        msg = await good.receive_json_from()
        assert msg["type"] == "notification" and msg["title"] == "Hi"
        await good.disconnect()
        reuse = Socket(application, f"/ws/notifications/?ticket={ticket}")
        ok, _ = await reuse.connect()
        assert not ok  # a ticket works once
        evil = Socket(application, "/ws/notifications/?ticket=x", origin=b"https://evil.test")
        ok, _ = await evil.connect()
        assert not ok  # other sites can't open it

    async_to_sync(run)()  # thread-sensitive DB calls come back to this thread and its test transaction
