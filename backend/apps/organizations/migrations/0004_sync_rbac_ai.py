from django.db import migrations


def sync(apps, schema_editor):
    from apps.organizations.services import sync_rbac

    sync_rbac(apps.get_model("organizations", "Permission"), apps.get_model("organizations", "Role"))


class Migration(migrations.Migration):
    """Phase 3 adds ai.requirements and ai.usage.view."""

    dependencies = [("organizations", "0003_organizationmembership_skills_and_more")]
    operations = [migrations.RunPython(sync, migrations.RunPython.noop)]
