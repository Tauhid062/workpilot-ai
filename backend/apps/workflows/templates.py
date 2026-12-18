"""Ready-made workflows people can start from. Each one is a normal graph."""


def _n(id, type, x, y, config=None, label=""):
    node = {"id": id, "type": type, "position": {"x": x, "y": y}, "config": config or {}}
    if label:
        node["label"] = label
    return node


def _e(source, target, handle="next"):
    return {"id": f"{source}-{handle}-{target}", "source": source, "target": target, "sourceHandle": handle}


TEMPLATES = {
    "client_request_to_project": {
        "name": "Client request to project",
        "description": "When a client sends a request: analyze it with AI, tell the owners, wait for approval, then create the project.",
        "graph": {
            "nodes": [
                _n("trigger", "client_request.created", 0, 0),
                _n("analyze", "action.analyze_request", 0, 140),
                _n("tell", "action.notify", 0, 280, {
                    "to": "owners", "title": "New request from {{client.name}}: {{client_request.title}}",
                    "message": "The AI analysis \u201c{{analysis.title}}\u201d is ready in Requirements.",
                }),
                _n("approve", "control.approval", 0, 420, {
                    "title": "Create a project for \u201c{{client_request.title}}\u201d?",
                    "message": "Check the analysis in Requirements first. Approving creates the project with its milestones and tasks.",
                    "approver": "owners", "expires_in_days": 7,
                }),
                _n("create", "action.create_project", 0, 560, {"name": ""}),
                _n("done", "action.notify", 0, 700, {
                    "to": "owners", "title": "Project {{created_project.name}} was created",
                    "message": "Approved with the note: {{approval.note}}",
                }),
            ],
            "edges": [_e("trigger", "analyze"), _e("analyze", "tell"), _e("tell", "approve"), _e("approve", "create"),
                      _e("create", "done")],
        },
    },
    "urgent_task_alert": {
        "name": "Urgent task alert",
        "description": "When an urgent task is created, tell the project lead.",
        "graph": {
            "nodes": [
                _n("trigger", "task.created", 0, 0),
                _n("urgent", "condition.task_priority", 0, 140, {"priority": "urgent"}),
                _n("tell", "action.notify", -160, 300, {
                    "to": "project_lead", "title": "Urgent task {{task.code}}: {{task.title}}",
                    "message": "Created by {{actor.name}}.",
                }),
            ],
            "edges": [_e("trigger", "urgent"), _e("urgent", "tell", "true")],
        },
    },
    "overdue_reminder": {
        "name": "Overdue task reminder",
        "description": "The day after a task's due date passes, remind the assignee and the project lead.",
        "graph": {
            "nodes": [
                _n("trigger", "task.overdue", 0, 0),
                _n("assignee", "action.notify", -160, 160, {
                    "to": "task_assignee", "title": "{{task.code}} is overdue",
                    "message": "\u201c{{task.title}}\u201d was due on {{task.due_date}}.",
                }),
                _n("lead", "action.notify", 160, 160, {
                    "to": "project_lead", "title": "{{task.code}} in {{project.name}} is overdue",
                    "message": "Assigned to {{task.assignee_name}}. It was due on {{task.due_date}}.",
                }),
            ],
            "edges": [_e("trigger", "assignee"), _e("trigger", "lead")],
        },
    },
    "weekly_client_update": {
        "name": "Weekly client update draft",
        "description": "Every Friday at 16:00, draft a client update for a project. Nothing is sent until someone approves it in Drafts.",
        "needs_project": True,
        "graph": {
            "nodes": [
                _n("trigger", "schedule", 0, 0, {"frequency": "weekly", "time": "16:00", "weekday": "4"}),
                _n("draft", "action.client_update_draft", 0, 140, {"project": "", "tone": "professional",
                                                                   "instructions": "What we finished this week and what comes next."}),
                _n("tell", "action.notify", 0, 280, {
                    "to": "owners", "title": "The weekly client update is ready to review",
                    "message": "Open Drafts to check it and send it.",
                }),
            ],
            "edges": [_e("trigger", "draft"), _e("draft", "tell")],
        },
    },
}


def public():
    return [
        {"key": k, "name": t["name"], "description": t["description"], "needs_project": t.get("needs_project", False),
         "trigger_type": t["graph"]["nodes"][0]["type"]}
        for k, t in TEMPLATES.items()
    ]
