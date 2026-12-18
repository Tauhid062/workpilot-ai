from django.apps import AppConfig


class FinanceConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.finance"
    label = "finance"
    verbose_name = "Proposals, invoices and payments"

    def ready(self):
        from apps.ai_assistant.providers.demo import DemoProvider

        from .demo import demo_proposal

        DemoProvider.BUILDERS.setdefault("proposal", demo_proposal)
