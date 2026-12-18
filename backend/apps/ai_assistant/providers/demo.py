"""Deterministic demo provider, used when no AI key is configured.

It reads keywords from the input and fills the same schemas the real model
fills, so every screen works offline. Its output is always marked as demo
output; it never claims a model wrote it. The same input gives the same
output, which also makes it the provider the test suite runs against.
"""
import json
import math
import re

from django.utils import timezone

from .base import AIProvider, AIResult, AIUsage, ChatResponse

DEMO_NOTE = "Demo analysis: made from keywords in your text, without an AI model."

# keyword list -> module definition. Order of first mention decides output order.
CATALOG = [
    {
        "keys": ["login", "log in", "sign in", "signup", "sign up", "register", "authentication", "account", "password"],
        "name": "Accounts and sign-in",
        "description": "Registration, sign-in, password reset and profile management.",
        "requirement": ("User accounts", "Users can register, sign in, reset their password and edit their profile."),
        "tasks": [("Design the sign-up and sign-in screens", 10), ("Build registration and sign-in API", 16), ("Add password reset by email", 8)],
        "skills": ["backend", "frontend"],
    },
    {
        "keys": ["product", "catalog", "catalogue", "inventory", "stock"],
        "name": "Product catalog",
        "description": "Products, categories, pricing, images and stock levels.",
        "requirement": ("Product management", "Staff can create, edit and archive products with prices, images and stock."),
        "tasks": [("Model products and categories", 12), ("Build the product admin screens", 16), ("Build product list and detail pages", 18)],
        "skills": ["backend", "frontend"],
    },
    {
        "keys": ["cart", "basket", "checkout", "order"],
        "name": "Cart and checkout",
        "description": "Shopping cart, checkout flow and order history.",
        "requirement": ("Cart and checkout", "Customers can add items to a cart, check out and see past orders."),
        "tasks": [("Build the cart", 14), ("Build the checkout flow", 20), ("Build order history", 10)],
        "skills": ["backend", "frontend"],
    },
    {
        "keys": ["payment", "pay ", "stripe", "bkash", "paypal", "gateway", "billing", "invoice"],
        "name": "Payments",
        "description": "Payment gateway integration, receipts and refunds.",
        "requirement": ("Online payments", "Customers can pay through a payment gateway and receive a receipt."),
        "tasks": [("Integrate the payment gateway in test mode", 20), ("Handle payment webhooks and refunds", 14)],
        "skills": ["backend"],
    },
    {
        "keys": ["admin", "dashboard", "back office", "backoffice", "management panel"],
        "name": "Admin dashboard",
        "description": "Back-office screens for staff with key numbers and management tools.",
        "requirement": ("Admin dashboard", "Staff see key numbers and manage users, content and orders from one place."),
        "tasks": [("Design the admin dashboard", 8), ("Build admin dashboard widgets", 16), ("Add staff roles and permissions", 12)],
        "skills": ["frontend", "backend"],
    },
    {
        "keys": ["search", "filter"],
        "name": "Search and filters",
        "description": "Search with filters and sorting.",
        "requirement": ("Search", "Users can search and filter results."),
        "tasks": [("Build search and filters", 14)],
        "skills": ["backend", "frontend"],
    },
    {
        "keys": ["booking", "appointment", "reservation", "schedule"],
        "name": "Bookings",
        "description": "Availability, booking, rescheduling and reminders.",
        "requirement": ("Bookings", "Users can see availability, book, reschedule and cancel."),
        "tasks": [("Model availability and bookings", 14), ("Build the booking flow", 18), ("Send booking reminders", 8)],
        "skills": ["backend", "frontend"],
    },
    {
        "keys": ["chat", "messaging", "message", "inbox"],
        "name": "Messaging",
        "description": "In-app conversations between users.",
        "requirement": ("Messaging", "Users can send and receive messages inside the app."),
        "tasks": [("Build conversations and messages", 18), ("Add real-time delivery", 14)],
        "skills": ["backend", "frontend"],
    },
    {
        "keys": ["notification", "email", "sms", "alert", "reminder"],
        "name": "Notifications",
        "description": "Email and in-app notifications for important events.",
        "requirement": ("Notifications", "Users get email and in-app notifications for important events."),
        "tasks": [("Set up email sending", 6), ("Build in-app notifications", 12)],
        "skills": ["backend"],
    },
    {
        "keys": ["report", "analytics", "chart", "statistic"],
        "name": "Reports",
        "description": "Charts and exportable reports from stored data.",
        "requirement": ("Reports", "Staff can view charts and export reports."),
        "tasks": [("Build report queries", 12), ("Build report charts and CSV export", 12)],
        "skills": ["backend", "frontend"],
    },
    {
        "keys": ["map", "location", "delivery", "tracking", "gps"],
        "name": "Location and tracking",
        "description": "Maps, addresses and delivery tracking.",
        "requirement": ("Location", "Users can enter addresses and follow deliveries on a map."),
        "tasks": [("Integrate maps and address search", 14), ("Build delivery tracking", 16)],
        "skills": ["frontend", "backend"],
    },
    {
        "keys": ["blog", "cms", "content", "article", "page"],
        "name": "Content pages",
        "description": "Editable pages and articles.",
        "requirement": ("Content", "Staff can publish and edit pages and articles."),
        "tasks": [("Build the content editor", 14), ("Build public content pages", 10)],
        "skills": ["frontend", "backend"],
    },
    {
        "keys": ["recommendation", "machine learning", " ai ", "ai-", "personaliz"],
        "name": "Recommendations",
        "description": "Suggestions based on user behaviour.",
        "requirement": ("Recommendations", "Users see suggestions based on what they viewed or bought."),
        "tasks": [("Collect behaviour events", 8), ("Build a first recommendation rule set", 16)],
        "skills": ["backend", "data"],
    },
]
GENERIC = {
    "name": "Core features",
    "description": "The main screens and data the product needs.",
    "requirement": ("Core workflow", "Users can complete the main workflow the product exists for."),
    "tasks": [("Agree the core workflow with the client", 6), ("Build the core screens", 24), ("Build the core API", 24)],
    "skills": ["frontend", "backend"],
}


def _norm(text):
    return f" {re.sub(r'\s+', ' ', (text or '').lower())} "


def detect_modules(text):
    low = _norm(text)
    hits = []
    for entry in CATALOG:
        positions = [low.find(k) for k in entry["keys"] if k in low]
        if positions:
            hits.append((min(positions), entry))
    hits.sort(key=lambda h: h[0])
    return [e for _, e in hits] or [GENERIC]


def _has(text, *words):
    low = _norm(text)
    return any(w in low for w in words)


def _project_type(text, modules):
    names = {m["name"] for m in modules}
    if {"Cart and checkout", "Product catalog"} & names:
        return "E-commerce web application"
    if "Bookings" in names:
        return "Booking platform"
    if _has(text, "mobile", "android", "ios"):
        return "Mobile application"
    return "Web application"


def _tech_stack(text):
    stack = [
        {"layer": "Frontend", "choice": "React with TypeScript", "reason": "Widely known, fast to build interactive screens."},
        {"layer": "Backend", "choice": "Django REST Framework", "reason": "Mature, secure defaults and an admin site."},
        {"layer": "Database", "choice": "PostgreSQL", "reason": "Reliable relational data with strong integrity."},
        {"layer": "Hosting", "choice": "Docker on a managed cloud host", "reason": "Same setup in development and production."},
    ]
    if _has(text, "mobile", "android", "ios"):
        stack.insert(1, {"layer": "Mobile", "choice": "React Native", "reason": "Shares code and skills with the web frontend."})
    if _has(text, "payment", "stripe", "bkash", "gateway"):
        stack.append({"layer": "Payments", "choice": "A hosted payment gateway", "reason": "Card data never touches your servers."})
    return stack


def _phases(modules):
    build_weeks = max(2, math.ceil(sum(h for m in modules for _, h in m["tasks"]) / 40))
    return [
        {"name": "Discovery and design", "goal": "Agree scope, user flows and screen designs.", "duration_weeks_estimate": 2},
        {"name": "Core build", "goal": "Build " + ", ".join(m["name"].lower() for m in modules[:4]) + ".", "duration_weeks_estimate": build_weeks},
        {"name": "Testing and launch", "goal": "Test, fix, deploy and hand over.", "duration_weeks_estimate": 2},
    ]


def demo_requirements(text):
    modules = detect_modules(text)
    ptype = _project_type(text, modules)
    names = [m["name"] for m in modules]
    listed = ", ".join(names[:-1]) + (" and " + names[-1] if len(names) > 1 else names[0])
    tasks = [{"title": "Run a kickoff and confirm scope", "module": "Project", "phase": "Discovery and design", "estimate_hours": 4, "priority": "high"}]
    for m in modules:
        for i, (title, hours) in enumerate(m["tasks"]):
            tasks.append(
                {
                    "title": title,
                    "module": m["name"],
                    "phase": "Discovery and design" if title.lower().startswith("design") else "Core build",
                    "estimate_hours": hours,
                    "priority": "high" if i == 0 else "medium",
                }
            )
    tasks += [
        {"title": "Write end-to-end tests for the main flows", "module": "Quality", "phase": "Testing and launch", "estimate_hours": 16, "priority": "high"},
        {"title": "Deploy to production and hand over", "module": "Operations", "phase": "Testing and launch", "estimate_hours": 8, "priority": "high"},
    ]
    risks = [{"risk": "Scope grows during the build", "impact": "high", "mitigation": "Freeze scope per phase and log new ideas as change requests."}]
    if _has(text, "payment", "stripe", "bkash", "gateway"):
        risks.append({"risk": "Payment provider approval takes longer than expected", "impact": "medium", "mitigation": "Apply for the merchant account during discovery."})
    if len(modules) > 4:
        risks.append({"risk": "Many modules for one release", "impact": "medium", "mitigation": "Release the must-have modules first."})
    missing, questions = [], []
    checks = [
        (("role", "permission", "staff"), "Who the user roles are and what each may do", "Which kinds of users will there be, and what can each of them do?"),
        (("deadline", "launch", "by "), "Target launch date", "When do you need the first version live?"),
        (("budget", "$", "tk", "taka", "usd"), "Budget range", "What budget range do you have in mind?"),
        (("language", "bangla", "english", "translation"), "Languages to support", "Which languages should the product support?"),
        (("privacy", "gdpr", "security", "data protection"), "Data privacy and security needs", "Is there personal or sensitive data with special rules?"),
        (("hosting", "server", "cloud", "aws"), "Hosting preferences", "Do you have a preferred hosting provider or existing servers?"),
    ]
    for words, gap, question in checks:
        if not _has(text, *words):
            missing.append(gap)
            questions.append(question)
    return {
        "overview": {
            "summary": f"A {ptype.lower()} covering {listed.lower()}. {DEMO_NOTE}",
            "project_type": ptype,
            "target_users": ["Customers" if ptype.startswith("E-commerce") else "End users", "Staff and administrators"],
        },
        "functional_requirements": [
            {"title": m["requirement"][0], "description": m["requirement"][1], "priority": "must" if i < 3 else "should"}
            for i, m in enumerate(modules)
        ],
        "non_functional_requirements": [
            {"category": "Performance", "requirement": "Main pages load in under two seconds on a normal connection."},
            {"category": "Security", "requirement": "Passwords are hashed, every request is authorised on the server."},
            {"category": "Accessibility", "requirement": "Screens meet WCAG 2.1 AA for contrast and keyboard use."},
            {"category": "Reliability", "requirement": "Daily backups with a tested restore."},
        ],
        "tech_stack": _tech_stack(text),
        "modules": [{"name": m["name"], "description": m["description"]} for m in modules],
        "phases": _phases(modules),
        "tasks": tasks,
        "milestones": [
            {"title": "Scope and designs approved", "description": "The client signs off the screens and scope.", "phase": "Discovery and design"},
            {"title": "Core features ready for review", "description": "All must-have features work on a test server.", "phase": "Core build"},
            {"title": "Launch", "description": "The product is live and handed over.", "phase": "Testing and launch"},
        ],
        "risks": risks,
        "missing_requirements": missing,
        "client_questions": questions,
    }


ROLE_FOR_SKILL = {"frontend": "Frontend developer", "backend": "Backend developer", "data": "Data engineer"}


def demo_plan(inputs):
    text = " ".join(str(inputs.get(k) or "") for k in ("description", "requirements"))
    modules = detect_modules(text)
    team = max(1, int(inputs.get("team_size") or 1))
    tasks = [
        {"key": "T1", "title": "Kickoff and scope review", "phase": "Discovery", "role": "Project manager", "skills": ["planning"], "estimate_days": 1, "depends_on": [], "priority": "high"},
        {"key": "T2", "title": "User flows and screen designs", "phase": "Discovery", "role": "Designer", "skills": ["design"], "estimate_days": 4, "depends_on": ["T1"], "priority": "high"},
    ]
    build_keys = []
    n = 3
    for m in modules:
        prev = "T2"
        for title, hours in m["tasks"]:
            if title.lower().startswith("design"):
                continue
            skill = "frontend" if any(w in title.lower() for w in ("page", "screen", "flow", "widget", "chart")) else m["skills"][0]
            key = f"T{n}"
            tasks.append(
                {
                    "key": key,
                    "title": title,
                    "phase": "Build",
                    "role": ROLE_FOR_SKILL.get(skill, "Developer"),
                    "skills": [skill],
                    "estimate_days": round(hours / 6, 1),
                    "depends_on": [prev],
                    "priority": "medium",
                }
            )
            build_keys.append(key)
            prev = key
            n += 1
    tasks.append({"key": f"T{n}", "title": "Test the main flows end to end", "phase": "Launch", "role": "QA engineer", "skills": ["testing"], "estimate_days": 3, "depends_on": build_keys[-3:] or ["T2"], "priority": "high"})
    tasks.append({"key": f"T{n + 1}", "title": "Deploy and hand over", "phase": "Launch", "role": "Backend developer", "skills": ["devops"], "estimate_days": 1, "depends_on": [f"T{n}"], "priority": "high"})

    total_days = sum(t["estimate_days"] for t in tasks)
    build_days = sum(t["estimate_days"] for t in tasks if t["phase"] == "Build")
    build_weeks = max(1, math.ceil(build_days / (team * 4)))
    roadmap = [
        {"phase": "Discovery", "goal": "Agree scope and designs.", "start_week": 1, "end_week": 2},
        {"phase": "Build", "goal": "Build the agreed features.", "start_week": 3, "end_week": 2 + build_weeks},
        {"phase": "Launch", "goal": "Test, fix and go live.", "start_week": 3 + build_weeks, "end_week": 3 + build_weeks},
    ]
    weeks = roadmap[-1]["end_week"]
    roles = {}
    for t in tasks:
        roles.setdefault(t["role"], 0)
        roles[t["role"]] += 1
    timeline_note = f"Rough estimate: about {weeks} weeks with {team} people, {total_days:g} person-days in total."
    deadline = inputs.get("deadline")
    if deadline:
        try:
            start = timezone.datetime.fromisoformat(str(inputs.get("start_date") or timezone.localdate().isoformat())).date()
            end = timezone.datetime.fromisoformat(str(deadline)).date()
            available = max(0, (end - start).days // 7)
            verdict = "fits" if available >= weeks else "looks tight"
            timeline_note += f" Your deadline leaves about {available} weeks, so the estimate {verdict}."
        except ValueError:
            pass
    budget = inputs.get("budget")
    budget_note = (
        f"Demo mode doesn't price work. Compare {total_days:g} estimated person-days with your rates before relying on the {budget} budget."
        if budget
        else "No budget was given, so there is no cost estimate."
    )
    return {
        "summary": f"Demo plan: {len(tasks)} tasks in three phases for {', '.join(m['name'].lower() for m in modules)}. Made without an AI model.",
        "assumptions": [
            "Each person works about four focused days a week on this project.",
            "Designs are approved before the build starts.",
            "Estimates are rough and should be checked with the people doing the work.",
        ],
        "roadmap": roadmap,
        "milestones": [
            {"title": "Designs approved", "phase": "Discovery", "week_estimate": 2},
            {"title": "Features ready for review", "phase": "Build", "week_estimate": 2 + build_weeks},
            {"title": "Live", "phase": "Launch", "week_estimate": weeks},
        ],
        "tasks": tasks,
        "roles": [{"role": r, "count": 1 if c < 6 or team < 2 else 2, "why": f"{c} tasks need this role."} for r, c in roles.items()],
        "risks": [
            {"risk": "Estimates are off once the details are known", "likelihood": "medium", "impact": "medium", "mitigation": "Re-estimate after discovery."},
            {"risk": "Key person unavailable", "likelihood": "low", "impact": "high", "mitigation": "Pair on critical tasks and document decisions."},
        ],
        "timeline_note": timeline_note,
        "budget_note": budget_note,
    }


# --- communication ------------------------------------------------------------
GREETING = {"professional": "Hi {name},", "friendly": "Hi {name}!", "formal": "Dear {name},", "concise": "Hi {name},"}
SIGNOFF = {"professional": "Best regards,", "friendly": "Thanks so much,", "formal": "Kind regards,", "concise": "Thanks,"}


def _sentences(text):
    parts = re.split(r"(?<=[.!?])\s+|\n+", (text or "").strip())
    out = []
    for p in parts:
        p = p.strip(" -•*\t")
        if p:
            out.append(p[0].upper() + p[1:] + ("" if p[-1] in ".!?:" else "."))
    return out


def demo_communication(ctx):
    kind, tone = ctx["kind"], ctx["tone"]
    name = ctx.get("recipient_name") or "there"
    sender = ctx.get("sender_name") or ""
    project = ctx.get("project") or {}
    pname = project.get("name", "the project")
    notes = ctx.get("instructions") or ""
    points = []

    if kind in ("client_update", "progress_summary", "email", "follow_up") and project:
        done = project.get("done_recent") or []
        points.append(f"{project.get('progress', 0)}% of tasks are done ({project.get('done', 0)} of {project.get('total', 0)}).")
        if done:
            points.append("Finished recently: " + ", ".join(done[:4]) + ".")
        if project.get("overdue"):
            points.append(f"{project['overdue']} task(s) are past their due date and being looked at.")
        if project.get("next_milestone"):
            nm = project["next_milestone"]
            points.append(f"Next milestone: {nm['title']}" + (f", due {nm['due_date']}." if nm.get("due_date") else "."))
    points += _sentences(notes)

    if kind == "rewrite":
        body_lines = _sentences(ctx.get("source_text"))
        subject = ""
    elif kind == "meeting_notes":
        lines = _sentences(ctx.get("source_text"))
        actions = [line for line in lines if re.search(r"\b(will|todo|to do|action|by (mon|tue|wed|thu|fri)|deadline)\b", line, re.I)]
        decisions = [line for line in lines if line not in actions]
        body_lines = ["Summary of the meeting:"] + [f"- {d}" for d in decisions[:8]]
        if actions:
            body_lines += ["", "Action items:"] + [f"- {a}" for a in actions[:8]]
        subject = f"Meeting notes: {pname}" if project else "Meeting notes"
        points = actions[:5] or decisions[:5]
    elif kind == "meeting_agenda":
        items = points or ["Progress since the last meeting.", "Open questions.", "Next steps and owners."]
        body_lines = [f"Here is the agenda for our meeting about {pname}:"] + [f"{i}. {p}" for i, p in enumerate(items, 1)]
        subject = f"Agenda: {pname}"
    elif kind == "progress_summary":
        body_lines = [f"Here is where {pname} stands:"] + [f"- {p}" for p in points]
        subject = f"Progress summary: {pname}"
    elif kind == "follow_up":
        body_lines = [f"I'm following up on {pname}."] + points + ["Could you let me know if you have any questions?"]
        subject = f"Following up: {pname}"
    elif kind == "client_update":
        body_lines = [f"Here is a quick update on {pname}."] + [f"- {p}" for p in points]
        body_lines.append("Let me know if you'd like to go through anything in more detail.")
        subject = f"Update on {pname}"
    else:  # email
        body_lines = points or ["I wanted to get in touch about our work together."]
        subject = f"About {pname}" if project else "Hello"

    if tone == "concise":
        body_lines = [line for line in body_lines if line][:6]
    greeting = GREETING[tone].format(name=name)
    signoff = SIGNOFF[tone] + (f"\n{sender}" if sender else "")
    body = "\n".join([greeting, "", *body_lines, "", signoff]).strip()
    return {"subject": subject, "body": body, "key_points": points[:6]}


# --- assistant ----------------------------------------------------------------
DEMO_HELP = (
    "Demo mode understands a few set questions, for example: which projects are overdue, "
    "show my pending tasks, summarize this week's progress, who has the highest workload, "
    "generate a project status report, or which invoices are unpaid. "
    "Connect an Anthropic API key for free-form questions."
)


def _intent(text, tool_names):
    low = _norm(text)
    key = re.search(r"\b([A-Z][A-Z0-9]{1,5})\b", text or "")
    project_key = key.group(1) if key and key.group(1) not in {"AI", "OK", "PM"} else None
    rules = [
        (("invoice", "unpaid", "payment", "billing"), "list_invoices", {}),
        (("workload", "busiest", "capacity", "overloaded", "highest load"), "team_workload", {}),
        (("this week", "weekly", "week's", "progress"), "weekly_summary", {}),
        (("status report", "report"), "project_status", {"project_key": project_key}),
        (("overdue", "late", "behind"), "list_projects", {"overdue_only": True}),
        (("my task", "pending task", "my pending", "assigned to me", "my work"), "list_tasks",
         {"scope": "mine", "status": "open", "overdue_only": False, "project_key": None}),
        (("project",), "list_projects", {"overdue_only": False}),
        (("task",), "list_tasks", {"scope": "all", "status": "open", "overdue_only": False, "project_key": project_key}),
    ]
    for words, tool, args in rules:
        if tool in tool_names and any(w in low for w in words):
            return tool, args
    return None, None


def demo_converse(messages, tools):
    names = {t["name"] for t in tools}
    last = messages[-1]
    content = last["content"]
    if isinstance(content, list) and any(b.get("type") == "tool_result" for b in content):
        # Second step: turn the tool results into an answer.
        lines = []
        for b in content:
            if b.get("type") != "tool_result":
                continue
            try:
                data = json.loads(b["content"])
            except (ValueError, TypeError, KeyError):
                data = {}
            if data.get("summary"):
                lines.append(data["summary"])
            for row in (data.get("rows") or [])[:10]:
                lines.append(f"- {row.get('line') or row}")
            if data.get("error"):
                lines.append(data["error"])
        text = "\n".join(lines) or "I couldn't find anything for that."
        return [{"type": "text", "text": f"{text}\n\n_Demo answer, written from your data without an AI model._"}], "end_turn"
    text = content if isinstance(content, str) else " ".join(b.get("text", "") for b in content if b.get("type") == "text")
    tool, args = _intent(text, names)
    if tool is None:
        return [{"type": "text", "text": DEMO_HELP}], "end_turn"
    use_id = "demo_" + re.sub(r"[^a-z0-9]", "", tool)[:20]
    return [{"type": "tool_use", "id": use_id, "name": tool, "input": args}], "tool_use"


class DemoProvider(AIProvider):
    name = "demo"
    is_demo = True
    model = "demo"

    BUILDERS = {
        "requirements": lambda ctx: demo_requirements(ctx["text"]),
        "requirements_section": lambda ctx: {ctx["section"]: demo_requirements(ctx["text"])[ctx["section"]]},
        "plan": lambda ctx: demo_plan(ctx["inputs"]),
        "communication": demo_communication,
    }

    def generate(self, *, task, system, prompt, schema, context) -> AIResult:
        return AIResult(data=self.BUILDERS[task](context), provider=self.name, model=self.model, is_demo=True, usage=AIUsage())

    def converse(self, *, system, messages, tools) -> ChatResponse:
        content, stop = demo_converse(messages, tools)
        return ChatResponse(content=content, stop_reason=stop, provider=self.name, model=self.model, usage=AIUsage())
