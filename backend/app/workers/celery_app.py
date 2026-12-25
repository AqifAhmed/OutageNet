from celery import Celery

from app.core.config import get_settings

celery = Celery("outagenet", broker=get_settings().redis_url, include=["app.workers.tasks"])
celery.conf.update(
    task_ignore_result=True,
    task_acks_late=True,
    timezone="Asia/Karachi",
    broker_connection_retry_on_startup=True,
    beat_schedule={
        # picks up the reports of any job that was lost; dropped if the workers are a minute behind
        "detection": {"task": "runDetection", "schedule": 60, "options": {"expires": 55}},
    },
)
