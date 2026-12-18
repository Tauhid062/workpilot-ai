"""Every node a workflow can use.

The builder in the app is drawn from `NODES` (served at `workflows/registry/`),
and the server validates and runs graphs against the same definitions. A node
is data: a type key, typed config fields and a handler written here. Nothing
a user types is ever run as code.
"""
from dataclasses import dataclass, field

from apps.core import rbac
from apps.projects.models import Project, Task

TRIGGER, CONDITION, CONTROL, ACTION = "trigger", "condition", "control", "action"


def opts(choices):
    return [{"value": v, "label": str(label)} for v, label in choices]


PROJECT_STATUSES = opts(Project.Status.choices)
PRIORITIES = opts(Task.Priority.choices)
TASK_STATUSES = opts(Task.Status.choices)
INVOICE_STATUSES = [
    {"value": v, "label": label} for v, label in (
        ("draft", "Draft"), ("sent", "Sent"), ("partially_paid", "Partially paid"), ("paid", "Paid"),
        ("overdue", "Overdue"), ("cancelled", "Cancelled"))
]
ROLES = [{"value": k, "label": v[0]} for k, v in rbac.ROLES.items()]

# What each kind of record carries into a run. Templates and the custom field
# comparison may only use these names.
OBJECT_FIELDS = {
    "project": ["id", "name", "key", "status", "priority", "budget", "currency", "start_date", "due_date",
                "client_id", "client_name", "lead_id", "lead_name"],
    "task": ["id", "code", "title", "status", "priority", "assignee_id", "assignee_name", "due_date",
             "estimate_hours", "labels", "project_id"],
    "client": ["id", "name", "company", "email", "status"],
    "client_request": ["id", "kind", "title", "description", "status"],
    "milestone": ["id", "title", "status", "due_date"],
    "invoice": ["id", "number", "status", "currency", "total", "amount_paid", "balance_due", "issue_date", "due_date",
                "client_id", "project_id"],
    "payment": ["id", "amount", "method", "is_simulated", "paid_at"],
    "github": ["event", "action", "kind", "repository", "title", "url", "author", "state", "number"],
    "schedule": ["scheduled_for"],
    "actor": ["id", "name"],
}
# Values that actions add while a run goes on.
RUN_VARIABLES = {
    "workflow.name": "This workflow's name",
    "today": "Today's date",
    "ai_summary": "Text from the last AI summary step",
    "analysis.title": "Title of the requirement analysis made in this run",
    "created_task.code": "Code of the last task this run created",
    "created_task.title": "Title of the last task this run created",
    "created_project.name": "Name of the project this run created",
    "created_invoice.number": "Number of the invoice draft this run created",
    "created_proposal.title": "Title of the proposal draft this run created",
    "approval.note": "Note left by the person who approved",
}


@dataclass(frozen=True)
class NodeType:
    key: str
    kind: str
    label: str
    description: str
    fields: tuple = ()
    objects: tuple = ()  # triggers: records the event carries
    permission: str | None = None  # actions: what the run-as person needs
    sensitive_if: tuple = ()  # actions: (field, values) that need an approval first; ("*",) always
    available: bool = True
    available_note: str = ""
    icon: str = "circle"
    sample: dict = field(default_factory=dict)  # triggers: data used by Test workflow

    @property
    def outputs(self):
        return ["true", "false"] if self.kind == CONDITION else ["next"]

    def is_sensitive(self, config):
        if not self.sensitive_if:
            return False
        if self.sensitive_if == ("*",):
            return True
        name, values = self.sensitive_if
        return (config or {}).get(name) in values


def f(name, label, type="text", *, required=False, options=None, default=None, help="", templated=False,
      min=None, max=None, max_length=None, show_if=None):
    spec = {"name": name, "label": label, "type": type, "required": required}
    for key, value in (("options", options), ("default", default), ("help", help), ("min", min), ("max", max),
                       ("max_length", max_length), ("show_if", show_if)):
        if value not in (None, ""):
            spec[key] = value
    if templated:
        spec["templated"] = True
    return spec


PROJECT_PICK = f(
    "project", "Project", "project",
    help="Leave empty to use the project from the trigger, or the one this run created.",
)
TASK_PICK = f(
    "task_source", "Which task", "select", default="trigger",
    options=[{"value": "trigger", "label": "The task from the trigger"},
             {"value": "created", "label": "The task this run created"}],
)
PEOPLE = [
    {"value": "project_lead", "label": "Project lead"},
    {"value": "task_assignee", "label": "Task assignee"},
    {"value": "owners", "label": "Workspace owners"},
    {"value": "approvers", "label": "Everyone who can approve workflows"},
    {"value": "member", "label": "A specific person"},
]
SAMPLE_PROJECT = {
    "id": None, "name": "Sample project", "key": "SMP", "status": "active", "priority": "high", "budget": 12000,
    "currency": "USD", "start_date": None, "due_date": None, "client_id": None, "client_name": "Sample client",
    "lead_id": None, "lead_name": "Sample lead",
}
SAMPLE_TASK = {
    "id": None, "code": "SMP-1", "title": "Sample task", "status": "todo", "priority": "urgent", "assignee_id": None,
    "assignee_name": "", "due_date": None, "estimate_hours": 4, "labels": "", "project_id": None,
}
SAMPLE_INVOICE = {
    "id": None, "number": "INV-2026-0001", "status": "sent", "currency": "USD", "total": 2400.0, "amount_paid": 0.0,
    "balance_due": 2400.0, "issue_date": "2026-01-05", "due_date": "2026-01-19", "client_id": None, "project_id": None,
}
SAMPLE_GITHUB = {"event": "pull_request", "action": "closed", "kind": "pull_request", "repository": "acme/website",
                 "title": "WEB-12 Add the pricing page", "url": "https://github.com/acme/website/pull/7", "author": "dev",
                 "state": "merged", "number": 7}
SAMPLE_PAYMENT = {"id": None, "amount": 1200.0, "method": "bank_transfer", "is_simulated": False, "paid_at": "2026-01-10T10:00:00"}
SAMPLE_CLIENT = {"id": None, "name": "Sample client", "company": "Sample Co", "email": "", "status": "active"}
SAMPLE_REQUEST = {
    "id": None, "kind": "project", "title": "New online store",
    "description": "We want an online store with customer accounts, a product catalogue, a cart, card payments and an admin dashboard.",
    "status": "new",
}

NODES: dict[str, NodeType] = {}


def register(node: NodeType):
    NODES[node.key] = node
    return node


# --- triggers ---------------------------------------------------------------
PROJECT_FILTER = f("project", "Only for this project", "project", help="Leave empty for every project.")
for node in (
    NodeType("project.created", TRIGGER, "New project created", "Runs when someone creates a project.",
             objects=("project", "actor"), icon="folder-plus", sample={"project": SAMPLE_PROJECT}),
    NodeType("client.created", TRIGGER, "New client added", "Runs when a client is added to the workspace.",
             objects=("client", "actor"), icon="user-plus", sample={"client": SAMPLE_CLIENT}),
    NodeType("task.created", TRIGGER, "Task created", "Runs when a task is created.", fields=(PROJECT_FILTER,),
             objects=("task", "project", "actor"), icon="square-plus",
             sample={"task": SAMPLE_TASK, "project": SAMPLE_PROJECT}),
    NodeType("task.completed", TRIGGER, "Task completed", "Runs when a task moves to Done.", fields=(PROJECT_FILTER,),
             objects=("task", "project", "actor"), icon="circle-check",
             sample={"task": {**SAMPLE_TASK, "status": "done"}, "project": SAMPLE_PROJECT}),
    NodeType("task.overdue", TRIGGER, "Task overdue", "Runs once for each open task the day after its due date passes.",
             fields=(PROJECT_FILTER,), objects=("task", "project"), icon="alarm-clock",
             sample={"task": {**SAMPLE_TASK, "due_date": "2026-01-01"}, "project": SAMPLE_PROJECT}),
    NodeType("milestone.completed", TRIGGER, "Milestone completed", "Runs when a milestone is marked done.",
             fields=(PROJECT_FILTER,), objects=("milestone", "project", "actor"), icon="flag",
             sample={"milestone": {"id": None, "title": "Beta release", "status": "done", "due_date": None},
                     "project": SAMPLE_PROJECT}),
    NodeType("client_request.created", TRIGGER, "New client request", "Runs when a client sends a request from the portal.",
             objects=("client_request", "client", "project", "actor"), icon="inbox",
             sample={"client_request": SAMPLE_REQUEST, "client": SAMPLE_CLIENT}),
    NodeType("schedule", TRIGGER, "On a schedule", "Runs at set times, in the workspace's time zone.", icon="clock",
             fields=(
                 f("frequency", "Repeat", "select", required=True, default="daily",
                   options=[{"value": "hourly", "label": "Every hour"}, {"value": "daily", "label": "Every day"},
                            {"value": "weekly", "label": "Every week"}]),
                 f("time", "At", "time", default="09:00", help="24-hour time, like 09:00.",
                   show_if={"field": "frequency", "equals": ["daily", "weekly"]}),
                 f("weekday", "On", "select", default="0", show_if={"field": "frequency", "equals": ["weekly"]},
                   options=[{"value": str(i), "label": d} for i, d in enumerate(
                       ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"])]),
             ), objects=("schedule",), sample={"schedule": {"scheduled_for": "2026-01-05T09:00:00"}}),
    NodeType("invoice.created", TRIGGER, "Invoice created", "Runs when an invoice is created.", icon="receipt",
             objects=("invoice", "client", "project", "actor"),
             sample={"invoice": {**SAMPLE_INVOICE, "status": "draft"}, "client": SAMPLE_CLIENT}),
    NodeType("payment.received", TRIGGER, "Payment received",
             "Runs when a payment is recorded on an invoice. Test-mode payments say so in payment.is_simulated.",
             icon="banknote", objects=("payment", "invoice", "client", "project", "actor"),
             sample={"payment": SAMPLE_PAYMENT, "invoice": {**SAMPLE_INVOICE, "status": "partially_paid", "amount_paid": 1200.0,
                                                            "balance_due": 1200.0}, "client": SAMPLE_CLIENT}),
    NodeType("github.event", TRIGGER, "GitHub event",
             "Runs when a linked GitHub repository gets a push, a pull request change or an issue change.", icon="github",
             fields=(
                 f("event", "Event", "select", default="", options=[
                     {"value": "", "label": "Any event"}, {"value": "push", "label": "Push"},
                     {"value": "pull_request", "label": "Pull request"}, {"value": "issues", "label": "Issue"}]),
                 f("state", "Only when it becomes", "select", default="", options=[
                     {"value": "", "label": "Anything"}, {"value": "open", "label": "Opened"},
                     {"value": "merged", "label": "Merged"}, {"value": "closed", "label": "Closed"}],
                   show_if={"field": "event", "equals": ["pull_request", "issues"]}),
                 PROJECT_FILTER,
             ), objects=("github", "project"),
             sample={"github": SAMPLE_GITHUB, "project": SAMPLE_PROJECT}),
):
    register(node)

# --- conditions ---------------------------------------------------------------
for node in (
    NodeType("condition.project_status", CONDITION, "Project status is", "Checks the project's status.",
             fields=(f("status", "Status", "select", required=True, options=PROJECT_STATUSES),), icon="folder"),
    NodeType("condition.task_priority", CONDITION, "Task priority is", "Checks the task's priority.",
             fields=(f("priority", "Priority", "select", required=True, options=PRIORITIES),), icon="signal"),
    NodeType("condition.user_role", CONDITION, "Person's role is", "Checks the workspace role of a person in the event.",
             fields=(
                 f("who", "Person", "select", required=True, default="actor",
                   options=[{"value": "actor", "label": "Who made the change"},
                            {"value": "task_assignee", "label": "Task assignee"},
                            {"value": "project_lead", "label": "Project lead"}]),
                 f("role", "Role", "select", required=True, options=ROLES),
             ), icon="shield"),
    NodeType("condition.deadline_exceeded", CONDITION, "Deadline passed", "True when the due date is in the past and the work isn't done.",
             fields=(
                 f("target", "Check", "select", required=True, default="task",
                   options=[{"value": "task", "label": "Task due date"}, {"value": "project", "label": "Project due date"}]),
                 f("days", "By at least (days)", "number", default=0, min=0, max=365),
             ), icon="calendar-x"),
    NodeType("condition.budget_exceeds", CONDITION, "Budget is above", "True when the project budget is above an amount.",
             fields=(f("amount", "Amount", "number", required=True, min=0, max=1_000_000_000),), icon="wallet"),
    NodeType("condition.field_compare", CONDITION, "Compare a field", "Compares a value from the event with one you type.",
             fields=(
                 f("field", "Field", "field_path", required=True),
                 f("operator", "Is", "select", required=True, default="equals", options=[
                     {"value": "equals", "label": "equal to"}, {"value": "not_equals", "label": "not equal to"},
                     {"value": "contains", "label": "contains"}, {"value": "greater_than", "label": "greater than"},
                     {"value": "less_than", "label": "less than"}, {"value": "is_empty", "label": "empty"},
                     {"value": "is_not_empty", "label": "not empty"}]),
                 f("value", "Value", max_length=200,
                   show_if={"field": "operator", "equals": ["equals", "not_equals", "contains", "greater_than", "less_than"]}),
             ), icon="equal"),
    NodeType("condition.invoice_status", CONDITION, "Invoice status is", "Checks the payment status of the invoice in the event.",
             fields=(f("status", "Status", "select", required=True, options=INVOICE_STATUSES),), icon="receipt"),
):
    register(node)

# --- control ------------------------------------------------------------------
register(NodeType(
    "control.approval", CONTROL, "Wait for approval",
    "Pauses the run until a person approves. If they reject it, the run stops and nothing after this step happens.",
    fields=(
        f("title", "What to approve", required=True, templated=True, max_length=200, default="Approve the next steps"),
        f("message", "Details for the approver", "textarea", templated=True, max_length=2000),
        f("approver", "Who approves", "select", required=True, default="approvers", options=[
            {"value": "approvers", "label": "Anyone who can approve workflows"},
            {"value": "owners", "label": "Workspace owners"},
            {"value": "project_lead", "label": "The project lead"}]),
        f("expires_in_days", "Expires after (days)", "number", default=7, min=1, max=30),
    ), icon="hand",
))

# --- actions ------------------------------------------------------------------
for node in (
    NodeType("action.create_task", ACTION, "Create task", "Adds a task to a project.", permission="tasks.create", icon="square-plus",
             fields=(
                 PROJECT_PICK,
                 f("title", "Title", required=True, templated=True, max_length=240),
                 f("description", "Description", "textarea", templated=True, max_length=2000),
                 f("priority", "Priority", "select", default="medium", options=PRIORITIES),
                 f("assignee", "Assign to", "select", default="none", options=[
                     {"value": "none", "label": "Nobody yet"}, {"value": "project_lead", "label": "Project lead"},
                     {"value": "task_assignee", "label": "Assignee of the trigger task"},
                     {"value": "least_loaded", "label": "Team member with the lightest load"},
                     {"value": "member", "label": "A specific person"}]),
                 f("member", "Person", "user", show_if={"field": "assignee", "equals": ["member"]}),
                 f("due_in_days", "Due in (days)", "number", min=0, max=365, help="Leave empty for no due date."),
             )),
    NodeType("action.assign_task", ACTION, "Assign task", "Gives a task to someone.", permission="tasks.manage", icon="user-check",
             fields=(
                 TASK_PICK,
                 f("assignee", "Assign to", "select", required=True, default="least_loaded", options=[
                     {"value": "project_lead", "label": "Project lead"},
                     {"value": "least_loaded", "label": "Team member with the lightest load"},
                     {"value": "member", "label": "A specific person"}]),
                 f("member", "Person", "user", show_if={"field": "assignee", "equals": ["member"]}),
             )),
    NodeType("action.update_project_status", ACTION, "Update project status", "Changes the project's status.",
             permission="projects.manage", icon="folder-sync",
             fields=(PROJECT_PICK, f("status", "New status", "select", required=True, options=PROJECT_STATUSES))),
    NodeType("action.create_milestone", ACTION, "Create milestone", "Adds a milestone to a project.",
             permission="milestones.manage", icon="flag",
             fields=(PROJECT_PICK, f("title", "Title", required=True, templated=True, max_length=160),
                     f("due_in_days", "Due in (days)", "number", min=0, max=730))),
    NodeType("action.notify", ACTION, "Create notification", "Sends an in-app notification to people in the workspace.",
             icon="bell",
             fields=(
                 f("to", "Notify", "select", required=True, default="owners", options=PEOPLE),
                 f("member", "Person", "user", show_if={"field": "to", "equals": ["member"]}),
                 f("title", "Title", required=True, templated=True, max_length=200),
                 f("message", "Message", "textarea", templated=True, max_length=2000),
             )),
    NodeType("action.send_email", ACTION, "Send email",
             "Sends an email from WorkPilot. Emails to a client need an approval step before them.",
             sensitive_if=("to", ["client"]), icon="mail",
             fields=(
                 f("to", "Send to", "select", required=True, default="project_lead",
                   options=[*PEOPLE[:3], {"value": "member", "label": "A specific person"},
                            {"value": "client", "label": "The client's contact email"}]),
                 f("member", "Person", "user", show_if={"field": "to", "equals": ["member"]}),
                 f("subject", "Subject", required=True, templated=True, max_length=200),
                 f("body", "Message", "textarea", required=True, templated=True, max_length=5000),
             )),
    NodeType("action.ai_summary", ACTION, "Generate AI summary",
             "Writes a progress summary of the project from its real tasks. Use it later as {{ai_summary}}.",
             permission="ai.use", icon="sparkles",
             fields=(PROJECT_PICK, f("instructions", "What to focus on", "textarea", max_length=1000))),
    NodeType("action.client_update_draft", ACTION, "Draft client update",
             "Writes a client update as a draft in Drafts. Nothing is sent; someone reviews and approves it there.",
             permission="ai.use", icon="pen-line",
             fields=(PROJECT_PICK,
                     f("tone", "Tone", "select", default="professional", options=[
                         {"value": "professional", "label": "Professional"}, {"value": "friendly", "label": "Friendly"},
                         {"value": "formal", "label": "Formal"}, {"value": "concise", "label": "Concise"}]),
                     f("instructions", "What it should cover", "textarea", templated=True, max_length=1000))),
    NodeType("action.analyze_request", ACTION, "Analyze requirements with AI",
             "Turns the client request into a requirement analysis you can review in Requirements.",
             permission="ai.requirements", icon="clipboard-list"),
    NodeType("action.create_project", ACTION, "Create project from analysis",
             "Creates a project with the milestones and tasks from this run's analysis. Needs an approval step before it.",
             permission="projects.create", sensitive_if=("*",), icon="folder-plus",
             fields=(f("name", "Project name", templated=True, max_length=160, help="Leave empty to use the analysis title."),)),
    NodeType("action.create_invoice_draft", ACTION, "Create invoice draft",
             "Prepares a draft invoice for the project's client with one line. Nothing is sent; someone reviews it in Invoices.",
             permission="invoices.manage", icon="receipt",
             fields=(PROJECT_PICK,
                     f("description", "Line description", required=True, templated=True, max_length=300,
                       default="Work on {{project.name}}"),
                     f("amount", "Amount", "number", required=True, min=0.01, max=100_000_000),
                     f("due_in_days", "Due in (days)", "number", default=14, min=0, max=365))),
    NodeType("action.proposal_draft", ACTION, "Generate proposal draft",
             "Writes a proposal draft with AI from the analysis this run made. It stays a draft in Proposals until someone sends it.",
             permission="proposals.manage", icon="file-text"),
):
    register(node)


def get(key):
    return NODES.get(key)


def field_paths(trigger_key):
    node = NODES.get(trigger_key)
    if node is None:
        return []
    return [f"{obj}.{name}" for obj in node.objects for name in OBJECT_FIELDS.get(obj, [])]


def variables(trigger_key):
    return field_paths(trigger_key) + list(RUN_VARIABLES)


def config_schema(node: NodeType, trigger_key=None):
    """JSON schema for a node's config, built from its fields."""
    props, required = {}, []
    for spec in node.fields:
        kind = spec["type"]
        if kind == "number":
            prop = {"type": ["number", "null"]}
            if "min" in spec:
                prop["minimum"] = spec["min"]
            if "max" in spec:
                prop["maximum"] = spec["max"]
        elif kind == "select":
            prop = {"type": "string", "enum": [o["value"] for o in spec["options"]]}
        elif kind in ("user", "project"):
            prop = {"anyOf": [{"type": "string", "format": "uuid", "pattern": "^[0-9a-fA-F-]{36}$"},
                              {"type": "string", "maxLength": 0}, {"type": "null"}]}
        elif kind == "time":
            prop = {"type": "string", "pattern": "^([01][0-9]|2[0-3]):[0-5][0-9]$"}
        elif kind == "field_path":
            prop = {"type": "string", "enum": field_paths(trigger_key) or [""]}
        else:
            prop = {"type": "string", "maxLength": spec.get("max_length", 2000)}
        if spec["required"]:
            required.append(spec["name"])
            if prop.get("type") == "string" and "enum" not in prop:
                prop["minLength"] = 1
        props[spec["name"]] = prop
    return {"type": "object", "properties": props, "required": required, "additionalProperties": False}


def defaults(node: NodeType):
    return {s["name"]: s["default"] for s in node.fields if "default" in s}


def public():
    """What the builder needs to draw the palette and config forms."""
    return {
        "nodes": [
            {
                "type": n.key, "kind": n.kind, "label": n.label, "description": n.description, "icon": n.icon,
                "fields": list(n.fields), "outputs": n.outputs, "available": n.available,
                "available_note": n.available_note, "always_needs_approval": n.sensitive_if == ("*",),
                "needs_approval_when": (
                    {"field": n.sensitive_if[0], "equals": n.sensitive_if[1]} if n.sensitive_if and n.sensitive_if != ("*",) else None
                ),
                "objects": list(n.objects), "field_paths": field_paths(n.key) if n.kind == TRIGGER else [],
            }
            for n in NODES.values()
        ],
        "run_variables": RUN_VARIABLES,
        "limits": {"nodes": MAX_NODES, "edges": MAX_EDGES},
    }


MAX_NODES = 40
MAX_EDGES = 80
