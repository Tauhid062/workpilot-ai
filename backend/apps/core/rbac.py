"""Role-based access control: the single source of truth.

The `Permission` and `Role` tables are seeded from these dictionaries by a
data migration and by `manage.py sync_rbac`. Backend permission classes check
permission codenames; the frontend receives the same codenames for the active
membership and only uses them to decide what to show.

Platform "Super Admin" is not an organization role. It is `User.is_superuser`
and is checked with `IsSuperAdmin`.
"""

# codename -> (module, description)
PERMISSIONS: dict[str, tuple[str, str]] = {
    # workspace
    "organization.view": ("organization", "View workspace details"),
    "organization.manage": ("organization", "Edit workspace settings"),
    "organization.delete": ("organization", "Delete the workspace"),
    "members.view": ("team", "View team members"),
    "members.invite": ("team", "Invite people to the workspace"),
    "members.manage": ("team", "Change roles and remove members"),
    "audit.view": ("organization", "View the workspace audit log"),
    "integrations.manage": ("integrations", "Connect and manage integrations"),
    "billing.manage": ("billing", "Manage subscription and billing"),
    # delivery
    "projects.view": ("projects", "View projects the user belongs to"),
    "projects.view_all": ("projects", "View every project in the workspace"),
    "projects.create": ("projects", "Create projects"),
    "projects.manage": ("projects", "Edit, archive and delete projects"),
    "milestones.manage": ("projects", "Create and edit milestones"),
    "tasks.view": ("tasks", "View tasks"),
    "tasks.create": ("tasks", "Create tasks"),
    "tasks.manage": ("tasks", "Edit, assign and delete any task"),
    "tasks.update_assigned": ("tasks", "Update tasks assigned to the user"),
    "bugs.report": ("qa", "Report bugs"),
    "bugs.manage": ("qa", "Triage, assign and close bugs"),
    # clients and money
    "clients.view": ("clients", "View clients"),
    "clients.manage": ("clients", "Create and edit clients"),
    "proposals.view": ("finance", "View proposals"),
    "proposals.manage": ("finance", "Create and send proposals"),
    "invoices.view": ("finance", "View invoices"),
    "invoices.manage": ("finance", "Create and send invoices"),
    # client portal
    "requests.submit": ("portal", "Submit project requests"),
    "deliverables.approve": ("portal", "Approve deliverables and request revisions"),
    "feedback.submit": ("portal", "Submit feedback"),
    # automation, AI, insight
    "workflows.view": ("workflows", "View automation workflows"),
    "workflows.manage": ("workflows", "Create, edit and activate workflows"),
    "workflows.approve": ("workflows", "Approve or reject steps that workflows wait on"),
    "ai.use": ("ai", "Use the AI planner, communication drafts and business assistant"),
    "ai.requirements": ("ai", "Analyze project requirements with AI"),
    "ai.usage.view": ("ai", "View the workspace's AI usage"),
    "analytics.view": ("analytics", "View analytics and reports"),
    "messages.use": ("messages", "Read and send messages on the user's projects"),
    "email.send": ("integrations", "Email approved drafts to clients"),
}

ALL = list(PERMISSIONS)

OWNER = "owner"
PROJECT_MANAGER = "project_manager"
DEVELOPER = "developer"
FREELANCER = "freelancer"
CLIENT = "client"

# key -> (name, description, permissions)
ROLES: dict[str, tuple[str, str, list[str]]] = {
    OWNER: (
        "Company Owner",
        "Full control of the company workspace.",
        ALL,
    ),
    PROJECT_MANAGER: (
        "Project Manager",
        "Runs projects, plans work and talks to clients.",
        [
            "organization.view",
            "members.view",
            "members.invite",
            "projects.view",
            "projects.create",
            "projects.manage",
            "milestones.manage",
            "tasks.view",
            "tasks.create",
            "tasks.manage",
            "tasks.update_assigned",
            "bugs.report",
            "bugs.manage",
            "clients.view",
            "proposals.view",
            "invoices.view",
            "workflows.view",
            "workflows.approve",
            "ai.use",
            "ai.requirements",
            "analytics.view",
            "messages.use",
            "email.send",
        ],
    ),
    DEVELOPER: (
        "Developer",
        "Works on assigned projects and tasks.",
        [
            "organization.view",
            "members.view",
            "projects.view",
            "tasks.view",
            "tasks.create",
            "tasks.update_assigned",
            "bugs.report",
            "ai.use",
            "messages.use",
        ],
    ),
    FREELANCER: (
        "Freelancer",
        "Owns a personal workspace with clients, projects and billing.",
        ALL,
    ),
    CLIENT: (
        "Client",
        "Sees only their own projects, approvals and invoices.",
        [
            "organization.view",
            "projects.view",
            "tasks.view",
            "requests.submit",
            "deliverables.approve",
            "feedback.submit",
            "invoices.view",
            "proposals.view",
            "ai.requirements",
            "messages.use",
        ],
    ),
}

# Which roles each role may give to someone else (invite or change role).
ASSIGNABLE_ROLES: dict[str, set[str]] = {
    OWNER: {OWNER, PROJECT_MANAGER, DEVELOPER, CLIENT},
    FREELANCER: {DEVELOPER, CLIENT},
    PROJECT_MANAGER: {DEVELOPER, CLIENT},
    DEVELOPER: set(),
    CLIENT: set(),
}

# Roles that "own" a workspace and protect it from losing its last admin.
ADMIN_ROLES = {OWNER, FREELANCER}
ROLE_KEYS = list(ROLES)


def role_permissions(role_key: str) -> set[str]:
    return set(ROLES[role_key][2]) if role_key in ROLES else set()


def can_assign(actor_role: str, target_role: str) -> bool:
    return target_role in ASSIGNABLE_ROLES.get(actor_role, set())
