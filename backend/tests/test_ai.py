"""Phase 3: AI features. Runs against the deterministic demo provider, plus a
mocked Anthropic client for the real provider's request and error handling."""
from types import SimpleNamespace
from unittest import mock

import anthropic
import httpx2 as httpx
import pytest

from apps.ai_assistant import schemas
from apps.ai_assistant.models import AIMessage, ProjectPlan, ProjectRequirement, UsageRecord
from apps.ai_assistant.providers import get_provider
from apps.ai_assistant.providers.anthropic_provider import AnthropicProvider
from apps.ai_assistant.providers.demo import demo_communication, demo_plan, demo_requirements
from apps.core import rbac
from apps.core.exceptions import ServiceError
from apps.organizations.models import OrganizationMembership
from apps.organizations.services import system_role
from apps.projects.models import Milestone, Project, Task

pytestmark = pytest.mark.django_db

SHOP = (
    "We need an online shop for handmade soap. Customers sign up, browse a product catalog, add items to a cart "
    "and pay with bKash or card. Staff manage stock from an admin dashboard and get email notifications for orders."
)


def url(org, path):
    return f"/api/v1/organizations/{org.id}/{path}"


@pytest.fixture
def ws(company, make_user, auth_client):
    org, people = company
    owner = auth_client(people["owner"], org)
    client_rec = owner.post(url(org, "clients/"), {"name": "Greenleaf", "portal_user_ids": [str(people[rbac.CLIENT].id)]}).json()
    project = owner.post(
        url(org, "projects/"),
        {"name": "Greenleaf Storefront", "client": client_rec["id"], "lead": str(people[rbac.PROJECT_MANAGER].id),
         "member_ids": [str(people[rbac.DEVELOPER].id)], "due_date": "2020-01-31"},
    ).json()
    hidden = owner.post(url(org, "projects/"), {"name": "Secret Internal"}).json()
    return {
        "org": org, "people": people, "owner": owner, "client": client_rec, "project": project, "hidden": hidden,
        "pm": auth_client(people[rbac.PROJECT_MANAGER], org),
        "dev": auth_client(people[rbac.DEVELOPER], org),
        "cli": auth_client(people[rbac.CLIENT], org),
    }


# --- providers and schemas ----------------------------------------------------
def test_demo_provider_selected_without_key(settings):
    settings.AI_PROVIDER, settings.ANTHROPIC_API_KEY = "demo", ""
    assert get_provider().is_demo


def test_anthropic_without_key_is_a_clear_error(settings):
    settings.AI_PROVIDER, settings.ANTHROPIC_API_KEY = "anthropic", ""
    with pytest.raises(ServiceError) as exc:
        get_provider()
    assert exc.value.get_codes() == "ai_not_configured"


def test_demo_outputs_match_schemas():
    schemas.validate(demo_requirements(SHOP), schemas.REQUIREMENT_ANALYSIS)
    schemas.validate(demo_plan({"description": SHOP, "team_size": 3, "deadline": "2030-01-01"}), schemas.PROJECT_PLAN)
    for kind in ("email", "client_update", "progress_summary", "meeting_agenda", "meeting_notes", "follow_up", "rewrite"):
        for tone in ("professional", "friendly", "formal", "concise"):
            out = demo_communication({"kind": kind, "tone": tone, "project": None, "recipient_name": "Ana",
                                      "sender_name": "Olivia", "instructions": "Share the new date.",
                                      "source_text": "Ana will send logos by Friday. We agreed on blue."})
            schemas.validate(out, schemas.COMMUNICATION)


def test_demo_is_deterministic_and_reads_keywords():
    a, b = demo_requirements(SHOP), demo_requirements(SHOP)
    assert a == b
    names = [m["name"] for m in a["modules"]]
    assert {"Product catalog", "Cart and checkout", "Payments", "Admin dashboard"} <= set(names)
    assert "Budget range" in a["missing_requirements"]


def test_schema_validation_rejects_bad_output():
    bad = demo_requirements(SHOP)
    bad["risks"][0]["impact"] = "catastrophic"
    with pytest.raises(ServiceError) as exc:
        schemas.validate(bad, schemas.REQUIREMENT_ANALYSIS)
    assert exc.value.get_codes() == "ai_bad_output"


def test_plan_labels_budget_and_deadline_as_estimates():
    plan = demo_plan({"description": SHOP, "team_size": 2, "budget": "5000", "start_date": "2030-01-01", "deadline": "2030-02-01"})
    assert "estimate" in plan["timeline_note"].lower()
    assert "tight" in plan["timeline_note"]
    assert "5000" in plan["budget_note"]


# --- Anthropic provider with a mocked client ----------------------------------
def _fake_response(text='{"subject": "Hi", "body": "Hello", "key_points": []}', stop="end_turn"):
    return SimpleNamespace(
        content=[SimpleNamespace(type="text", text=text)], stop_reason=stop, stop_details=None, model="claude-opus-5-5",
        usage=SimpleNamespace(input_tokens=120, output_tokens=40, cache_read_input_tokens=0, cache_creation_input_tokens=0),
        _request_id="req_test",
    )


@pytest.fixture
def anthropic_on(settings):
    settings.AI_PROVIDER, settings.ANTHROPIC_API_KEY = "anthropic", "sk-ant-test-placeholder"
    settings.AI_REFUSAL_FALLBACKS = "default"
    settings.AI_MODEL, settings.AI_EFFORT = "claude-opus-5-5", "medium"


def test_anthropic_generate_sends_schema_effort_and_fallbacks(anthropic_on):
    provider = AnthropicProvider()
    with mock.patch.object(provider.client.beta.messages, "create", return_value=_fake_response()) as create:
        result = provider.generate(task="communication", system="s", prompt="p", schema=schemas.COMMUNICATION, context={})
    kwargs = create.call_args.kwargs
    assert kwargs["model"] == "claude-opus-5-5"
    assert kwargs["fallbacks"] == "default" and kwargs["betas"] == ["server-side-fallback-2026-07-01"]
    assert kwargs["output_config"]["format"]["schema"] == schemas.COMMUNICATION
    assert kwargs["output_config"]["effort"] == "medium"
    assert result.data["subject"] == "Hi" and result.usage.input_tokens == 120 and not result.is_demo


def _status_error(cls, code):
    req = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    return cls("boom", response=httpx.Response(code, request=req), body=None)


@pytest.mark.parametrize(
    ("exc", "code", "status"),
    [
        (lambda: _status_error(anthropic.RateLimitError, 429), "ai_rate_limited", 429),
        (lambda: _status_error(anthropic.AuthenticationError, 401), "ai_not_configured", 503),
        (lambda: _status_error(anthropic.BadRequestError, 400), "ai_request_rejected", 502),
        (lambda: anthropic.APITimeoutError(request=httpx.Request("POST", "https://x")), "ai_timeout", 504),
        (lambda: anthropic.APIConnectionError(request=httpx.Request("POST", "https://x")), "ai_unavailable", 503),
    ],
)
def test_anthropic_errors_become_clear_service_errors(anthropic_on, exc, code, status):
    provider = AnthropicProvider()
    with mock.patch.object(provider.client.beta.messages, "create", side_effect=exc()):
        with pytest.raises(ServiceError) as err:
            provider.generate(task="x", system="s", prompt="p", schema=schemas.COMMUNICATION, context={})
    assert err.value.get_codes() == code and err.value.status_code == status


@pytest.mark.parametrize(("stop", "code"), [("refusal", "ai_refused"), ("max_tokens", "ai_truncated")])
def test_anthropic_stop_reasons_are_not_treated_as_results(anthropic_on, stop, code):
    provider = AnthropicProvider()
    with mock.patch.object(provider.client.beta.messages, "create", return_value=_fake_response("", stop)):
        with pytest.raises(ServiceError) as err:
            provider.generate(task="x", system="s", prompt="p", schema=schemas.COMMUNICATION, context={})
    assert err.value.get_codes() == code


def test_failed_call_is_recorded_and_not_replaced_by_demo(ws, anthropic_on):
    with mock.patch(
        "apps.ai_assistant.providers.anthropic_provider.anthropic.Anthropic"
    ) as cls:
        cls.return_value.beta.messages.create.side_effect = _status_error(anthropic.RateLimitError, 429)
        res = ws["owner"].post(url(ws["org"], "ai/communication/generate/"), {"kind": "email", "instructions": "Say hello to the team."})
    assert res.status_code == 429 and res.json()["error"]["code"] == "ai_rate_limited"
    rec = UsageRecord.objects.get()
    assert rec.succeeded is False and rec.error_code == "ai_rate_limited" and rec.provider == "anthropic"
    assert not ws["owner"].get(url(ws["org"], "ai/communication/")).json()["results"]


def test_monthly_limit_blocks_real_calls(ws, anthropic_on, settings):
    settings.AI_MONTHLY_TOKEN_LIMIT = 100
    UsageRecord.objects.create(organization=ws["org"], feature="assistant", provider="anthropic", input_tokens=90, output_tokens=20)
    res = ws["owner"].post(url(ws["org"], "ai/communication/generate/"), {"kind": "email", "instructions": "Hello there team."})
    assert res.status_code == 429 and res.json()["error"]["code"] == "ai_limit_reached"


def test_status_never_returns_the_key(ws, anthropic_on):
    body = ws["dev"].get(url(ws["org"], "ai/status/")).json()
    assert body["provider"] == "anthropic" and body["model"] == "claude-opus-5-5"
    assert "sk-ant" not in str(body)


# --- requirement analyzer -----------------------------------------------------
def _analyze(c, org, **extra):
    return c.post(url(org, "ai/requirements/analyze/"), {"title": "Soap shop", "text": SHOP, **extra})


def test_analyze_creates_draft_without_project(ws):
    before = Project.objects.count()
    res = _analyze(ws["pm"], ws["org"])
    assert res.status_code == 201, res.json()
    body = res.json()
    assert body["is_demo"] is True and body["status"] == "draft"
    assert set(body["analysis"]) == set(schemas.REQUIREMENT_SECTIONS)
    assert all("id" in t for t in body["analysis"]["tasks"])
    assert Project.objects.count() == before
    assert UsageRecord.objects.filter(feature="requirements", is_demo=True, succeeded=True).count() == 1


def test_developer_cannot_use_the_analyzer(ws):
    assert _analyze(ws["dev"], ws["org"]).status_code == 403


def test_decisions_edits_and_regenerate(ws):
    org, pm = ws["org"], ws["pm"]
    req = _analyze(pm, org).json()
    task_id = req["analysis"]["tasks"][0]["id"]
    r = pm.post(url(org, f"ai/requirements/{req['id']}/decisions/"), {"section": "tasks", "item_id": task_id, "decision": "rejected"})
    assert r.json()["decisions"]["tasks"][task_id] == "rejected"
    bad = pm.post(url(org, f"ai/requirements/{req['id']}/decisions/"), {"section": "tasks", "item_id": "nope", "decision": "accepted"})
    assert bad.status_code == 400
    tasks = r.json()["analysis"]["tasks"]
    tasks[0]["title"] = "Kickoff with the client"
    edited = pm.post(url(org, f"ai/requirements/{req['id']}/sections/"), {"section": "tasks", "value": tasks}, format="json").json()
    assert edited["analysis"]["tasks"][0]["title"] == "Kickoff with the client"
    assert edited["decisions"]["tasks"][task_id] == "rejected"  # the decision survives the edit
    invalid = [{**tasks[0], "priority": "whenever"}]
    assert pm.post(url(org, f"ai/requirements/{req['id']}/sections/"), {"section": "tasks", "value": invalid}, format="json").status_code == 502
    regen = pm.post(url(org, f"ai/requirements/{req['id']}/regenerate/"), {"section": "tasks"}).json()
    assert "tasks" not in regen["decisions"]


def test_convert_needs_confirmation_and_skips_rejected(ws):
    org, pm = ws["org"], ws["pm"]
    req = _analyze(pm, org).json()
    rejected = req["analysis"]["tasks"][1]
    pm.post(url(org, f"ai/requirements/{req['id']}/decisions/"), {"section": "tasks", "item_id": rejected["id"], "decision": "rejected"})
    assert pm.post(url(org, f"ai/requirements/{req['id']}/convert/"), {"confirm": False}).status_code == 400
    assert not Project.objects.filter(name="Soap shop").exists()
    res = pm.post(url(org, f"ai/requirements/{req['id']}/convert/"),
                  {"confirm": True, "client_id": ws["client"]["id"], "start_date": "2030-01-06"})
    assert res.status_code == 201, res.json()
    project = Project.objects.get(pk=res.json()["project_id"])
    titles = set(project.tasks.values_list("title", flat=True))
    assert rejected["title"] not in titles and len(titles) == len(req["analysis"]["tasks"]) - 1
    assert project.milestones.count() == 3 and all(m.due_date for m in project.milestones.all())
    assert project.tasks.filter(milestone__isnull=False).exists()
    assert project.client_id is not None
    again = pm.post(url(org, f"ai/requirements/{req['id']}/convert/"), {"confirm": True})
    assert again.status_code == 400 and again.json()["error"]["code"] == "already_converted"


def test_client_sees_only_own_analyses_and_cannot_convert(ws, make_user, auth_client):
    org = ws["org"]
    mine = _analyze(ws["cli"], org).json()
    assert mine["client"]["id"] == ws["client"]["id"]
    team = _analyze(ws["pm"], org).json()
    ids = [r["id"] for r in ws["cli"].get(url(org, "ai/requirements/")).json()["results"]]
    assert ids == [mine["id"]]
    assert ws["cli"].get(url(org, f"ai/requirements/{team['id']}/")).status_code == 404
    assert ws["cli"].post(url(org, f"ai/requirements/{mine['id']}/convert/"), {"confirm": True}).status_code == 403
    # The team doesn't see a client's draft until it is shared.
    assert ws["pm"].get(url(org, f"ai/requirements/{mine['id']}/")).status_code == 404
    shared = ws["cli"].post(url(org, f"ai/requirements/{mine['id']}/share/")).json()
    assert shared["status"] == "shared" and shared["client_request"]
    assert ws["pm"].get(url(org, f"ai/requirements/{mine['id']}/")).status_code == 200
    # Another client of the same workspace sees none of it.
    other = make_user("c2@acme.test", full_name="Other Client")
    OrganizationMembership.objects.create(organization=org, user=other, role=system_role(rbac.CLIENT))
    oc = auth_client(other, org)
    assert oc.get(url(org, "ai/requirements/")).json()["results"] == []
    assert oc.post(url(org, "ai/requirements/analyze/"), {"text": SHOP, "client_id": ws["client"]["id"]}).status_code == 403


def test_other_workspace_gets_404(ws, other_company, auth_client):
    req = _analyze(ws["pm"], ws["org"]).json()
    org2, owner2 = other_company
    c = auth_client(owner2, org2)
    assert c.get(url(ws["org"], f"ai/requirements/{req['id']}/")).status_code in (403, 404)
    assert c.get(url(org2, f"ai/requirements/{req['id']}/")).status_code == 404


# --- planner ------------------------------------------------------------------
def test_plan_review_then_apply_with_assignments(ws):
    org, pm, people = ws["org"], ws["pm"], ws["people"]
    OrganizationMembership.objects.filter(organization=org, user=people[rbac.DEVELOPER]).update(skills=["backend", "frontend"])
    res = pm.post(url(org, "ai/plans/generate/"), {"description": SHOP, "team_size": 2, "budget": "8000", "deadline": "2030-06-01"}, format="json")
    assert res.status_code == 201, res.json()
    plan = res.json()
    assert plan["status"] == "draft" and plan["is_demo"]
    suggestions = plan["assignee_suggestions"]
    build_key = next(t["key"] for t in plan["plan"]["tasks"] if t["phase"] == "Build")
    assert suggestions[build_key]["user_id"] == str(people[rbac.DEVELOPER].id)
    before = Task.objects.count()
    assert pm.post(url(org, f"ai/plans/{plan['id']}/apply/"), {"confirm": False}).status_code == 400
    assert Task.objects.count() == before
    applied = pm.post(url(org, f"ai/plans/{plan['id']}/apply/"),
                      {"confirm": True, "name": "Soap shop build", "start_date": "2030-01-06",
                       "assignments": {build_key: suggestions[build_key]["user_id"]}}, format="json")
    assert applied.status_code == 201, applied.json()
    project = Project.objects.get(pk=applied.json()["project_id"])
    assert project.tasks.count() == len(plan["plan"]["tasks"])
    assert project.tasks.get(title=next(t["title"] for t in plan["plan"]["tasks"] if t["key"] == build_key)).assignee == people[rbac.DEVELOPER]
    assert project.tasks.filter(description__contains="Depends on: T1 ").exists()
    assert ProjectPlan.objects.get(pk=plan["id"]).status == "applied"
    assert pm.post(url(org, f"ai/plans/{plan['id']}/apply/"), {"confirm": True}).status_code == 409


def test_planner_blocked_for_developer_and_client(ws):
    for c in (ws["dev"], ws["cli"]):
        assert c.post(url(ws["org"], "ai/plans/generate/"), {"description": SHOP}, format="json").status_code == 403


def test_apply_to_existing_project_checks_manage_rights(ws):
    org = ws["org"]
    plan = ws["owner"].post(url(org, "ai/plans/generate/"), {"description": SHOP}, format="json").json()
    # The PM doesn't lead or belong to the hidden project.
    res = ws["pm"].post(url(org, f"ai/plans/{plan['id']}/apply/"), {"confirm": True, "project_id": ws["hidden"]["id"]}, format="json")
    assert res.status_code == 404
    ok = ws["owner"].post(url(org, f"ai/plans/{plan['id']}/apply/"), {"confirm": True, "project_id": ws["hidden"]["id"]}, format="json")
    assert ok.status_code == 201 and Milestone.objects.filter(project_id=ws["hidden"]["id"]).count() == 3


# --- communication ------------------------------------------------------------
def test_draft_uses_real_project_facts_and_needs_approval(ws):
    org, pm, project = ws["org"], ws["pm"], ws["project"]
    pm.post(url(org, "tasks/"), {"project": project["id"], "title": "Build cart", "status": "done"})
    res = pm.post(url(org, "ai/communication/generate/"), {"kind": "client_update", "tone": "friendly", "project_id": project["id"]})
    assert res.status_code == 201, res.json()
    draft = res.json()
    assert draft["status"] == "draft" and "Build cart" in draft["body"] and draft["body"].startswith("Hi Greenleaf!")
    approved = pm.post(url(org, f"ai/communication/{draft['id']}/approve/")).json()
    assert approved["status"] == "approved"
    edited = pm.patch(url(org, f"ai/communication/{draft['id']}/"), {"body": "Hi Greenleaf, short update."}).json()
    assert edited["status"] == "draft" and edited["approved_by"] is None
    # Drafts are personal.
    assert ws["owner"].get(url(org, f"ai/communication/{draft['id']}/")).status_code == 404


def test_draft_cannot_use_project_the_user_cannot_see(ws):
    res = ws["pm"].post(url(ws["org"], "ai/communication/generate/"), {"kind": "client_update", "project_id": ws["hidden"]["id"]})
    assert res.status_code == 404
    assert ws["cli"].post(url(ws["org"], "ai/communication/generate/"), {"kind": "email", "instructions": "Hello there"}).status_code == 403


# --- assistant ----------------------------------------------------------------
def _chat(c, org, text, conv=None):
    return c.post(url(org, "ai/assistant/chat/"), {"message": text, **({"conversation_id": conv} if conv else {})})


def test_assistant_overdue_projects_respects_visibility(ws):
    org = ws["org"]
    ws["owner"].patch(url(org, f"projects/{ws['hidden']['id']}/"), {"due_date": "2020-01-01"})
    pm_answer = _chat(ws["pm"], org, "Which projects are overdue?").json()
    text = pm_answer["message"]["content"]
    assert "Greenleaf Storefront" in text and "Secret Internal" not in text
    assert pm_answer["message"]["is_demo"] is True
    assert pm_answer["message"]["sources"][0]["type"] == "project"
    owner_text = _chat(ws["owner"], org, "Which projects are overdue?").json()["message"]["content"]
    assert "Secret Internal" in owner_text


def test_assistant_my_tasks_workload_invoices_and_history(ws):
    org, pm, people = ws["org"], ws["pm"], ws["people"]
    pm.post(url(org, "tasks/"), {"project": ws["project"]["id"], "title": "Write API", "assignee": str(people[rbac.PROJECT_MANAGER].id), "estimate_hours": "6"})
    first = _chat(pm, org, "Show my pending tasks").json()
    assert "Write API" in first["message"]["content"]
    conv = first["conversation"]["id"]
    assert "Project Manager" in _chat(pm, org, "Who has the highest workload?", conv).json()["message"]["content"]
    assert "aren't in WorkPilot yet" in _chat(pm, org, "Which invoices are unpaid?", conv).json()["message"]["content"]
    detail = pm.get(url(org, f"ai/assistant/conversations/{conv}/")).json()
    assert [m["role"] for m in detail["messages"]] == ["user", "assistant"] * 3
    # Conversations are private to their user.
    assert ws["owner"].get(url(org, f"ai/assistant/conversations/{conv}/")).status_code == 404


def test_workload_only_counts_projects_the_user_can_see(ws):
    org, people = ws["org"], ws["people"]
    ws["owner"].post(url(org, "tasks/"), {"project": ws["hidden"]["id"], "title": "Hidden work",
                                          "assignee": str(people[rbac.DEVELOPER].id), "estimate_hours": "30"})
    dev_text = _chat(ws["dev"], org, "Who has the highest workload?").json()["message"]["content"]
    owner_text = _chat(ws["owner"], org, "Who has the highest workload?").json()["message"]["content"]
    assert "Developer (Developer): 0 open tasks" in dev_text
    assert "Developer (Developer): 1 open tasks, 30 open hours" in owner_text


def test_client_cannot_use_assistant(ws):
    assert _chat(ws["cli"], ws["org"], "Show my pending tasks").status_code == 403


def _proposal(ws, membership_user, args, kind="create_task"):
    """Store a proposal the way the tool loop does, without needing a model."""
    from apps.ai_assistant.assistant import Toolbox
    from apps.ai_assistant.models import AIConversation

    m = OrganizationMembership.objects.select_related("role", "organization").get(organization=ws["org"], user=membership_user)
    box = Toolbox(m)
    out = box.run("propose_create_task" if kind == "create_task" else "propose_update_task_status", args)
    conv = AIConversation.objects.create(organization=ws["org"], user=membership_user, title="t")
    msg = AIMessage.objects.create(conversation=conv, role="assistant", content="Ready", pending_action=box.pending)
    return out, msg


def test_proposed_task_is_only_created_after_confirm(ws):
    org, people = ws["org"], ws["people"]
    out, msg = _proposal(ws, people[rbac.PROJECT_MANAGER], {
        "project_key": ws["project"]["key"], "title": "Set up staging", "description": None, "priority": "high",
        "due_date": "2030-02-01", "assignee_name": "Developer"})
    assert out["status"] == "awaiting_confirmation"
    assert not Task.objects.filter(title="Set up staging").exists()
    res = ws["pm"].post(url(org, f"ai/assistant/actions/{msg.id}/confirm/"))
    assert res.status_code == 200, res.json()
    assert res.json()["pending_action"]["status"] == "confirmed"
    task = Task.objects.get(title="Set up staging")
    assert task.assignee == people[rbac.DEVELOPER] and task.priority == "high"
    assert ws["pm"].post(url(org, f"ai/assistant/actions/{msg.id}/confirm/")).status_code == 409


def test_confirm_rechecks_permissions(ws):
    org, people = ws["org"], ws["people"]
    _, msg = _proposal(ws, people[rbac.PROJECT_MANAGER], {
        "project_key": ws["project"]["key"], "title": "Later task", "description": None, "priority": None,
        "due_date": None, "assignee_name": None})
    # The PM loses access to the project before confirming.
    Project.objects.filter(pk=ws["project"]["id"]).update(lead=None)
    Project.objects.get(pk=ws["project"]["id"]).members.filter(user=people[rbac.PROJECT_MANAGER]).delete()
    res = ws["pm"].post(url(org, f"ai/assistant/actions/{msg.id}/confirm/"))
    assert res.status_code == 403
    msg.refresh_from_db()
    assert msg.pending_action["status"] == "failed"
    assert not Task.objects.filter(title="Later task").exists()


def test_developer_cannot_propose_status_change_on_others_task(ws):
    org = ws["org"]
    t = ws["pm"].post(url(org, "tasks/"), {"project": ws["project"]["id"], "title": "PM task"}).json()
    with pytest.raises(Exception, match="can't change the status"):
        _proposal(ws, ws["people"][rbac.DEVELOPER], {"task_code": t["code"], "status": "done"}, kind="status")


def test_cancel_and_foreign_actions(ws):
    org, people = ws["org"], ws["people"]
    _, msg = _proposal(ws, people[rbac.PROJECT_MANAGER], {
        "project_key": ws["project"]["key"], "title": "Maybe", "description": None, "priority": None,
        "due_date": None, "assignee_name": None})
    assert ws["owner"].post(url(org, f"ai/assistant/actions/{msg.id}/confirm/")).status_code == 404
    assert ws["pm"].post(url(org, f"ai/assistant/actions/{msg.id}/cancel/")).json()["pending_action"]["status"] == "cancelled"
    assert not Task.objects.filter(title="Maybe").exists()


def test_usage_endpoint_and_admin_overview(ws, django_user_model):
    _chat(ws["owner"], ws["org"], "Which projects are overdue?")
    body = ws["owner"].get(url(ws["org"], "ai/usage/")).json()
    assert body["totals"]["calls"] >= 1 and body["totals"]["demo"] >= 1
    assert ws["dev"].get(url(ws["org"], "ai/usage/")).status_code == 403
    admin = django_user_model.objects.create_superuser(email="root@x.test", password="x-Very-long-1", full_name="Root")
    from rest_framework.test import APIClient

    c = APIClient()
    c.force_authenticate(admin)
    overview = c.get("/api/v1/admin/overview/").json()
    assert overview["ai_usage"]["calls"] >= 1 and overview["projects_total"] >= 2


def test_requirement_model_defaults():
    assert ProjectRequirement.Status.DRAFT == "draft"


def test_tool_loop_sends_results_back_and_never_claims_writes(ws):
    """A model-driven turn: the model calls a tool, gets the result, answers."""
    from apps.ai_assistant.providers.base import AIProvider, ChatResponse

    seen = []

    class Scripted(AIProvider):
        name, model, is_demo = "anthropic", "claude-opus-5-5", False

        def converse(self, *, system, messages, tools):
            seen.append(messages)
            if len(seen) == 1:
                return ChatResponse(content=[{"type": "tool_use", "id": "tu_1", "name": "propose_create_task", "input": {
                    "project_key": ws["project"]["key"], "title": "From chat", "description": None, "priority": None,
                    "due_date": None, "assignee_name": None}}], stop_reason="tool_use", provider=self.name, model=self.model)
            return ChatResponse(content=[{"type": "text", "text": "Ready for you to confirm."}], stop_reason="end_turn",
                                provider=self.name, model=self.model)

    with mock.patch("apps.ai_assistant.assistant.get_provider", return_value=Scripted()):
        body = _chat(ws["pm"], ws["org"], "Add a task called From chat").json()
    result = seen[1][-1]["content"][0]
    assert result["type"] == "tool_result" and result["tool_use_id"] == "tu_1" and not result["is_error"]
    assert body["message"]["pending_action"]["status"] == "pending"
    assert not Task.objects.filter(title="From chat").exists()
    assert UsageRecord.objects.filter(feature="assistant").count() == 2
