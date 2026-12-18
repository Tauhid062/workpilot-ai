"""Sweeps every API route instead of a hand-picked list, so a new endpoint
can't skip the workspace or sign-in checks unnoticed."""
import re
import uuid

import pytest
from django.urls import URLPattern, URLResolver, get_resolver

pytestmark = pytest.mark.django_db

GROUP = re.compile(r"\(\?P<(\w+)>[^)]*\)|<(?:\w+:)?(\w+)>")

# Reachable without signing in on purpose; each checks its own secret or token.
PUBLIC = {
    "api/v1/health/",
    "api/v1/auth/register/", "api/v1/auth/login/", "api/v1/auth/refresh/", "api/v1/auth/logout/",
    "api/v1/auth/password/forgot/", "api/v1/auth/password/reset/", "api/v1/auth/verify-email/",
    "api/v1/auth/verify-email/resend/",
    "api/v1/integrations/github/callback/", "api/v1/integrations/github/webhook/",
    "api/v1/integrations/stripe/webhook/", "api/v1/calendar/{token}.ics",
    "api/v1/plans/",
    "api/v1/invitations/{token}/",  # preview of an invite link; the token is the secret
}


def _routes(patterns=None, prefix=""):
    for p in patterns if patterns is not None else get_resolver().url_patterns:
        part = str(p.pattern).lstrip("^").rstrip("$")
        if isinstance(p, URLResolver):
            yield from _routes(p.url_patterns, prefix + part)
        elif isinstance(p, URLPattern):
            full = prefix + part
            if "format" in full or not full.startswith("api/v1/"):
                continue
            yield full


def _concrete(route, org_id):
    def fill(m):
        name = m.group(1) or m.group(2)
        return "{%s}" % name
    template = GROUP.sub(fill, route).replace("\\.", ".").replace("\\", "")
    values = {k: str(uuid.uuid4()) for k in re.findall(r"\{(\w+)\}", template)}
    if "{org_pk}" in template:
        values["org_pk"] = str(org_id)
    return template, "/" + template.format(**values)


def test_every_workspace_route_hides_the_workspace_from_outsiders(company, other_company, auth_client):
    org, _ = company
    _, outsider = other_company
    client = auth_client(outsider)
    checked, leaks = 0, []
    for route in sorted(set(_routes())):
        template, url = _concrete(route, org.id)
        if "{org_pk}" not in template:
            continue
        for method in ("get", "post", "patch", "delete"):
            res = getattr(client, method)(url, {}, format="json")
            # 405 means the route doesn't take this method at all; anything else must not leak.
            if res.status_code not in (404, 405):
                leaks.append((method, template, res.status_code))
        checked += 1
    assert leaks == []
    assert checked > 60, checked


def test_every_private_route_needs_sign_in(company):
    from rest_framework.test import APIClient

    org, _ = company
    anon = APIClient()
    checked, open_routes = 0, []
    for route in sorted(set(_routes())):
        template, url = _concrete(route, org.id)
        if template in PUBLIC:
            continue
        res = anon.get(url)
        if res.status_code not in (401, 403, 405):
            open_routes.append((template, res.status_code))
        checked += 1
    assert open_routes == []
    assert checked > 60, checked
