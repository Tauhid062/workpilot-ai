"""GitHub: OAuth connection, repository linking, activity sync and webhooks.

The OAuth token is stored encrypted on Integration and is used only here, on
the server. Nothing in this module returns it to a view.
"""
import hashlib
import hmac
import json
import logging
import re
import secrets
import urllib.parse

from django.conf import settings
from django.core import signing
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from apps.core import audit
from apps.core.exceptions import ServiceError
from apps.organizations.models import OrganizationMembership
from apps.projects.models import Task
from apps.workflows import events

from . import http
from .models import GitHubActivity, GitHubRepository, Integration

log = logging.getLogger(__name__)
SCOPES = "repo admin:repo_hook read:user"
STATE_SALT = "workpilot.github.oauth"
STATE_MAX_AGE = 600
TASK_CODE = re.compile(r"\b([A-Z][A-Z0-9]{1,5})-(\d{1,6})\b")
HOOK_EVENTS = ["push", "pull_request", "issues"]
SYNC_PAGE = 30


def is_configured():
    return bool(settings.GITHUB_CLIENT_ID and settings.GITHUB_CLIENT_SECRET)


def callback_url():
    return f"{settings.PUBLIC_API_URL}/api/v1/integrations/github/callback/"


def webhook_url():
    return f"{settings.PUBLIC_API_URL}/api/v1/integrations/github/webhook/"


def _require_configured():
    if not is_configured():
        raise ServiceError("GitHub isn't set up on this server yet. An admin needs to add GITHUB_CLIENT_ID and "
                           "GITHUB_CLIENT_SECRET (see the README).", code="not_configured", status_code=400)


def get_integration(org_id):
    return Integration.objects.filter(organization_id=org_id, provider=Integration.Provider.GITHUB).first()


def require_integration(org_id):
    integ = get_integration(org_id)
    if integ is None:
        raise ServiceError("Connect GitHub first.", code="not_connected", status_code=400)
    return integ


# --- OAuth --------------------------------------------------------------------
def authorize_url(membership):
    _require_configured()
    nonce = secrets.token_urlsafe(16)
    cache.set(f"github-oauth:{nonce}", str(membership.pk), STATE_MAX_AGE)
    state = signing.dumps({"m": str(membership.pk), "n": nonce}, salt=STATE_SALT)
    query = urllib.parse.urlencode({"client_id": settings.GITHUB_CLIENT_ID, "redirect_uri": callback_url(),
                                    "scope": SCOPES, "state": state, "allow_signup": "false"})
    return f"{settings.GITHUB_OAUTH_BASE}/login/oauth/authorize?{query}"


def _membership_from_state(state):
    try:
        data = signing.loads(state, salt=STATE_SALT, max_age=STATE_MAX_AGE)
    except signing.BadSignature as exc:
        raise ServiceError("That GitHub sign-in link has expired. Start again.", code="bad_state") from exc
    key = f"github-oauth:{data.get('n')}"
    if cache.get(key) != data.get("m"):
        raise ServiceError("That GitHub sign-in link was already used or has expired.", code="bad_state")
    cache.delete(key)
    membership = (OrganizationMembership.objects.select_related("organization", "role", "user")
                  .filter(pk=data["m"], status=OrganizationMembership.Status.ACTIVE).first())
    if membership is None or not membership.has_perm("integrations.manage"):
        raise ServiceError("You don't have permission to connect GitHub.", code="forbidden", status_code=403)
    return membership


def complete_oauth(*, code, state, request=None):
    """Exchanges the OAuth code for a token and stores it encrypted."""
    _require_configured()
    membership = _membership_from_state(state)
    if not code:
        raise ServiceError("GitHub didn't send a sign-in code.", code="no_code")
    body, _ = http.request("POST", f"{settings.GITHUB_OAUTH_BASE}/login/oauth/access_token",
                           headers={"Accept": "application/json"},
                           form={"client_id": settings.GITHUB_CLIENT_ID, "client_secret": settings.GITHUB_CLIENT_SECRET,
                                 "code": code, "redirect_uri": callback_url()})
    token = (body or {}).get("access_token") if isinstance(body, dict) else None
    if not token:
        raise ServiceError("GitHub didn't accept the sign-in. Try connecting again.", code="oauth_failed")
    user, _ = http.request("GET", f"{settings.GITHUB_API_BASE}/user", headers=_headers(token))
    integ = get_integration(membership.organization_id) or Integration(
        organization_id=membership.organization_id, provider=Integration.Provider.GITHUB)
    integ.access_token = token
    integ.scopes = (body.get("scope") or "")[:300]
    integ.account_login = (user or {}).get("login", "")[:120]
    integ.account_id = str((user or {}).get("id", ""))[:60]
    integ.status = Integration.Status.CONNECTED
    integ.last_error = ""
    integ.connected_by = membership.user
    if not integ.webhook_secret:
        integ.webhook_secret = secrets.token_hex(32)
    integ.save()
    audit.record("integration.github.connected", request=request, actor=membership.user,
                 organization=membership.organization, target=integ, account=integ.account_login)
    return integ


def disconnect(integ, *, membership, request=None):
    for repo in integ.repositories.all():
        _delete_hook(integ, repo)
    try:  # revoke the grant on GitHub's side; the local token is deleted either way
        http.send("DELETE", f"{settings.GITHUB_API_BASE}/applications/{settings.GITHUB_CLIENT_ID}/grant",
                  headers={**_basic_auth(), "Accept": "application/vnd.github+json"},
                  json_body={"access_token": integ.access_token})
    except http.ProviderError:
        log.warning("could not revoke the GitHub grant for %s", integ.pk)
    audit.record("integration.github.disconnected", request=request, organization=membership.organization,
                 target=integ, account=integ.account_login)
    integ.delete()


def _basic_auth():
    import base64

    raw = f"{settings.GITHUB_CLIENT_ID}:{settings.GITHUB_CLIENT_SECRET}".encode()
    return {"Authorization": "Basic " + base64.b64encode(raw).decode()}


# --- API ------------------------------------------------------------------------
def _headers(token):
    return {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28"}


def api(integ, method, path, **kw):
    try:
        body, _ = http.request(method, f"{settings.GITHUB_API_BASE}{path}", headers=_headers(integ.access_token), **kw)
        return body
    except http.ProviderError as exc:
        if exc.status == 401:
            integ.status, integ.last_error = Integration.Status.ERROR, "GitHub access was revoked. Connect again."
            integ.save(update_fields=["status", "last_error", "updated_at"])
            raise ServiceError(integ.last_error, code="github_revoked", status_code=400) from exc
        if exc.status == 404:
            raise ServiceError("GitHub couldn't find that repository, or this account can't see it.",
                               code="github_not_found", status_code=400) from exc
        raise ServiceError(f"GitHub: {exc}", code="github_error", status_code=502) from exc


def available_repositories(integ):
    rows = api(integ, "GET", "/user/repos?per_page=100&sort=updated&affiliation=owner,collaborator,organization_member")
    linked = set(GitHubRepository.objects.filter(organization_id=integ.organization_id).values_list("github_id", flat=True))
    return [{"github_id": r["id"], "full_name": r["full_name"], "private": r.get("private", False),
             "html_url": r.get("html_url", ""), "description": (r.get("description") or "")[:200],
             "updated_at": r.get("updated_at"), "linked": r["id"] in linked} for r in rows or []]


def link_repository(*, membership, full_name, project=None, request=None):
    integ = require_integration(membership.organization_id)
    # owner/name only; a part made of dots alone ("..") would walk to another API path.
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", full_name or "") or any(
            set(part) <= {"."} for part in full_name.split("/")):
        raise ServiceError("Give the repository as owner/name.", code="bad_repo")
    data = api(integ, "GET", f"/repos/{full_name}")
    repo, created = GitHubRepository.objects.get_or_create(
        organization_id=membership.organization_id, github_id=data["id"],
        defaults={"integration": integ, "full_name": data["full_name"], "html_url": data["html_url"],
                  "is_private": data.get("private", False), "default_branch": data.get("default_branch", ""),
                  "project": project})
    if not created:
        raise ServiceError("That repository is already linked.", code="already_linked")
    note = _create_hook(integ, repo)
    audit.record("integration.github.repo_linked", request=request, organization=membership.organization,
                 target=repo, repository=repo.full_name)
    sync_repository(repo)
    return repo, note


def _create_hook(integ, repo):
    if not settings.GITHUB_WEBHOOKS:
        return "Live updates are off on this server, so use Sync now to pull new activity."
    try:
        hook = api(integ, "POST", f"/repos/{repo.full_name}/hooks", json_body={
            "name": "web", "active": True, "events": HOOK_EVENTS,
            "config": {"url": webhook_url(), "content_type": "json", "secret": integ.webhook_secret, "insecure_ssl": "0"}})
    except ServiceError as exc:
        return f"Linked, but GitHub wouldn't add the webhook ({exc.detail}). Use Sync now for updates."
    repo.webhook_id = hook.get("id")
    repo.save(update_fields=["webhook_id", "updated_at"])
    return ""


def _delete_hook(integ, repo):
    if repo.webhook_id:
        try:
            api(integ, "DELETE", f"/repos/{repo.full_name}/hooks/{repo.webhook_id}")
        except ServiceError:
            log.info("webhook %s on %s was already gone", repo.webhook_id, repo.full_name)


def unlink_repository(repo, *, membership, request=None):
    _delete_hook(repo.integration, repo)
    audit.record("integration.github.repo_unlinked", request=request, organization=membership.organization,
                 target=repo, repository=repo.full_name)
    repo.delete()


# --- activity ---------------------------------------------------------------------
def _when(value):
    return parse_datetime(value) if value else timezone.now()


def link_tasks(activity, text):
    codes = {(k, int(n)) for k, n in TASK_CODE.findall(text or "")}
    if not codes:
        return []
    found = []
    for key, number in codes:
        found += list(Task.objects.filter(organization_id=activity.organization_id, project__key__iexact=key,
                                          number=number))
    if found:
        activity.tasks.add(*found)
    return found


def upsert(repo, *, kind, external_id, title, url, author="", state="", occurred_at=None, number=None, text=""):
    activity, created = GitHubActivity.objects.update_or_create(
        repository=repo, kind=kind, external_id=str(external_id)[:80],
        defaults={"organization_id": repo.organization_id, "title": (title or "(no title)")[:300], "url": url[:400],
                  "author": (author or "")[:120], "state": state, "number": number,
                  "occurred_at": occurred_at or timezone.now()})
    link_tasks(activity, f"{title}\n{text}")
    return activity, created


def _pr_state(pr):
    return "merged" if pr.get("merged_at") or pr.get("merged") else pr.get("state", "")


def sync_repository(repo):
    """Pulls the latest commits, pull requests and issues. Returns counts."""
    integ = repo.integration
    path = f"/repos/{repo.full_name}"
    counts = {"commits": 0, "pull_requests": 0, "issues": 0}
    for c in api(integ, "GET", f"{path}/commits?per_page={SYNC_PAGE}") or []:
        info = c.get("commit") or {}
        message = info.get("message", "")
        upsert(repo, kind=GitHubActivity.Kind.COMMIT, external_id=c["sha"], title=message.splitlines()[0] if message else "",
               url=c.get("html_url", ""), author=(c.get("author") or {}).get("login") or (info.get("author") or {}).get("name", ""),
               occurred_at=_when((info.get("author") or {}).get("date")), text=message)
        counts["commits"] += 1
    for pr in api(integ, "GET", f"{path}/pulls?state=all&sort=updated&direction=desc&per_page={SYNC_PAGE}") or []:
        upsert(repo, kind=GitHubActivity.Kind.PULL_REQUEST, external_id=pr["number"], number=pr["number"], title=pr["title"],
               url=pr["html_url"], author=(pr.get("user") or {}).get("login", ""), state=_pr_state(pr),
               occurred_at=_when(pr.get("updated_at")), text=f"{pr.get('body') or ''}\n{(pr.get('head') or {}).get('ref', '')}")
        counts["pull_requests"] += 1
    for issue in api(integ, "GET", f"{path}/issues?state=all&sort=updated&direction=desc&per_page={SYNC_PAGE}") or []:
        if "pull_request" in issue:
            continue
        upsert(repo, kind=GitHubActivity.Kind.ISSUE, external_id=issue["number"], number=issue["number"],
               title=issue["title"], url=issue["html_url"], author=(issue.get("user") or {}).get("login", ""),
               state=issue.get("state", ""), occurred_at=_when(issue.get("updated_at")), text=issue.get("body") or "")
        counts["issues"] += 1
    repo.last_synced_at = timezone.now()
    repo.save(update_fields=["last_synced_at", "updated_at"])
    return counts


# --- webhooks ------------------------------------------------------------------------
def verify_signature(secret, body, header):
    if not secret or not header or not header.startswith("sha256="):
        return False
    expected = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header)


def handle_webhook(body, headers):
    """Returns (status_code, message). Only repositories whose workspace
    secret signed the delivery are touched."""
    event = headers.get("X-GitHub-Event", "")
    delivery = headers.get("X-GitHub-Delivery", "")[:80]
    try:
        payload = json.loads(body or b"{}")
    except ValueError:
        return 400, "Not JSON."
    repo_id = (payload.get("repository") or {}).get("id")
    candidates = GitHubRepository.objects.filter(github_id=repo_id).select_related("integration", "project")
    repos = [r for r in candidates if verify_signature(r.integration.webhook_secret, body,
                                                        headers.get("X-Hub-Signature-256", ""))]
    if not repos:
        return (401, "Bad signature.") if candidates else (202, "Repository isn't linked.")
    if event == "ping":
        return 200, "pong"
    for repo in repos:
        with transaction.atomic():
            for activity, action in _apply(repo, event, payload):
                activity.event_name, activity.event_action = event, action
                events.emit("github.event", organization_id=repo.organization_id,
                            objects={"github": activity, "project": repo.project},
                            key=f"github:{delivery or activity.pk}:{activity.pk}")
            repo.last_event_at = timezone.now()
            repo.save(update_fields=["last_event_at", "updated_at"])
    return 200, "ok"


def _apply(repo, event, p):
    out = []
    if event == "push":
        for c in (p.get("commits") or [])[:100]:
            msg = c.get("message", "")
            a, _ = upsert(repo, kind=GitHubActivity.Kind.COMMIT, external_id=c["id"], title=msg.splitlines()[0] if msg else "",
                          url=c.get("url", ""), author=(c.get("author") or {}).get("username") or (c.get("author") or {}).get("name", ""),
                          occurred_at=_when(c.get("timestamp")), text=msg)
            out.append((a, "pushed"))
    elif event == "pull_request" and p.get("pull_request"):
        pr = p["pull_request"]
        a, _ = upsert(repo, kind=GitHubActivity.Kind.PULL_REQUEST, external_id=pr["number"], number=pr["number"],
                      title=pr.get("title", ""), url=pr.get("html_url", ""), author=(pr.get("user") or {}).get("login", ""),
                      state=_pr_state(pr), occurred_at=_when(pr.get("updated_at")),
                      text=f"{pr.get('body') or ''}\n{(pr.get('head') or {}).get('ref', '')}")
        out.append((a, p.get("action", "")))
    elif event == "issues" and p.get("issue"):
        issue = p["issue"]
        a, _ = upsert(repo, kind=GitHubActivity.Kind.ISSUE, external_id=issue["number"], number=issue["number"],
                      title=issue.get("title", ""), url=issue.get("html_url", ""),
                      author=(issue.get("user") or {}).get("login", ""), state=issue.get("state", ""),
                      occurred_at=_when(issue.get("updated_at")), text=issue.get("body") or "")
        out.append((a, p.get("action", "")))
    return out
