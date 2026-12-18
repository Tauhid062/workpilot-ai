from django.db import migrations


def sync(apps, schema_editor):
    from apps.organizations.services import sync_rbac

    sync_rbac(apps.get_model("organizations", "Permission"), apps.get_model("organizations", "Role"))


class Migration(migrations.Migration):
    """Phase 6 adds messages.use and email.send."""

    dependencies = [("organizations", "0005_sync_rbac_workflows")]
    operations = [migrations.RunPython(sync, migrations.RunPython.noop)]
