from django.apps import AppConfig


class QaConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.qa"
    label = "qa"
    verbose_name = "Bugs and QA"

    def ready(self):
        from apps.ai_assistant.providers.demo import DemoProvider

        from .demo import demo_bug_assist, demo_qa_summary

        DemoProvider.BUILDERS.setdefault("bug_assist", demo_bug_assist)
        DemoProvider.BUILDERS.setdefault("qa_summary", demo_qa_summary)
