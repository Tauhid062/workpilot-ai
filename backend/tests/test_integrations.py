"""Phase 6: GitHub, Stripe Checkout, calendar feed, email of approved drafts.
Every external HTTP call is replaced with a fake; nothing reaches GitHub or Stripe."""
import hashlib
import hmac
import json
import time
import urllib.parse
from datetime import timedelta

import pytest
from django.core import mail
from django.utils import timezone

from apps.ai_assistant.models import CommunicationDraft
from apps.core import rbac
from apps.finance.models import Invoice, Payment
from apps.integrations import crypto, github, http
from apps.integrations.models import GitHubActivity, GitHubRepository, Integration, StripeCheckout
from apps.projects.models import Milestone
from apps.workflows import engine

pytestmark = pytest.mark.django_db
TOKEN = "gho_FAKE_test_token_123"


def url(org, path):
    return f"/api/v1/organizations/{org.id}/{path}"


@pytest.fixture
def ws(company, auth_client):
    org, people = company
    owner = auth_client(people["owner"], org)
    client_rec = owner.post(url(org, "clients/"), {"name": "Greenleaf", "email": "billing@greenleaf.test",
                                                   "portal_user_ids": [str(people[rbac.CLIENT].id)]}).json()
    project = owner.post(url(org, "projects/"), {"name": "Greenleaf Storefront", "key": "GRN", "client": client_rec["id"],
                                                 "lead": str(people[rbac.PROJECT_MANAGER].id)}).json()
    return {"org": org, "people": people, "owner": owner, "client_rec": client_rec, "project": project,
            "pm": auth_client(people[rbac.PROJECT_MANAGER], org), "dev": auth_client(people[rbac.DEVELOPER], org),
            "client": auth_client(people[rbac.CLIENT], org)}


class FakeHTTP:
    """Routes (method, url-prefix) to canned (status, body) answers and records calls."""

    def __init__(self, routes):
        self.routes, self.calls = routes, []

    def __call__(self, method, url, **kw):
        self.calls.append((method, url, kw))
        for (m, prefix), answer in self.routes.items():
            if m == method and url.startswith(prefix):
                status, body = answer(url, kw) if callable(answer) else answer
                return status, body, {}
        return 404, {"message": "Not Found"}, {}


@pytest.fixture
def gh_settings(settings):
    settings.GITHUB_CLIENT_ID, settings.GITHUB_CLIENT_SECRET = "cid", "csecret"
    settings.GITHUB_API_BASE, settings.GITHUB_OAUTH_BASE = "https://api.github.test", "https://github.test"
    return settings


def connect(ws, monkeypatch):
    fake = FakeHTTP({("POST", "https://github.test/login/oauth/access_token"): (200, {"access_token": TOKEN, "scope": "repo"}),
                     ("GET", "https://api.github.test/user"): (200, {"login": "acme-dev", "id": 42})})
    monkeypatch.setattr(http, "send", fake)
    r = ws["owner"].post(url(ws["org"], "integrations/github/connect/"))
    assert r.status_code == 200, r.content
    state = urllib.parse.parse_qs(urllib.parse.urlsplit(r.json()["authorize_url"]).query)["state"][0]
    cb = ws["owner"].get(f"/api/v1/integrations/github/callback/?code=abc&state={urllib.parse.quote(state)}")
    return fake, state, cb


def test_crypto_round_trip_and_tamper():
    enc = crypto.encrypt("secret-value")
    assert enc != "secret-value" and crypto.decrypt(enc) == "secret-value"
    assert crypto.decrypt(enc[:-4] + "AAAA") == "" and crypto.encrypt("") == ""


def test_github_not_configured_is_honest(ws, settings):
    settings.GITHUB_CLIENT_ID = ""
    r = ws["owner"].post(url(ws["org"], "integrations/github/connect/"))
    assert r.status_code == 400 and r.json()["error"]["code"] == "not_configured"
    overview = ws["owner"].get(url(ws["org"], "integrations/")).json()
    assert overview["github"]["configured"] is False and overview["github"]["connected"] is False


def test_integrations_need_permission(ws):
    assert ws["pm"].get(url(ws["org"], "integrations/")).status_code == 403
    assert ws["client"].post(url(ws["org"], "integrations/github/connect/")).status_code == 403


def test_oauth_stores_token_encrypted_and_never_returns_it(ws, gh_settings, monkeypatch):
    fake, state, cb = connect(ws, monkeypatch)
    assert cb.status_code == 302 and cb["Location"].endswith("/app/integrations?github=connected")
    integ = Integration.objects.get(organization=ws["org"])
    assert integ.account_login == "acme-dev" and integ.access_token == TOKEN
    assert TOKEN not in integ.access_token_encrypted and integ.webhook_secret
    body = json.dumps(ws["owner"].get(url(ws["org"], "integrations/")).json())
    assert TOKEN not in body and integ.webhook_secret not in body and integ.access_token_encrypted not in body
    # The exchange sent the code and secret to GitHub, not to the browser.
    method, target, kw = fake.calls[0]
    assert kw["form"]["code"] == "abc" and kw["form"]["client_secret"] == "csecret"
    # A state can't be used twice.
    again = ws["owner"].get(f"/api/v1/integrations/github/callback/?code=abc&state={urllib.parse.quote(state)}")
    assert "github=error" in again["Location"]


def test_forged_state_is_refused(ws, gh_settings, monkeypatch):
    monkeypatch.setattr(http, "send", FakeHTTP({}))
    r = ws["owner"].get("/api/v1/integrations/github/callback/?code=abc&state=forged")
    assert "github=error" in r["Location"] and not Integration.objects.exists()


def _repo_routes():
    now = timezone.now().isoformat()
    return {
        ("GET", "https://api.github.test/repos/acme/web/commits"): (200, [
            {"sha": "a1b2c3", "html_url": "https://github.com/acme/web/commit/a1b2c3", "author": {"login": "dev"},
             "commit": {"message": "GRN-1 add cart\n\nmore", "author": {"name": "Dev", "date": now}}}]),
        ("GET", "https://api.github.test/repos/acme/web/pulls"): (200, [
            {"number": 7, "title": "Checkout page", "html_url": "https://github.com/acme/web/pull/7", "state": "open",
             "user": {"login": "dev"}, "updated_at": now, "body": "Fixes GRN-1", "head": {"ref": "grn-1"}}]),
        ("GET", "https://api.github.test/repos/acme/web/issues"): (200, [
            {"number": 8, "title": "Typo", "html_url": "https://github.com/acme/web/issues/8", "state": "open",
             "user": {"login": "x"}, "updated_at": now},
            {"number": 7, "title": "PR shows up in issues too", "pull_request": {}, "html_url": "", "updated_at": now}]),
        ("GET", "https://api.github.test/repos/acme/web"): (200, {"id": 555, "full_name": "acme/web",
                                                              "html_url": "https://github.com/acme/web", "private": True,
                                                              "default_branch": "main"}),
    }


def test_link_repository_syncs_and_links_tasks(ws, gh_settings, monkeypatch):
    connect(ws, monkeypatch)
    task = ws["owner"].post(url(ws["org"], "tasks/"), {"project": ws["project"]["id"], "title": "Cart"}).json()
    monkeypatch.setattr(http, "send", FakeHTTP(_repo_routes()))
    r = ws["owner"].post(url(ws["org"], "integrations/github/repositories/"),
                         {"full_name": "acme/web", "project": ws["project"]["id"]}, format="json")
    assert r.status_code == 201, r.content
    assert r.json()["live_updates"] is False and "Sync now" in r.json()["note"]
    assert GitHubActivity.objects.count() == 3  # the PR in the issues list is skipped
    commit = GitHubActivity.objects.get(kind="commit")
    assert commit.title == "GRN-1 add cart" and [str(t.pk) for t in commit.tasks.all()] == [task["id"]]
    # The project lead sees activity; filtered by task too. Clients see none.
    rows = ws["pm"].get(url(ws["org"], f"github-activity/?task={task['id']}")).json()
    assert {a["kind"] for a in rows} == {"commit", "pull_request"} and rows[0]["tasks"][0]["code"] == task["code"]
    assert ws["client"].get(url(ws["org"], "github-activity/")).json() == []
    # Linking twice is refused.
    again = ws["owner"].post(url(ws["org"], "integrations/github/repositories/"), {"full_name": "acme/web"}, format="json")
    assert again.status_code == 400


def _signed(secret, payload):
    body = json.dumps(payload).encode()
    return body, "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def test_webhook_checks_signature_and_emits_workflow_event(ws, gh_settings, monkeypatch, api):
    connect(ws, monkeypatch)
    monkeypatch.setattr(http, "send", FakeHTTP(_repo_routes()))
    ws["owner"].post(url(ws["org"], "integrations/github/repositories/"),
                     {"full_name": "acme/web", "project": ws["project"]["id"]}, format="json")
    secret = Integration.objects.get().webhook_secret
    emitted = []
    monkeypatch.setattr(github.events, "emit", lambda event, **kw: emitted.append((event, kw)))
    payload = {"action": "closed", "repository": {"id": 555},
               "pull_request": {"number": 7, "title": "Checkout page", "html_url": "https://github.com/acme/web/pull/7",
                                "state": "closed", "merged": True, "merged_at": timezone.now().isoformat(),
                                "user": {"login": "dev"}, "updated_at": timezone.now().isoformat()}}
    body, sig = _signed(secret, payload)
    bad = api.post("/api/v1/integrations/github/webhook/", body, content_type="application/json",
                   HTTP_X_GITHUB_EVENT="pull_request", HTTP_X_HUB_SIGNATURE_256="sha256=" + "0" * 64)
    assert bad.status_code == 401 and not emitted
    ok = api.post("/api/v1/integrations/github/webhook/", body, content_type="application/json",
                  HTTP_X_GITHUB_EVENT="pull_request", HTTP_X_HUB_SIGNATURE_256=sig, HTTP_X_GITHUB_DELIVERY="d1")
    assert ok.status_code == 200, ok.content
    assert GitHubActivity.objects.get(kind="pull_request", number=7).state == "merged"
    event, kw = emitted[0]
    assert event == "github.event" and kw["objects"]["project"].pk is not None
    snap = github.events.snap_github(kw["objects"]["github"])
    assert snap["event"] == "pull_request" and snap["state"] == "merged" and snap["repository"] == "acme/web"
    # The trigger filters by event and state.
    wf = type("W", (), {"graph": {"nodes": [{"id": "t", "type": "github.event",
                                             "config": {"event": "pull_request", "state": "merged"}}]}})
    assert engine.trigger_matches(wf, {"github": snap})
    assert not engine.trigger_matches(wf, {"github": {**snap, "state": "open"}})
    assert not engine.trigger_matches(wf, {"github": {**snap, "event": "push"}})


def test_unlinked_repo_webhook_is_ignored(api):
    r = api.post("/api/v1/integrations/github/webhook/", b'{"repository": {"id": 1}}', content_type="application/json",
                 HTTP_X_GITHUB_EVENT="push")
    assert r.status_code == 202


def test_disconnect_deletes_tokens_and_repos(ws, gh_settings, monkeypatch):
    connect(ws, monkeypatch)
    monkeypatch.setattr(http, "send", FakeHTTP(_repo_routes()))
    ws["owner"].post(url(ws["org"], "integrations/github/repositories/"), {"full_name": "acme/web"}, format="json")
    assert ws["owner"].post(url(ws["org"], "integrations/github/disconnect/")).status_code == 204
    assert not Integration.objects.exists() and not GitHubRepository.objects.exists()


# --- Stripe --------------------------------------------------------------------------
@pytest.fixture
def stripe_on(settings):
    settings.PAYMENTS_MODE, settings.STRIPE_SECRET_KEY = "stripe", "sk_test_FAKE"
    settings.STRIPE_WEBHOOK_SECRET, settings.STRIPE_API_BASE = "whsec_FAKE", "https://api.stripe.test"
    return settings


def sent_invoice(ws):
    inv = ws["owner"].post(url(ws["org"], "invoices/"), {
        "client": ws["client_rec"]["id"], "project": ws["project"]["id"],
        "items": [{"description": "Design", "quantity": "1", "unit_price": "250.50"}]}, format="json").json()
    ws["owner"].post(url(ws["org"], f"invoices/{inv['id']}/send/"))
    return inv


def stripe_event(secret, payload, ts=None):
    body = json.dumps(payload).encode()
    ts = ts or int(time.time())
    sig = hmac.new(secret.encode(), f"{ts}.".encode() + body, hashlib.sha256).hexdigest()
    return body, f"t={ts},v1={sig}"


def test_stripe_checkout_and_signed_webhook(ws, stripe_on, monkeypatch, api):
    inv = sent_invoice(ws)
    fake = FakeHTTP({("POST", "https://api.stripe.test/v1/checkout/sessions"):
                     (200, {"id": "cs_test_1", "url": "https://checkout.stripe.test/pay/cs_test_1"})})
    monkeypatch.setattr(http, "send", fake)
    r = ws["client"].post(url(ws["org"], f"payments/invoices/{inv['id']}/checkout/"))
    assert r.status_code == 201, r.content
    assert r.json()["checkout_url"].startswith("https://checkout.stripe.test/")
    form = fake.calls[0][2]["form"]
    assert form["line_items[0][price_data][unit_amount]"] == "25050" and form["metadata[invoice_id]"] == inv["id"]
    assert "card" not in json.dumps(form).lower()  # no card details are sent or stored by us
    event = {"type": "checkout.session.completed", "data": {"object": {
        "id": "cs_test_1", "payment_status": "paid", "amount_total": 25050, "currency": "usd", "payment_intent": "pi_1"}}}
    body, sig = stripe_event("whsec_FAKE", event)
    assert api.post("/api/v1/integrations/stripe/webhook/", body, content_type="application/json",
                    HTTP_STRIPE_SIGNATURE=sig.replace("v1=", "v1=00")).status_code == 400
    old_body, old_sig = stripe_event("whsec_FAKE", event, ts=int(time.time()) - 3600)
    assert api.post("/api/v1/integrations/stripe/webhook/", old_body, content_type="application/json",
                    HTTP_STRIPE_SIGNATURE=old_sig).status_code == 400  # replayed too late
    assert not Payment.objects.exists()
    ok = api.post("/api/v1/integrations/stripe/webhook/", body, content_type="application/json", HTTP_STRIPE_SIGNATURE=sig)
    assert ok.status_code == 200, ok.content
    pay = Payment.objects.get()
    assert pay.method == "card" and not pay.is_simulated and pay.reference == "pi_1" and str(pay.amount) == "250.50"
    assert Invoice.objects.get(pk=inv["id"]).status == "paid"
    assert StripeCheckout.objects.get().status == "paid"
    # Stripe retries the same event: no second payment.
    api.post("/api/v1/integrations/stripe/webhook/", body, content_type="application/json", HTTP_STRIPE_SIGNATURE=sig)
    assert Payment.objects.count() == 1


def test_checkout_refused_outside_stripe_mode(ws):
    inv = sent_invoice(ws)
    r = ws["client"].post(url(ws["org"], f"payments/invoices/{inv['id']}/checkout/"))
    assert r.status_code == 400 and r.json()["error"]["code"] == "payments_off"


# --- calendar ----------------------------------------------------------------------
def test_calendar_feed(ws, api):
    p = ws["project"]
    Milestone.objects.create(project_id=p["id"], title="Beta launch", due_date=timezone.localdate() + timedelta(days=5))
    sent_invoice(ws)
    created = ws["client"].post(url(ws["org"], "calendar-feed/")).json()
    token = created["url"].rsplit("/", 1)[1].removesuffix(".ics")
    r = api.get(f"/api/v1/calendar/{token}.ics")
    assert r.status_code == 200 and r["Content-Type"].startswith("text/calendar")
    text = r.content.decode()
    assert "BEGIN:VCALENDAR" in text and "Milestone: Beta launch" in text and "Invoice INV-" in text
    assert ws["client"].get(url(ws["org"], "calendar-feed/")).json()["exists"] is True
    # Rotating kills the old URL; revoking kills the new one.
    new = ws["client"].post(url(ws["org"], "calendar-feed/")).json()["url"].rsplit("/", 1)[1].removesuffix(".ics")
    assert api.get(f"/api/v1/calendar/{token}.ics").status_code == 404
    ws["client"].post(url(ws["org"], "calendar-feed/revoke/"))
    assert api.get(f"/api/v1/calendar/{new}.ics").status_code == 404


# --- email ---------------------------------------------------------------------------
def test_email_only_approved_drafts_to_client_contacts(ws):
    draft = CommunicationDraft.objects.create(organization=ws["org"], client_id=ws["client_rec"]["id"], kind="update", created_by=ws["people"][rbac.PROJECT_MANAGER],
                                              subject="Weekly update", body="All good this week.")
    path = url(ws["org"], f"email/drafts/{draft.pk}/send/")
    r = ws["pm"].post(path, {"recipients": ["billing@greenleaf.test"]}, format="json")
    assert r.status_code == 400 and r.json()["error"]["code"] == "not_approved"
    draft.status = CommunicationDraft.Status.APPROVED
    draft.save()
    r = ws["pm"].post(path, {"recipients": ["stranger@evil.test"]}, format="json")
    assert r.status_code == 400 and r.json()["error"]["code"] == "bad_recipient"
    assert ws["dev"].post(path, {"recipients": ["billing@greenleaf.test"]}, format="json").status_code == 403
    rec = ws["pm"].get(url(ws["org"], f"email/drafts/{draft.pk}/recipients/")).json()
    assert "billing@greenleaf.test" in rec["recipients"] and "client@acme.test" in rec["recipients"]
    r = ws["pm"].post(path, {"recipients": ["billing@greenleaf.test"]}, format="json")
    assert r.status_code == 201 and r.json()["status"] == "sent"
    assert len(mail.outbox) == 1 and mail.outbox[0].subject == "Weekly update"
    assert mail.outbox[0].reply_to == ["project_manager@acme.test"]
    assert ws["pm"].get(url(ws["org"], "email/deliveries/")).json()[0]["recipients"] == ["billing@greenleaf.test"]


def test_email_failure_is_logged_not_faked(ws, monkeypatch):
    draft = CommunicationDraft.objects.create(organization=ws["org"], client_id=ws["client_rec"]["id"], kind="update", created_by=ws["people"][rbac.PROJECT_MANAGER],
                                              subject="Hi", body="Body", status="approved")

    def boom(self, fail_silently=False):
        raise OSError("connection refused")

    monkeypatch.setattr("django.core.mail.EmailMessage.send", boom)
    r = ws["pm"].post(url(ws["org"], f"email/drafts/{draft.pk}/send/"), {"recipients": ["billing@greenleaf.test"]},
                      format="json")
    assert r.status_code == 502 and r.json()["error"]["code"] == "send_failed"
    assert ws["pm"].get(url(ws["org"], "email/deliveries/")).json()[0]["status"] == "failed"
