from django.db import migrations


def sync(apps, schema_editor):
    from apps.organizations.services import sync_rbac

    sync_rbac(apps.get_model("organizations", "Permission"), apps.get_model("organizations", "Role"))


class Migration(migrations.Migration):
    """Phase 4 adds workflows.approve."""

    dependencies = [("organizations", "0004_sync_rbac_ai")]
    operations = [migrations.RunPython(sync, migrations.RunPython.noop)]
