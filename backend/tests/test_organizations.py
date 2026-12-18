from datetime import timedelta

import pytest
from django.core import mail
from django.utils import timezone

from apps.core.models import AuditLog
from apps.organizations.models import Invitation, OrganizationMembership

from .conftest import PASSWORD

pytestmark = pytest.mark.django_db


def _invite(client, org, email, role="developer"):
    return client.post(f"/api/v1/organizations/{org.id}/invitations/", {"email": email, "role": role})


def _token_from_mail():
    body = mail.outbox[-1].body
    return body.split("/invite/")[1].split()[0]


def test_create_workspace_and_update(make_user, auth_client):
    client = auth_client(make_user())
    res = client.post("/api/v1/organizations/", {"name": "Blue Ocean Labs"})
    assert res.status_code == 201
    org_id = res.data["organization"]["id"]
    assert res.data["role"] == "owner" and res.data["organization"]["slug"] == "blue-ocean-labs"

    res = client.patch(f"/api/v1/organizations/{org_id}/", {"name": "Blue Ocean", "currency": "eur"})
    assert res.status_code == 200 and res.data["currency"] == "EUR"
    assert AuditLog.objects.filter(action="organization.updated").exists()


def test_slugs_are_unique(make_user, auth_client):
    client = auth_client(make_user())
    a = client.post("/api/v1/organizations/", {"name": "Acme"}).data
    b = client.post("/api/v1/organizations/", {"name": "Acme"}).data
    assert a["organization"]["slug"] != b["organization"]["slug"]


def test_full_invitation_flow(company, auth_client, api, make_user, django_capture_on_commit_callbacks):
    org, members = company
    owner = auth_client(members["owner"])
    with django_capture_on_commit_callbacks(execute=True):
        res = _invite(owner, org, "New.Dev@Example.com", "developer")
    assert res.status_code == 201
    assert res.data["email"] == "new.dev@example.com"
    token = _token_from_mail()

    preview = api.get(f"/api/v1/invitations/{token}/")
    assert preview.status_code == 200 and preview.data["organization_name"] == "Acme Inc"

    newbie = make_user("new.dev@example.com", verified=False)
    res = auth_client(newbie).post(f"/api/v1/invitations/{token}/")
    assert res.status_code == 200 and res.data["role"] == "developer"
    newbie.refresh_from_db()
    assert newbie.is_email_verified  # accepting proved the address
    assert Invitation.objects.get(email="new.dev@example.com").status == "accepted"
    # second use fails
    assert auth_client(newbie).post(f"/api/v1/invitations/{token}/").status_code == 400


def test_invitation_rejects_other_email(company, auth_client, make_user, django_capture_on_commit_callbacks):
    org, members = company
    with django_capture_on_commit_callbacks(execute=True):
        _invite(auth_client(members["owner"]), org, "right@example.com")
    token = _token_from_mail()
    wrong = make_user("wrong@example.com")
    res = auth_client(wrong).post(f"/api/v1/invitations/{token}/")
    assert res.status_code == 403
    assert not OrganizationMembership.objects.filter(user=wrong).exists()


def test_expired_and_revoked_invitations(company, auth_client, make_user, django_capture_on_commit_callbacks):
    org, members = company
    owner = auth_client(members["owner"])
    with django_capture_on_commit_callbacks(execute=True):
        inv = _invite(owner, org, "late@example.com").data
    token = _token_from_mail()
    Invitation.objects.filter(pk=inv["id"]).update(expires_at=timezone.now() - timedelta(minutes=1))
    late = make_user("late@example.com")
    res = auth_client(late).post(f"/api/v1/invitations/{token}/")
    assert res.status_code == 400 and res.data["error"]["code"] == "invitation_expired"

    inv2 = _invite(owner, org, "revoked@example.com").data
    assert owner.post(f"/api/v1/organizations/{org.id}/invitations/{inv2['id']}/revoke/").status_code == 204
    assert Invitation.objects.get(pk=inv2["id"]).status == "revoked"


def test_invite_rules(company, auth_client, make_user):
    org, members = company
    owner = auth_client(members["owner"])
    assert _invite(owner, org, "dup@example.com").status_code == 201
    assert _invite(owner, org, "dup@example.com").data["error"]["code"] == "invite_pending"
    assert _invite(owner, org, members["developer"].email).data["error"]["code"] == "already_member"

    pm = auth_client(members["project_manager"])
    assert _invite(pm, org, "c@example.com", "client").status_code == 201
    assert _invite(pm, org, "boss@example.com", "owner").status_code == 403

    unverified = make_user("unverified@acme.test", verified=False)
    OrganizationMembership.objects.create(
        organization=org, user=unverified, role=OrganizationMembership.objects.get(user=members["owner"]).role
    )
    assert _invite(auth_client(unverified), org, "x@example.com").status_code == 403


def test_my_invitations_and_accept(company, auth_client, make_user):
    org, members = company
    _invite(auth_client(members["owner"]), org, "invitee@example.com", "client")
    invitee = make_user("invitee@example.com")
    client = auth_client(invitee)
    mine = client.get("/api/v1/invitations/mine/").data
    assert len(mine) == 1 and mine[0]["organization_name"] == "Acme Inc"
    res = client.post(f"/api/v1/invitations/mine/{mine[0]['id']}/accept/")
    assert res.status_code == 200 and res.data["role"] == "client"


def test_change_role_and_last_owner_protection(company, auth_client):
    org, members = company
    owner = auth_client(members["owner"])
    dev_m = OrganizationMembership.objects.get(organization=org, user=members["developer"])
    res = owner.patch(f"/api/v1/organizations/{org.id}/members/{dev_m.id}/", {"role": "project_manager"})
    assert res.status_code == 200 and res.data["role"] == "project_manager"

    owner_m = OrganizationMembership.objects.get(organization=org, user=members["owner"])
    assert owner.patch(f"/api/v1/organizations/{org.id}/members/{owner_m.id}/", {"role": "developer"}).status_code == 400
    # owner can't leave as the only owner
    res = owner.post(f"/api/v1/organizations/{org.id}/leave/")
    assert res.status_code == 400 and res.data["error"]["code"] == "last_owner"


def test_remove_member_and_leave(company, auth_client):
    org, members = company
    owner = auth_client(members["owner"])
    client_m = OrganizationMembership.objects.get(organization=org, user=members["client"])
    assert owner.delete(f"/api/v1/organizations/{org.id}/members/{client_m.id}/").status_code == 204
    assert not OrganizationMembership.objects.filter(pk=client_m.pk).exists()

    assert auth_client(members["developer"]).post(f"/api/v1/organizations/{org.id}/leave/").status_code == 204
    assert AuditLog.objects.filter(action="member.left").exists()


def test_members_list_search_and_filter(company, auth_client):
    org, members = company
    client = auth_client(members["owner"])
    res = client.get(f"/api/v1/organizations/{org.id}/members/", {"search": "olivia"})
    assert res.data["count"] == 1
    res = client.get(f"/api/v1/organizations/{org.id}/members/", {"role": "client"})
    assert [m["role"] for m in res.data["results"]] == ["client"]


def test_audit_log_redacts_secrets(company, auth_client, api):
    org, members = company
    api.post("/api/v1/auth/login/", {"email": members["owner"].email, "password": PASSWORD})
    for log in AuditLog.objects.all():
        assert "password" not in log.metadata
    logs = auth_client(members["owner"]).get(f"/api/v1/organizations/{org.id}/audit-logs/").data
    assert logs["count"] >= 1
