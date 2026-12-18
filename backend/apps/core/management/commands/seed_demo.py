"""Development-only demo data.

    python manage.py seed_demo            # create (idempotent)
    python manage.py seed_demo --reset    # delete demo accounts first

Every demo account uses the password in DEMO_PASSWORD and an @demo.workpilot.dev
address. Refuses to run when DEBUG is off unless --force is given.
"""
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.core import rbac
from apps.organizations.models import Invitation, Organization, OrganizationMembership
from apps.organizations.services import create_organization, sync_rbac, system_role

from ._demo_money import seed_freelancer_money, seed_money
from ._demo_work import seed_freelancer_work, seed_work, seed_workflows

User = get_user_model()
DEMO_DOMAIN = "demo.workpilot.dev"
DEMO_PASSWORD = "WorkPilot!Demo1"

COMPANY = "Northwind Digital"
PEOPLE = [
    # email local part, full name, title, role, account type
    ("owner", "Amelia Hart", "Founder & CEO", rbac.OWNER, "company_owner"),
    ("pm.rahim", "Rahim Chowdhury", "Senior Project Manager", rbac.PROJECT_MANAGER, "employee"),
    ("pm.sofia", "Sofia Lindqvist", "Project Manager", rbac.PROJECT_MANAGER, "employee"),
    ("dev.nadia", "Nadia Islam", "Full-Stack Engineer", rbac.DEVELOPER, "employee"),
    ("dev.marco", "Marco Bianchi", "Frontend Engineer", rbac.DEVELOPER, "employee"),
    ("dev.kenji", "Kenji Watanabe", "Backend Engineer", rbac.DEVELOPER, "employee"),
    ("dev.leah", "Leah Okafor", "QA Engineer", rbac.DEVELOPER, "employee"),
    ("client.greenleaf", "Daniel Greene", "CTO, Greenleaf Retail", rbac.CLIENT, "client"),
    ("client.medisync", "Priya Raman", "Product Lead, MediSync", rbac.CLIENT, "client"),
    ("client.orbit", "Tom Becker", "Founder, Orbit Logistics", rbac.CLIENT, "client"),
]


def email(local):
    return f"{local}@{DEMO_DOMAIN}"


class Command(BaseCommand):
    help = "Create development demo accounts and workspaces."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Delete existing demo data first.")
        parser.add_argument("--force", action="store_true", help="Allow running with DEBUG off.")

    def _user(self, local, name, title, account_type, superuser=False):
        user, created = User.objects.get_or_create(
            email=email(local),
            defaults={
                "full_name": name,
                "job_title": title,
                "account_type": account_type,
                "email_verified_at": timezone.now(),
                "onboarding_completed_at": timezone.now(),
                "is_superuser": superuser,
                "is_staff": superuser,
            },
        )
        if created:
            user.set_password(DEMO_PASSWORD)
            user.save()
        return user

    @transaction.atomic
    def handle(self, *args, reset=False, force=False, **options):
        if not settings.DEBUG and not force:
            raise CommandError("seed_demo is for development. Use --force to run it with DEBUG off.")
        sync_rbac()

        if reset:
            Organization.all_objects.filter(created_by__email__endswith=f"@{DEMO_DOMAIN}").delete()
            User.objects.filter(email__endswith=f"@{DEMO_DOMAIN}").delete()

        self._user("admin", "Platform Admin", "Super Admin", "", superuser=True)

        owner = self._user(*PEOPLE[0][:3], PEOPLE[0][4])
        org = Organization.objects.filter(name=COMPANY, created_by=owner).first()
        if org is None:
            org = create_organization(
                user=owner,
                name=COMPANY,
                kind=Organization.Kind.COMPANY,
                work_type="Software development agency",
                team_size="11-50",
                website="https://northwind.example",
                plan=Organization.Plan.AGENCY,
            )
        for local, name, title, role_key, account_type in PEOPLE[1:]:
            user = self._user(local, name, title, account_type)
            OrganizationMembership.objects.get_or_create(
                organization=org,
                user=user,
                defaults={"role": system_role(role_key), "title": title, "invited_by": owner},
            )
            if user.last_active_organization_id is None:
                user.last_active_organization = org
                user.save(update_fields=["last_active_organization"])

        users = {local: User.objects.get(email=email(local)) for local, *_ in PEOPLE}
        seed_work(org, users, owner, self.stdout)
        seed_workflows(org, owner, self.stdout)
        seed_money(org, users, owner, self.stdout)

        freelancer = self._user("freelancer", "Ayesha Karim", "Independent Product Designer", "freelancer")
        if not Organization.objects.filter(created_by=freelancer).exists():
            studio = create_organization(
                user=freelancer,
                name="Ayesha Karim Studio",
                kind=Organization.Kind.FREELANCER,
                work_type="Product design and web apps",
                team_size="solo",
                plan=Organization.Plan.FREELANCER,
            )
            client = User.objects.get(email=email("client.orbit"))
            OrganizationMembership.objects.get_or_create(
                organization=studio, user=client, defaults={"role": system_role(rbac.CLIENT)}
            )
        studio = Organization.objects.filter(created_by=freelancer).first()
        seed_freelancer_work(studio, freelancer, User.objects.get(email=email("client.orbit")))
        seed_freelancer_money(studio, freelancer, self.stdout)

        # One pending invitation so the Team page has something to show.
        if not Invitation.objects.filter(organization=org, status="pending").exists():
            raw, hashed = Invitation.generate_token()
            Invitation.objects.create(
                organization=org,
                email=f"new.hire@{DEMO_DOMAIN}",
                role=system_role(rbac.DEVELOPER),
                token_hash=hashed,
                invited_by=owner,
                message="Welcome aboard! Join us on WorkPilot.",
                expires_at=timezone.now() + Invitation.DEFAULT_TTL,
            )

        self.stdout.write(self.style.SUCCESS("Demo data ready (development only)."))
        self.stdout.write(f"Password for every demo account: {DEMO_PASSWORD}")
        rows = [("Super Admin", email("admin"))] + [(r, email(l)) for l, _, _, r, _ in PEOPLE]
        rows.append((rbac.FREELANCER, email("freelancer")))
        for role, addr in rows:
            self.stdout.write(f"  {role:<16} {addr}")
