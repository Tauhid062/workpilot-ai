import pytest

from apps.core import rbac
from apps.organizations.models import Permission, Role

pytestmark = pytest.mark.django_db


def test_system_roles_seeded_from_matrix():
    assert set(Role.objects.filter(organization__isnull=True).values_list("key", flat=True)) == set(rbac.ROLES)
    assert Permission.objects.count() == len(rbac.PERMISSIONS)
    client = Role.objects.get(key=rbac.CLIENT)
    assert set(client.permissions.values_list("codename", flat=True)) == rbac.role_permissions(rbac.CLIENT)


def test_permission_matrix_is_consistent():
    for key, (_, _, perms) in rbac.ROLES.items():
        unknown = set(perms) - set(rbac.PERMISSIONS)
        assert not unknown, f"{key} references unknown permissions {unknown}"
    assert "members.manage" not in rbac.role_permissions(rbac.DEVELOPER)
    assert "invoices.manage" not in rbac.role_permissions(rbac.CLIENT)
    assert rbac.can_assign(rbac.OWNER, rbac.PROJECT_MANAGER)
    assert not rbac.can_assign(rbac.PROJECT_MANAGER, rbac.OWNER)
    assert not rbac.can_assign(rbac.DEVELOPER, rbac.CLIENT)


def test_roles_endpoint(make_user, auth_client):
    res = auth_client(make_user()).get("/api/v1/rbac/roles/")
    assert res.status_code == 200
    keys = {r["key"] for r in res.data}
    assert keys == set(rbac.ROLES)


@pytest.mark.parametrize(
    "role,action,allowed",
    [
        ("owner", "patch_org", True),
        ("project_manager", "patch_org", False),
        ("developer", "patch_org", False),
        ("client", "patch_org", False),
        ("owner", "list_members", True),
        ("developer", "list_members", True),
        ("client", "list_members", False),
        ("owner", "audit", True),
        ("project_manager", "audit", False),
        ("project_manager", "list_invites", True),
        ("developer", "list_invites", False),
    ],
)
def test_backend_enforces_permissions(company, auth_client, role, action, allowed):
    org, members = company
    client = auth_client(members[role])
    base = f"/api/v1/organizations/{org.id}/"
    if action == "patch_org":
        res = client.patch(base, {"name": "Renamed"})
    elif action == "list_members":
        res = client.get(base + "members/")
    elif action == "audit":
        res = client.get(base + "audit-logs/")
    else:
        res = client.get(base + "invitations/")
    assert (res.status_code < 400) is allowed, (res.status_code, getattr(res, "data", None))
    if not allowed:
        assert res.status_code == 403


def test_workspace_list_returns_role_permissions(company, auth_client):
    org, members = company
    data = auth_client(members["developer"]).get("/api/v1/organizations/").data
    assert data[0]["role"] == "developer"
    assert set(data[0]["permissions"]) == rbac.role_permissions(rbac.DEVELOPER)
    assert data[0]["member_count"] == 4
