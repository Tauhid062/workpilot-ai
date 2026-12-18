"""Demo clients, projects, milestones and tasks for seed_demo."""
import random
from datetime import timedelta
from decimal import Decimal

from django.utils import timezone

from apps.clients.models import Client, ClientRequest
from apps.organizations.models import OrganizationMembership
from apps.projects import services
from apps.projects.models import Milestone, Project, Task, TaskComment

SKILLS = {
    "pm.rahim": (["Agile", "Client communication", "Roadmapping"], 40),
    "pm.sofia": (["Scrum", "UX research", "Budgeting"], 32),
    "dev.nadia": (["React", "Django", "PostgreSQL", "TypeScript"], 40),
    "dev.marco": (["React", "Tailwind", "Figma", "Accessibility"], 40),
    "dev.kenji": (["Django", "Celery", "Redis", "AWS"], 40),
    "dev.leah": (["Playwright", "Pytest", "Manual QA"], 30),
}

CLIENTS = [
    ("Greenleaf Retail", "client.greenleaf", "Retail", "United Kingdom"),
    ("MediSync Health", "client.medisync", "Healthcare", "India"),
    ("Orbit Logistics", "client.orbit", "Logistics", "Germany"),
]

# name, client index, lead, members, status, start offset, length days, budget
PROJECTS = [
    ("Greenleaf Storefront", 0, "pm.rahim", ["dev.nadia", "dev.marco", "dev.leah"], "active", -40, 90, "48000"),
    ("MediSync Patient Portal", 1, "pm.sofia", ["dev.kenji", "dev.nadia", "dev.leah"], "active", -20, 120, "72000"),
    ("Orbit Fleet Dashboard", 2, "pm.rahim", ["dev.kenji", "dev.marco"], "planning", 10, 75, "36000"),
    ("Northwind Website Refresh", None, "pm.sofia", ["dev.marco"], "completed", -110, 60, None),
]

MILESTONES = ["Discovery & design", "Core build", "Beta & QA", "Launch"]

TASKS = [
    "Set up project repository and CI",
    "Design system tokens",
    "User authentication flow",
    "Product listing page",
    "Search with filters",
    "Shopping cart",
    "Checkout and payments integration",
    "Order history",
    "Admin reporting",
    "Email notifications",
    "Accessibility audit",
    "Performance budget",
    "End-to-end test suite",
    "Staging deployment",
    "Analytics events",
    "Content migration",
]
PRIORITIES = ["low", "medium", "medium", "high", "urgent"]


def seed_work(org, users, owner, stdout):
    if Project.all_objects.filter(organization=org).exists():
        return
    rng = random.Random(42)
    today = timezone.localdate()
    owner_m = OrganizationMembership.objects.select_related("organization", "role").get(organization=org, user=owner)

    for local, (skills, cap) in SKILLS.items():
        OrganizationMembership.objects.filter(organization=org, user=users[local]).update(
            skills=skills, weekly_capacity_hours=cap
        )
    OrganizationMembership.objects.filter(organization=org, user=owner).update(
        skills=["Strategy", "Sales"], weekly_capacity_hours=20
    )

    clients = []
    for name, local, industry, country in CLIENTS:
        c = Client.objects.create(
            organization=org,
            name=name,
            company=name,
            email=f"billing@{name.split()[0].lower()}.example",
            industry=industry,
            country=country,
            created_by=owner,
        )
        c.portal_users.set([users[local]])
        clients.append(c)

    for name, ci, lead, members, status, start, length, budget in PROJECTS:
        start_date = today + timedelta(days=start)
        project = services.create_project(
            membership=owner_m,
            name=name,
            client=clients[ci] if ci is not None else None,
            lead=users[lead],
            member_ids=[users[m].pk for m in members],
            status=status,
            priority=rng.choice(["medium", "high"]),
            start_date=start_date,
            due_date=start_date + timedelta(days=length),
            budget=Decimal(budget) if budget else None,
            description=f"{name}: delivery plan, milestones and tasks for the demo workspace.",
            color=rng.choice(["#6366f1", "#0ea5e9", "#10b981", "#f59e0b", "#ec4899"]),
        )
        step = length // len(MILESTONES)
        milestones = []
        for i, title in enumerate(MILESTONES):
            ms_due = start_date + timedelta(days=step * (i + 1))
            done = status == "completed" or ms_due < today
            milestones.append(
                Milestone.objects.create(
                    project=project,
                    title=title,
                    start_date=start_date + timedelta(days=step * i),
                    due_date=ms_due,
                    position=i + 1,
                    status=Milestone.Status.DONE if done else Milestone.Status.OPEN,
                    completed_at=timezone.now() if done else None,
                )
            )
        team = [users[m] for m in members]
        count = 6 if status == "planning" else 12
        for i, title in enumerate(rng.sample(TASKS, count)):
            ms = milestones[min(i * len(milestones) // count, len(milestones) - 1)]
            if status == "completed":
                task_status = "done"
            elif status == "planning":
                task_status = rng.choice(["backlog", "backlog", "todo"])
            elif ms.status == Milestone.Status.DONE:
                task_status = rng.choice(["done", "done", "done", "review"])
            else:
                task_status = rng.choice(["todo", "todo", "in_progress", "in_progress", "review", "backlog"])
            due = ms.due_date - timedelta(days=rng.randint(0, 6))
            task = services.create_task(
                project=project,
                membership=owner_m,
                title=title,
                milestone=ms,
                status=task_status,
                priority=rng.choice(PRIORITIES),
                assignee=rng.choice(team),
                start_date=due - timedelta(days=rng.randint(3, 10)),
                due_date=due,
                estimate_hours=Decimal(rng.choice([2, 3, 4, 6, 8, 12, 16])),
                labels=rng.sample(["frontend", "backend", "design", "qa", "infra"], 1),
                description=f"Deliver “{title.lower()}” for {name}. Acceptance criteria are in the spec.",
            )
            if task_status == "done":
                Task.objects.filter(pk=task.pk).update(
                    completed_at=timezone.now() - timedelta(days=rng.randint(0, 50))
                )
            if rng.random() < 0.6:
                for sub in ["Draft", "Review", "Polish"][: rng.randint(1, 3)]:
                    s = services.add_subtask(task, membership=owner_m, title=f"{sub}: {title.lower()}")
                    if task_status == "done" or rng.random() < 0.4:
                        services.update_subtask(s, membership=owner_m, is_done=True)
            if rng.random() < 0.4:
                TaskComment.objects.create(task=task, author=users[lead], body="Let's keep the client updated on this one.")
            if rng.random() < 0.2:
                TaskComment.objects.create(
                    task=task, author=users[lead], body="Internal: estimate looks tight, watch the hours.", is_internal=True
                )

    ClientRequest.objects.create(
        organization=org,
        client=clients[0],
        project=Project.objects.get(organization=org, name="Greenleaf Storefront"),
        kind=ClientRequest.Kind.FEATURE,
        title="Add Apple Pay at checkout",
        description="Many of our mobile shoppers ask for it.",
        submitted_by=users["client.greenleaf"],
    )
    stdout.write("  + demo clients, projects, milestones and tasks")


def seed_freelancer_work(studio, freelancer, client_user):
    if Project.all_objects.filter(organization=studio).exists():
        return
    m = OrganizationMembership.objects.select_related("organization", "role").get(organization=studio, user=freelancer)
    today = timezone.localdate()
    c = Client.objects.create(organization=studio, name="Orbit Logistics", company="Orbit Logistics", created_by=freelancer)
    c.portal_users.set([client_user])
    p = services.create_project(
        membership=m,
        name="Orbit Brand & Landing Page",
        client=c,
        status="active",
        start_date=today - timedelta(days=10),
        due_date=today + timedelta(days=25),
        budget=Decimal("6500"),
    )
    for i, (title, st) in enumerate(
        [("Moodboard", "done"), ("Logo concepts", "review"), ("Landing page design", "in_progress"), ("Build in Webflow", "todo")]
    ):
        services.create_task(
            project=p,
            membership=m,
            title=title,
            status=st,
            assignee=freelancer,
            due_date=today + timedelta(days=i * 7 - 3),
            estimate_hours=Decimal(6),
        )


def seed_workflows(org, owner, stdout):
    """Sample workflows from the templates, and one test run for history."""
    from apps.notifications.models import Notification
    from apps.notifications.services import notify
    from apps.organizations.models import OrganizationMembership
    from apps.workflows import engine
    from apps.workflows import services as wf_services
    from apps.workflows.models import Workflow

    if Workflow.all_objects.filter(organization=org).exists():
        return
    membership = OrganizationMembership.objects.select_related("role", "user", "organization").get(organization=org, user=owner)
    made = {}
    for key in ("client_request_to_project", "urgent_task_alert", "overdue_reminder", "weekly_client_update"):
        made[key] = wf_services.from_template(membership=membership, key=key)
    weekly = made["weekly_client_update"]
    project = Project.objects.filter(organization=org).order_by("created_at").first()
    if project is not None:
        graph = weekly.graph
        for node in graph["nodes"]:
            if node["type"] == "action.client_update_draft":
                node["config"]["project"] = str(project.pk)
        wf_services.update_workflow(weekly, membership=membership, graph=graph)
    for key in ("client_request_to_project", "urgent_task_alert", "overdue_reminder"):
        wf_services.activate(made[key], membership=membership)
    engine.test_run(made["urgent_task_alert"], membership=membership)
    notify(
        organization_id=org.pk, users=[owner], kind=Notification.Kind.SYSTEM, link="/app/workflows",
        title="Workflows are ready", body="Three sample workflows are on. Open Workflows to see them or build your own.",
    )
    stdout.write("  + sample workflows and a notification")
