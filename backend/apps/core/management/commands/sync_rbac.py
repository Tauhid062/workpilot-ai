from django.core.management.base import BaseCommand

from apps.organizations.services import sync_rbac


class Command(BaseCommand):
    help = "Create or update system roles and permissions from apps/core/rbac.py"

    def handle(self, *args, **options):
        sync_rbac()
        self.stdout.write(self.style.SUCCESS("Roles and permissions are in sync."))
