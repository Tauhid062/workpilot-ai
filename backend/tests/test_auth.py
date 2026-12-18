import re

import pytest
from django.conf import settings
from django.core import mail

from apps.accounts import tokens

from .conftest import PASSWORD

pytestmark = pytest.mark.django_db

REGISTER = "/api/v1/auth/register/"
LOGIN = "/api/v1/auth/login/"
REFRESH = "/api/v1/auth/refresh/"
LOGOUT = "/api/v1/auth/logout/"
ME = "/api/v1/auth/me/"


def test_register_creates_user_sets_cookie_and_sends_verification(api, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        res = api.post(REGISTER, {"full_name": "Nadia Islam", "email": "Nadia@Example.com", "password": PASSWORD})
    assert res.status_code == 201, res.data
    assert res.data["user"]["email"] == "nadia@example.com"
    assert res.data["user"]["is_email_verified"] is False
    assert "access" in res.data and "refresh" not in res.data
    cookie = res.cookies[settings.REFRESH_COOKIE_NAME]
    assert cookie["httponly"] and cookie["path"] == settings.REFRESH_COOKIE_PATH
    assert len(mail.outbox) == 1 and "verify-email?token=" in mail.outbox[0].body


def test_register_rejects_duplicate_and_weak_password(api, make_user):
    make_user("taken@example.com")
    res = api.post(REGISTER, {"full_name": "X Y", "email": "TAKEN@example.com", "password": PASSWORD})
    assert res.status_code == 400 and res.data["error"]["code"] == "email_taken"

    res = api.post(REGISTER, {"full_name": "X Y", "email": "new@example.com", "password": "12345678"})
    assert res.status_code == 400
    assert res.data["error"]["code"] == "validation_error"


def test_login_success_and_failure(api, make_user):
    make_user("amelia@example.com")
    bad = api.post(LOGIN, {"email": "amelia@example.com", "password": "wrong-password"})
    assert bad.status_code == 401
    assert bad.data["error"]["message"] == "Email or password is incorrect."

    ok = api.post(LOGIN, {"email": "AMELIA@example.com", "password": PASSWORD})
    assert ok.status_code == 200
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {ok.data['access']}")
    assert api.get(ME).data["email"] == "amelia@example.com"


def test_inactive_user_cannot_login(api, make_user):
    make_user("gone@example.com", is_active=False)
    assert api.post(LOGIN, {"email": "gone@example.com", "password": PASSWORD}).status_code == 401


def test_refresh_rotates_and_logout_blacklists(api, make_user):
    make_user("kenji@example.com")
    login = api.post(LOGIN, {"email": "kenji@example.com", "password": PASSWORD})
    first_refresh = login.cookies[settings.REFRESH_COOKIE_NAME].value

    res = api.post(REFRESH)  # cookie sent automatically by the test client
    assert res.status_code == 200 and "access" in res.data
    rotated = res.cookies[settings.REFRESH_COOKIE_NAME].value
    assert rotated != first_refresh

    # the old refresh token was blacklisted on rotation (API clients send it in the body)
    assert api.post(REFRESH, {"refresh": first_refresh}).status_code == 401
    # ...and a failed body refresh leaves the browser cookie alone
    assert api.cookies[settings.REFRESH_COOKIE_NAME].value == rotated

    assert api.post(LOGOUT).status_code == 204
    assert api.post(REFRESH, {"refresh": rotated}).status_code == 401


def test_me_requires_auth_and_updates_profile(api, make_user, auth_client):
    assert api.get(ME).status_code == 401
    user = make_user("leah@example.com")
    client = auth_client(user)
    res = client.patch(ME, {"full_name": "Leah O.", "job_title": "QA Lead", "timezone": "Asia/Dhaka"})
    assert res.status_code == 200 and res.data["job_title"] == "QA Lead"
    assert client.patch(ME, {"timezone": "Mars/Base"}).status_code == 400
    # email is read-only
    client.patch(ME, {"email": "hacker@example.com"})
    user.refresh_from_db()
    assert user.email == "leah@example.com"


def test_email_verification_flow(api, make_user):
    user = make_user("verify@example.com", verified=False)
    token = tokens.make_email_verification_token(user)
    assert api.post("/api/v1/auth/verify-email/", {"token": "garbage"}).status_code == 400
    assert api.post("/api/v1/auth/verify-email/", {"token": token}).status_code == 200
    user.refresh_from_db()
    assert user.is_email_verified


def test_password_reset_flow(api, make_user, django_capture_on_commit_callbacks):
    make_user("reset@example.com")
    with django_capture_on_commit_callbacks(execute=True):
        res = api.post("/api/v1/auth/password/forgot/", {"email": "reset@example.com"})
    assert res.status_code == 200
    # unknown emails get the same answer and no mail
    assert api.post("/api/v1/auth/password/forgot/", {"email": "nobody@example.com"}).status_code == 200
    assert len(mail.outbox) == 1

    uid, token = re.search(r"uid=([^&]+)&token=(\S+)", mail.outbox[0].body).groups()
    new_password = "An0ther-Strong-pass"
    res = api.post("/api/v1/auth/password/reset/", {"uid": uid, "token": token, "new_password": new_password})
    assert res.status_code == 200
    # token is single-use: the password hash changed
    again = api.post("/api/v1/auth/password/reset/", {"uid": uid, "token": token, "new_password": "Yet-an0ther-pass"})
    assert again.status_code == 400
    assert api.post(LOGIN, {"email": "reset@example.com", "password": new_password}).status_code == 200


def test_change_password_requires_current(make_user, auth_client):
    user = make_user("change@example.com")
    client = auth_client(user)
    bad = client.post("/api/v1/auth/password/change/", {"current_password": "nope", "new_password": "N3w-pass-word!"})
    assert bad.status_code == 400
    ok = client.post("/api/v1/auth/password/change/", {"current_password": PASSWORD, "new_password": "N3w-pass-word!"})
    assert ok.status_code == 200
    user.refresh_from_db()
    assert user.check_password("N3w-pass-word!")


@pytest.mark.parametrize(
    "account_type,expected_role,expected_kind",
    [("freelancer", "freelancer", "freelancer"), ("company_owner", "owner", "company")],
)
def test_onboarding_creates_workspace(make_user, auth_client, account_type, expected_role, expected_kind):
    user = make_user(f"{account_type}@example.com", full_name="Ayesha Karim")
    client = auth_client(user)
    payload = {
        "account_type": account_type,
        "work_type": "Web development",
        "team_size": "2-10",
        "goals": ["deliver_faster", "get_paid_on_time"],
        "organization_name": "Karim Labs" if account_type == "company_owner" else "",
    }
    res = client.post("/api/v1/auth/onboarding/", payload)
    assert res.status_code == 200, res.data
    assert res.data["user"]["is_onboarded"]
    workspaces = client.get("/api/v1/organizations/").data
    assert len(workspaces) == 1
    assert workspaces[0]["role"] == expected_role
    assert workspaces[0]["organization"]["kind"] == expected_kind
    # can't onboard twice
    assert client.post("/api/v1/auth/onboarding/", payload).status_code == 400


def test_onboarding_employee_creates_no_workspace(make_user, auth_client):
    client = auth_client(make_user("emp@example.com"))
    res = client.post("/api/v1/auth/onboarding/", {"account_type": "employee"})
    assert res.status_code == 200 and res.data["organization_id"] is None


def test_company_owner_needs_workspace_name(make_user, auth_client):
    client = auth_client(make_user("co@example.com"))
    res = client.post("/api/v1/auth/onboarding/", {"account_type": "company_owner", "organization_name": " "})
    assert res.status_code == 400


def test_login_is_rate_limited(api, monkeypatch):
    from django.core.cache import cache
    from rest_framework.throttling import SimpleRateThrottle

    cache.clear()
    monkeypatch.setattr(SimpleRateThrottle, "THROTTLE_RATES", {**SimpleRateThrottle.THROTTLE_RATES, "auth": "3/min"})
    codes = [api.post(LOGIN, {"email": "x@example.com", "password": "bad-pass"}).status_code for _ in range(4)]
    assert codes == [401, 401, 401, 429]
    cache.clear()
