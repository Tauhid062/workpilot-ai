"""Demo bugs, proposals, invoices, payments and a billing record for seed_demo.

Everything goes through the normal services, so totals, numbers and
statuses are computed the same way as for real data. Demo payments are
either marked as recorded by hand or as simulated (test mode)."""
from datetime import timedelta
from decimal import Decimal

from django.utils import timezone

from apps.billing import services as billing
from apps.billing.models import BillingRecord
from apps.clients.models import Client
from apps.finance import services as finance
from apps.finance.models import Invoice, Proposal
from apps.organizations.models import OrganizationMembership
from apps.projects.models import Project
from apps.qa import services as qa
from apps.qa.models import BugReport

D = Decimal

BUGS = [
    # project, reporter, assignee, title, severity, priority, final status
    ("Greenleaf Storefront", "dev.leah", "dev.nadia", "Checkout total ignores the discount code", "critical", "urgent", "in_progress"),
    ("Greenleaf Storefront", "dev.leah", "dev.marco", "Product images stretch on narrow phones", "medium", "medium", "fixed"),
    ("Greenleaf Storefront", "client.greenleaf", None, "Search shows sold-out items first", "low", "low", "open"),
    ("MediSync Patient Portal", "dev.leah", "dev.kenji", "Appointment reminders sent twice", "high", "high", "assigned"),
    ("MediSync Patient Portal", "dev.leah", "dev.nadia", "Session expires while filling the intake form", "high", "high", "closed"),
    ("Orbit Fleet Dashboard", "dev.kenji", None, "Map tiles fail to load behind the office proxy", "medium", "medium", "open"),
]

PATH = {
    "assigned": [], "in_progress": ["in_progress"], "fixed": ["in_progress", "fixed"],
    "closed": ["in_progress", "fixed", "closed"], "open": [],
}


def _m(org, user):
    return OrganizationMembership.objects.select_related("organization", "role").get(organization=org, user=user)


def seed_money(org, users, owner, stdout):
    if BugReport.all_objects.filter(organization=org).exists() or Invoice.all_objects.filter(organization=org).exists():
        return
    owner_m = _m(org, owner)
    today = timezone.localdate()
    projects = {p.name: p for p in Project.objects.filter(organization=org)}

    for proj, reporter, assignee, title, severity, priority, final in BUGS:
        p = projects.get(proj)
        if p is None:
            continue
        rep_m = owner_m if reporter.startswith("client.") else _m(org, users[reporter])
        bug = qa.create_bug(
            membership=rep_m, project=p, title=title, severity=severity, priority=priority,
            description=f"Reported during {proj} testing." if not reporter.startswith("client.") else "Passed on from a client email.",
            steps_to_reproduce="1. Open the page\n2. Follow the normal flow\n3. Compare with the expected result",
            expected_result="Works as described in the requirements.", actual_result=title + ".",
            environment="Chrome 131, macOS 15" if "phone" not in title else "Safari, iPhone 15",
        )
        if assignee:
            qa.update_bug(bug, membership=owner_m, assignee=users[assignee], priority=priority)
        for step in PATH[final]:
            bug.refresh_from_db()
            qa.change_status(bug, membership=owner_m, status=step,
                             resolution="Fixed and covered by a test." if step == "fixed" else "")

    clients = {c.name: c for c in Client.objects.filter(organization=org)}
    gl, ms, ob = clients.get("Greenleaf Retail"), clients.get("MediSync Health"), clients.get("Orbit Logistics")

    # Proposals: one accepted (turned into an invoice), one waiting on the client, one draft.
    accepted = finance.create_proposal(
        membership=owner_m, client=gl, project=projects.get("Greenleaf Storefront"), title="Greenleaf Storefront, phase 2",
        summary="Loyalty points, gift cards and a faster checkout.", scope="Design, build and test the three features.",
        deliverables=[{"title": "Loyalty points", "description": "Earn and spend points at checkout."},
                      {"title": "Gift cards", "description": "Sell and redeem digital gift cards."}],
        timeline=[{"phase": "Design", "duration_weeks": 2, "description": "Flows and screens."},
                  {"phase": "Build and test", "duration_weeks": 5, "description": "Features, tests and release."}],
        pricing=[{"description": "Design", "quantity": "60", "unit_price": "85"},
                 {"description": "Development", "quantity": "180", "unit_price": "95"}],
        terms="50% when the work starts, 50% at launch.", currency="USD",
    )
    finance.send_proposal(accepted, membership=owner_m)
    finance.decide_proposal(accepted, membership=_m(org, users["client.greenleaf"]), accept=True, note="Looks good, let's go.")
    pending = finance.create_proposal(
        membership=owner_m, client=ob, project=projects.get("Orbit Fleet Dashboard"), title="Orbit Fleet Dashboard, build",
        summary="A live map of every truck with alerts for late deliveries.", currency="USD",
        pricing=[{"description": "Dashboard build", "quantity": "1", "unit_price": "36000"}],
        valid_until=today + timedelta(days=21),
    )
    finance.send_proposal(pending, membership=owner_m)
    finance.create_proposal(membership=owner_m, client=ms, title="MediSync telehealth add-on (draft)", currency="USD",
                            pricing=[{"description": "Video visits", "quantity": "1", "unit_price": "18000"}])

    # Invoices.
    inv1 = finance.invoice_from_proposal(Proposal.objects.get(pk=accepted.pk), membership=owner_m)
    finance.send_invoice(inv1, membership=owner_m)
    finance.record_payment(inv1, membership=owner_m, amount=D("11100.00"), method="bank_transfer", reference="Demo transfer",
                           note="Demo data: deposit recorded by hand.")

    old = finance.create_invoice(
        membership=owner_m, client=ms, project=projects.get("MediSync Patient Portal"), currency="USD", tax_rate=D("5"),
        issue_date=today - timedelta(days=40), due_date=today - timedelta(days=10),
        items=[{"description": "Sprint 3 and 4", "quantity": D("160"), "unit_price": D("90")}],
    )
    finance.send_invoice(old, membership=owner_m)
    finance.mark_overdue(today)

    paid = finance.create_invoice(
        membership=owner_m, client=gl, project=projects.get("Greenleaf Storefront"), currency="USD",
        issue_date=today - timedelta(days=20), due_date=today - timedelta(days=6),
        items=[{"description": "Hosting and support, last month", "quantity": D("1"), "unit_price": D("1200")}],
    )
    finance.send_invoice(paid, membership=owner_m)
    if finance.payments_mode() == "simulated":
        finance.simulate_payment(paid, membership=_m(org, users["client.greenleaf"]))
    finance.create_invoice(
        membership=owner_m, client=ob, currency="USD",
        items=[{"description": "Discovery workshop", "quantity": D("2"), "unit_price": D("1500")}],
    )

    # Billing: a clearly labelled simulated charge for the demo workspace's plan.
    sub = billing.subscription(org)
    BillingRecord.objects.create(
        organization=org, kind=BillingRecord.Kind.CHARGE, plan=org.plan, amount=D("79.00"), actor=owner,
        period_start=sub.current_period_start, period_end=sub.current_period_end, is_simulated=True,
        description="Demo data: simulated Agency plan charge. No money moved.",
    )
    stdout.write("  bugs, proposals, invoices and payments added")


def seed_freelancer_money(studio, freelancer, stdout):
    if Invoice.all_objects.filter(organization=studio).exists():
        return
    m = _m(studio, freelancer)
    client = Client.objects.filter(organization=studio).first()
    project = Project.objects.filter(organization=studio).first()
    if client is None:
        return
    inv = finance.create_invoice(
        membership=m, client=client, project=project, currency="USD",
        items=[{"description": "Brand identity", "quantity": D("1"), "unit_price": D("2800")}],
    )
    finance.send_invoice(inv, membership=m)
    finance.record_payment(inv, membership=m, amount=D("1400.00"), method="bank_transfer", note="Demo data: half up front.")
    stdout.write("  freelancer invoice added")
