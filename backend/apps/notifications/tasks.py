from celery import shared_task

from . import reminders


@shared_task(name="notifications.daily_reminders")
def daily_reminders():
    return reminders.run_daily()
