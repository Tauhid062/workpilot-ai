import pytest

pytestmark = pytest.mark.django_db


def test_admin_endpoints_require_super_admin(company, auth_client):
    _, members = company
    client = auth_client(members["owner"])
    for url in ["/api/v1/admin/overview/", "/api/v1/admin/users/", "/api/v1/admin/organizations/", "/api/v1/admin/audit-logs/"]:
        assert client.get(url).status_code == 403


def test_admin_overview_and_user_management(company, auth_client, django_user_model):
    _, members = company
    admin = django_user_model.objects.create_superuser(email="root@example.com", password="x", full_name="Root")
    client = auth_client(admin)
    data = client.get("/api/v1/admin/overview/").data
    assert data["users"]["total"] == 5
    assert data["organizations"]["total"] == 1
    assert data["revenue"] is None  # never invented

    dev = members["developer"]
    assert client.post(f"/api/v1/admin/users/{dev.id}/deactivate/").status_code == 200
    dev.refresh_from_db()
    assert not dev.is_active
    assert client.post(f"/api/v1/admin/users/{admin.id}/deactivate/").status_code == 400

    orgs = client.get("/api/v1/admin/organizations/").data
    assert orgs["results"][0]["member_count"] == 4


def test_health(api):
    res = api.get("/api/v1/health/")
    assert res.status_code == 200 and res.data["database"] is True


def test_openapi_schema(api):
    res = api.get("/api/schema/")
    assert res.status_code == 200
