"""Organization-level data isolation: nobody sees or touches a workspace they
are not an active member of, whatever id they send."""
import pytest

from apps.organizations.models import OrganizationMembership

pytestmark = pytest.mark.django_db


def test_outsider_gets_404_for_every_org_endpoint(company, other_company, auth_client):
    org, _ = company
    _, outsider = other_company
    client = auth_client(outsider)
    base = f"/api/v1/organizations/{org.id}/"
    for method, url in [
        ("get", base),
        ("patch", base),
        ("delete", base),
        ("get", base + "members/"),
        ("get", base + "invitations/"),
        ("post", base + "invitations/"),
        ("get", base + "audit-logs/"),
    ]:
        res = getattr(client, method)(url, {})
        assert res.status_code == 404, (method, url, res.status_code)


def test_workspace_list_only_shows_own(company, other_company, auth_client):
    _, outsider = other_company
    names = [w["organization"]["name"] for w in auth_client(outsider).get("/api/v1/organizations/").data]
    assert names == ["Globex"]


def test_cannot_touch_member_of_another_org_through_own_org(company, other_company, auth_client):
    org, members = company
    other_org, other_owner = other_company
    foreign = OrganizationMembership.objects.get(organization=org, user=members["developer"])
    res = auth_client(other_owner).patch(
        f"/api/v1/organizations/{other_org.id}/members/{foreign.id}/", {"role": "client"}
    )
    assert res.status_code == 404
    foreign.refresh_from_db()
    assert foreign.role.key == "developer"


def test_suspended_member_loses_access(company, auth_client):
    org, members = company
    m = OrganizationMembership.objects.get(organization=org, user=members["developer"])
    m.status = OrganizationMembership.Status.SUSPENDED
    m.save()
    assert auth_client(members["developer"]).get(f"/api/v1/organizations/{org.id}/members/").status_code == 404


def test_deleted_org_is_hidden(company, auth_client):
    org, members = company
    client = auth_client(members["owner"])
    assert client.delete(f"/api/v1/organizations/{org.id}/").status_code == 204
    assert client.get(f"/api/v1/organizations/{org.id}/").status_code == 404
    assert client.get("/api/v1/organizations/").data == []


def test_cannot_set_last_active_org_to_foreign_workspace(company, other_company, auth_client):
    org, _ = company
    _, outsider = other_company
    res = auth_client(outsider).patch("/api/v1/auth/me/", {"last_active_organization": str(org.id)})
    assert res.status_code == 400
