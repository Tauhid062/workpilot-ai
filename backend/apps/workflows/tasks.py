"""Background jobs for workflows. Runs never execute in a web request,
except test runs, which change nothing."""
import logging

from celery import shared_task

from . import engine

log = logging.getLogger(__name__)


@shared_task(name="workflows.dispatch_event")
def dispatch_event(organization_id, event, payload, key, depth=0, source_workflow_id=None):
    from .models import Workflow

    started = 0
    for wf in Workflow.objects.filter(organization_id=organization_id, trigger_type=event, is_active=True):
        if source_workflow_id and str(wf.pk) == source_workflow_id:
            continue  # a workflow never triggers itself
        if not engine.trigger_matches(wf, payload):
            continue
        ex = engine.start(wf, event=event, payload=payload, key=key, depth=depth)
        if ex is not None and ex.status == ex.Status.QUEUED:
            engine.queue_run(ex.pk)
            started += 1
    return started


@shared_task(name="workflows.run_execution", acks_late=True)
def run_execution(execution_id):
    engine.run(execution_id)


@shared_task(name="workflows.tick")
def tick():
    return engine.tick()
