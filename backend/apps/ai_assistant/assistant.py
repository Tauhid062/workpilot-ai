"""The business assistant: Claude (or the demo provider) answers questions by
calling tools that read the workspace through the same access rules as the
API. Changes are only proposed; the user confirms them, and the confirmation
checks the permissions again before anything is written."""
import json
import re
import time
from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone

from apps.core import audit, rbac
from apps.core.exceptions import ServiceError
from apps.organizations.models import OrganizationMembership
from apps.projects import access
from apps.projects import services as project_services
from apps.projects.insights import workload_rows
from apps.projects.models import Project, Task

from . import prompts, usage
from .models import AIConversation, AIMessage
from .providers import get_provider
from .services import project_facts

MAX_ROUNDS = 6
HISTORY = 20
LIMIT = 25

S = {"type": "string"}
NS = {"type": ["string", "null"]}
B = {"type": "boolean"}
STATUSES = [c for c, _ in Task.Status.choices]
PRIORITIES = [c for c, _ in Task.Priority.choices]


def _tool(tool_name, tool_description, **props):
    return {
        "name": tool_name,
        "description": tool_description,
        "strict": True,
        "input_schema": {"type": "object", "properties": props, "required": list(props), "additionalProperties": False},
    }


TOOLS = [
    _tool(
        "list_projects",
        "List projects the user can see, with status, due date and task progress. "
        "Set overdue_only to get only projects past their due date that aren't finished.",
        overdue_only=B,
        status={"type": ["string", "null"], "enum": [c for c, _ in Project.Status.choices] + [None]},
    ),
    _tool(
        "list_tasks",
        "List tasks the user can see. scope 'mine' means tasks assigned to the user. status 'open' means not done. "
        "project_key filters to one project, like WEB.",
        scope={"type": "string", "enum": ["mine", "all"]},
        status={"type": "string", "enum": ["open", "any", *STATUSES]},
        overdue_only=B,
        project_key=NS,
    ),
    _tool("team_workload", "Open tasks, open estimated hours, overdue tasks and capacity per team member."),
    _tool(
        "project_status",
        "Status report for one project (by key) or, with project_key null, every active project the user can see: "
        "progress, overdue work, in-progress tasks, recent completions and the next milestone.",
        project_key=NS,
    ),
    _tool("weekly_summary", "What happened this week (since Monday): tasks finished, tasks added, overdue work, per project."),
    _tool("list_invoices", "Invoices and their payment status."),
    _tool(
        "propose_create_task",
        "Prepare a new task for the user to confirm. It is not created until they confirm it in the app.",
        project_key=S,
        title=S,
        description=NS,
        priority={"type": ["string", "null"], "enum": [*PRIORITIES, None]},
        due_date={"type": ["string", "null"], "description": "YYYY-MM-DD"},
        assignee_name=NS,
    ),
    _tool(
        "propose_update_task_status",
        "Prepare a status change on a task (by code, like WEB-12) for the user to confirm.",
        task_code=S,
        status={"type": "string", "enum": STATUSES},
    ),
]

class ToolError(Exception):
    pass


class Toolbox:
    """Runs tool calls for one user in one workspace."""

    def __init__(self, membership):
        self.m = membership
        self.sources = []
        self.pending = None
        self.today = timezone.localdate()

    # --- helpers --------------------------------------------------------------
    def _source(self, kind, obj, label):
        entry = {"type": kind, "id": str(obj.pk), "label": label}
        if kind == "task":
            entry["project_id"] = str(obj.project_id)
        if entry not in self.sources:
            self.sources.append(entry)

    def _project(self, key):
        p = access.visible_projects(self.m).filter(key__iexact=(key or "").strip()).first()
        if p is None:
            raise ToolError(f"No project with key {key} that you can see.")
        return p

    def run(self, name, args):
        fn = getattr(self, f"t_{name}", None)
        if fn is None:
            raise ToolError(f"Unknown tool {name}.")
        return fn(**args)

    # --- read tools -----------------------------------------------------------
    def t_list_projects(self, overdue_only=False, status=None):
        qs = access.visible_projects(self.m).annotate(
            total=Count("tasks", filter=Q(tasks__deleted_at__isnull=True)),
            done=Count("tasks", filter=Q(tasks__deleted_at__isnull=True, tasks__status=Task.Status.DONE)),
        )
        if status:
            qs = qs.filter(status=status)
        if overdue_only:
            qs = qs.filter(due_date__lt=self.today).exclude(status__in=[Project.Status.COMPLETED, Project.Status.CANCELLED])
        qs = qs.order_by("due_date", "name")
        rows = []
        for p in qs[:LIMIT]:
            self._source("project", p, p.name)
            due = f", due {p.due_date.isoformat()}" if p.due_date else ""
            late = f" ({(self.today - p.due_date).days} days late)" if overdue_only and p.due_date else ""
            rows.append({"line": f"{p.name} ({p.key}): {p.get_status_display()}{due}{late}, {p.done}/{p.total} tasks done"})
        count = qs.count()
        what = "overdue projects" if overdue_only else "projects"
        summary = f"{count} {what} found." if count else f"No {what} found."
        return {"summary": summary, "count": count, "rows": rows}

    def t_list_tasks(self, scope="mine", status="open", overdue_only=False, project_key=None):
        qs = access.visible_tasks(self.m).select_related("project", "assignee")
        if scope == "mine":
            qs = qs.filter(assignee=self.m.user)
        if status == "open":
            qs = qs.exclude(status=Task.Status.DONE)
        elif status != "any":
            qs = qs.filter(status=status)
        if overdue_only:
            qs = qs.exclude(status=Task.Status.DONE).filter(due_date__lt=self.today)
        if project_key:
            qs = qs.filter(project=self._project(project_key))
        qs = qs.order_by(("due_date"), "-priority")
        rows = []
        for t in qs[:LIMIT]:
            self._source("task", t, f"{t.code} {t.title}")
            bits = [t.get_status_display(), f"{t.priority} priority"]
            if t.due_date:
                bits.append(f"due {t.due_date.isoformat()}" + (" (overdue)" if t.is_overdue else ""))
            if scope == "all":
                bits.append(f"assigned to {t.assignee.full_name}" if t.assignee else "unassigned")
            rows.append({"line": f"{t.code} {t.title}: {', '.join(bits)}"})
        count = qs.count()
        who = "assigned to you" if scope == "mine" else "you can see"
        summary = f"{count} matching tasks {who}" + (f", showing the first {LIMIT}." if count > LIMIT else ".")
        return {"summary": summary if count else f"No matching tasks {who}.", "count": count, "rows": rows}

    def t_team_workload(self):
        if access.is_client(self.m) or not self.m.has_perm("members.view"):
            raise ToolError("You don't have access to team workload.")
        rows = workload_rows(self.m.organization_id, tasks=access.visible_tasks(self.m))
        rows.sort(key=lambda r: (r["load_percent"] if r["load_percent"] is not None else -1, r["open_hours"], r["open_tasks"]), reverse=True)
        out = []
        for r in rows:
            load = f", {r['load_percent']}% of weekly capacity" if r["load_percent"] is not None else ""
            out.append({"line": f"{r['user']['full_name']} ({r['role_name']}): {r['open_tasks']} open tasks, "
                                f"{r['open_hours']:g} open hours{load}, {r['overdue']} overdue"})
        top = rows[0] if rows else None
        summary = (
            f"{top['user']['full_name']} has the most open work: {top['open_tasks']} tasks, {top['open_hours']:g} hours."
            if top and (top["open_tasks"] or top["open_hours"]) else "Nobody has open assigned work right now."
        )
        return {"summary": summary, "rows": out, "note": "Counts only include projects you can see."}

    def t_project_status(self, project_key=None):
        if project_key:
            projects = [self._project(project_key)]
        else:
            projects = list(
                access.visible_projects(self.m).filter(status__in=[Project.Status.ACTIVE, Project.Status.PLANNING]).order_by("due_date")[:10]
            )
        reports = []
        for p in projects:
            self._source("project", p, p.name)
            f = project_facts(self.m, p)
            line = f"{p.name} ({p.key}): {f['status']}, {f['progress']}% done ({f['done']}/{f['total']} tasks), {f['overdue']} overdue"
            if f["next_milestone"]:
                nm = f["next_milestone"]
                line += f", next milestone {nm['title']}" + (f" due {nm['due_date']}" if nm["due_date"] else "")
            reports.append({"line": line, **f})
        summary = f"Status of {len(reports)} project(s)." if reports else "No active projects you can see."
        return {"summary": summary, "rows": reports}

    def t_weekly_summary(self):
        monday = self.today - timedelta(days=self.today.weekday())
        tasks = access.visible_tasks(self.m)
        done = tasks.filter(status=Task.Status.DONE, completed_at__date__gte=monday).select_related("project")
        created = tasks.filter(created_at__date__gte=monday).count()
        overdue = tasks.exclude(status=Task.Status.DONE).filter(due_date__lt=self.today).count()
        per = {}
        for t in done:
            per.setdefault(t.project.name, []).append(f"{t.code} {t.title}")
            self._source("task", t, f"{t.code} {t.title}")
        rows = [{"line": f"{name}: {len(items)} done ({', '.join(items[:4])})"} for name, items in per.items()]
        summary = (
            f"Since Monday {monday.isoformat()}: {done.count()} tasks finished, {created} added, {overdue} overdue now."
        )
        return {"summary": summary, "rows": rows}

    def t_list_invoices(self):
        if not self.m.has_perm("invoices.view"):
            raise ToolError("You don't have access to invoices.")
        return {"summary": "Invoices aren't in WorkPilot yet, so there is no invoice data to check.", "rows": []}

    # --- proposals ------------------------------------------------------------
    def _propose(self, kind, summary, params):
        self.pending = {"type": kind, "summary": summary, "params": params, "status": "pending", "result": None}
        return {"status": "awaiting_confirmation", "summary": f"Ready for you to confirm: {summary}"}

    def t_propose_create_task(self, project_key, title, description=None, priority=None, due_date=None, assignee_name=None):
        project = self._project(project_key)
        if not access.can_create_task(self.m, project):
            raise ToolError(f"You can't add tasks to {project.name}.")
        title = (title or "").strip()[:240]
        if not title:
            raise ToolError("The task needs a title.")
        due = None
        if due_date:
            try:
                due = date.fromisoformat(due_date)
            except ValueError as exc:
                raise ToolError("Use YYYY-MM-DD for the due date.") from exc
        assignee = None
        if assignee_name:
            matches = OrganizationMembership.objects.filter(
                organization_id=self.m.organization_id,
                status=OrganizationMembership.Status.ACTIVE,
                user__full_name__icontains=assignee_name.strip(),
            ).exclude(role__key=rbac.CLIENT).select_related("user")
            if matches.count() != 1:
                raise ToolError(f"{'No one' if not matches else 'More than one person'} in the team matches '{assignee_name}'.")
            assignee = matches[0].user
        summary = f"Create task '{title}' in {project.name}"
        if assignee:
            summary += f", assigned to {assignee.full_name}"
        if due:
            summary += f", due {due.isoformat()}"
        self._source("project", project, project.name)
        return self._propose(
            "create_task",
            summary,
            {"project_id": str(project.pk), "title": title, "description": description or "", "priority": priority or "medium",
             "due_date": due.isoformat() if due else None, "assignee_id": str(assignee.pk) if assignee else None},
        )

    def _task(self, code):
        m = re.fullmatch(r"\s*([A-Za-z0-9]+)-(\d+)\s*", code or "")
        if not m:
            raise ToolError("Use a task code like WEB-12.")
        t = access.visible_tasks(self.m).select_related("project").filter(project__key__iexact=m.group(1), number=int(m.group(2))).first()
        if t is None:
            raise ToolError(f"No task {code} that you can see.")
        return t

    def t_propose_update_task_status(self, task_code, status):
        task = self._task(task_code)
        scope = access.task_edit_scope(self.m, task)
        if scope is None or ("*" not in scope and "status" not in scope):
            raise ToolError(f"You can't change the status of {task.code}.")
        self._source("task", task, f"{task.code} {task.title}")
        label = dict(Task.Status.choices)[status]
        return self._propose(
            "update_task_status", f"Move {task.code} '{task.title}' to {label}", {"task_id": str(task.pk), "status": status}
        )


def _history(conversation):
    msgs = list(conversation.messages.order_by("-created_at")[:HISTORY])[::-1]
    out = [{"role": m.role, "content": m.content or "(no text)"} for m in msgs]
    while out and out[0]["role"] != "user":
        out.pop(0)
    return out


def chat(*, membership, message, conversation=None, request=None):
    if access.is_client(membership):
        raise ServiceError("The business assistant is for the team.", code="forbidden", status_code=403)
    message = (message or "").strip()
    if not message:
        raise ServiceError("Type a question first.", code="empty")
    if len(message) > 4000:
        raise ServiceError("Keep questions under 4000 characters.", code="too_long")
    provider = get_provider()
    usage.check_limit(membership.organization_id, provider)
    box = Toolbox(membership)
    messages = (_history(conversation) if conversation else []) + [{"role": "user", "content": message}]
    calls, final, last = [], "", None
    system = f"{prompts.ASSISTANT}\nToday is {timezone.localdate().isoformat()}. The user is {membership.user.full_name} ({membership.role.name})."
    for _ in range(MAX_ROUNDS):
        started = time.monotonic()
        try:
            resp = provider.converse(system=system, messages=messages, tools=TOOLS)
        except ServiceError as exc:
            usage.record(membership, "assistant", provider, started=started, error=exc)
            raise
        usage.record(membership, "assistant", provider, usage=resp.usage, model=resp.model, request_id=resp.request_id, started=started)
        last = resp
        if resp.stop_reason == "max_tokens":
            raise ServiceError("The answer was cut off. Try a narrower question.", code="ai_truncated", status_code=502)
        if resp.stop_reason != "tool_use":
            final = resp.text
            break
        messages.append({"role": "assistant", "content": resp.content})
        results = []
        for use in resp.tool_uses:
            try:
                out, is_error = box.run(use["name"], use.get("input") or {}), False
            except ToolError as exc:
                out, is_error = {"error": str(exc)}, True
            except TypeError:
                out, is_error = {"error": "Those tool arguments weren't valid."}, True
            calls.append({"name": use["name"], "input": use.get("input") or {}, "ok": not is_error})
            results.append({"type": "tool_result", "tool_use_id": use["id"], "content": json.dumps(out, default=str), "is_error": is_error})
        messages.append({"role": "user", "content": results})
    else:
        final = "I needed too many steps for that question. Try asking something narrower."
    final = final or "I don't have an answer for that."

    with transaction.atomic():
        if conversation is None:
            conversation = AIConversation.objects.create(
                organization_id=membership.organization_id, user=membership.user, title=message[:160]
            )
        AIMessage.objects.create(conversation=conversation, role=AIMessage.Role.USER, content=message)
        reply = AIMessage.objects.create(
            conversation=conversation,
            role=AIMessage.Role.ASSISTANT,
            content=final,
            tool_calls=calls,
            sources=box.sources,
            pending_action=box.pending,
            provider=last.provider if last else provider.name,
            model_name=(last.model if last else provider.model)[:60],
            is_demo=provider.is_demo,
        )
        conversation.save(update_fields=["updated_at"])
    return conversation, reply


def _execute(action, membership, request):
    params = action["params"]
    if action["type"] == "create_task":
        project = access.visible_projects(membership).filter(pk=params["project_id"]).first()
        if project is None or not access.can_create_task(membership, project):
            raise ServiceError("You can't add tasks to that project any more.", code="forbidden", status_code=403)
        assignee = None
        if params.get("assignee_id"):
            assignee = get_user_model().objects.filter(pk=params["assignee_id"]).first()
        return project_services.create_task(
            project=project,
            membership=membership,
            request=request,
            title=params["title"],
            description=params.get("description") or "",
            priority=params.get("priority") or "medium",
            due_date=date.fromisoformat(params["due_date"]) if params.get("due_date") else None,
            assignee=assignee,
        )
    if action["type"] == "update_task_status":
        task = access.visible_tasks(membership).filter(pk=params["task_id"]).select_related("project").first()
        if task is None:
            raise ServiceError("That task isn't available any more.", code="not_found", status_code=404)
        return project_services.update_task(task, membership=membership, status=params["status"])
    raise ServiceError("Unknown action.", code="bad_action")


def resolve_action(message, *, membership, decision, request=None):
    """Run or cancel a proposed change. Permissions are checked again here,
    so a proposal can't outlive a role change. A failure is recorded on the
    message and returned as an error; nothing is changed in that case."""
    with transaction.atomic():
        message = AIMessage.objects.select_for_update().get(pk=message.pk)
        action = message.pending_action
        if not action or action.get("status") != "pending":
            raise ServiceError("There is nothing waiting for confirmation here.", code="no_pending_action", status_code=409)
        if decision == "cancel":
            message.pending_action = {**action, "status": "cancelled"}
            message.save(update_fields=["pending_action"])
            return message
        try:
            with transaction.atomic():
                task = _execute(action, membership, request)
        except ServiceError as exc:
            failure = exc
        else:
            failure = None
            result = {"task_id": str(task.pk), "project_id": str(task.project_id), "code": task.code, "title": task.title}
            message.pending_action = {**action, "status": "confirmed", "result": result}
            message.save(update_fields=["pending_action"])
            audit.record(f"ai.assistant.{action['type']}", request=request, organization=membership.organization, target=task)
            return message
        message.pending_action = {**action, "status": "failed", "result": {"error": str(failure.detail)}}
        message.save(update_fields=["pending_action"])
    raise failure
