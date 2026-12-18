from django.db import migrations


def seed(apps, schema_editor):
    from apps.organizations.services import sync_rbac

    sync_rbac(apps.get_model("organizations", "Permission"), apps.get_model("organizations", "Role"))


class Migration(migrations.Migration):
    dependencies = [("organizations", "0001_initial")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
