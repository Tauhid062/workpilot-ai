import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.core import rbac
from apps.organizations.models import OrganizationMembership
from apps.organizations.services import create_organization, system_role

PASSWORD = "Sup3r-Secret-pass!"


@pytest.fixture
def api():
    return APIClient()


@pytest.fixture
def make_user(django_user_model):
    def _make(email="user@example.com", verified=True, **extra):
        user = django_user_model.objects.create_user(
            email=email, password=PASSWORD, full_name=extra.pop("full_name", "Test User"), **extra
        )
        if verified:
            user.email_verified_at = timezone.now()
            user.save()
        return user

    return _make


@pytest.fixture
def auth_client():
    def _client(user, org=None):
        client = APIClient()
        client.force_authenticate(user)
        if org is not None:
            client.credentials(HTTP_X_ORGANIZATION_ID=str(org.id))
        return client

    return _client


@pytest.fixture
def company(make_user):
    """A company workspace with one member per role."""
    owner = make_user("owner@acme.test", full_name="Olivia Owner")
    org = create_organization(user=owner, name="Acme Inc")
    members = {"owner": owner}
    for key in (rbac.PROJECT_MANAGER, rbac.DEVELOPER, rbac.CLIENT):
        user = make_user(f"{key}@acme.test", full_name=key.title())
        OrganizationMembership.objects.create(organization=org, user=user, role=system_role(key))
        members[key] = user
    return org, members


@pytest.fixture
def other_company(make_user):
    owner = make_user("owner@globex.test", full_name="Gary Globex")
    org = create_organization(user=owner, name="Globex")
    return org, owner
