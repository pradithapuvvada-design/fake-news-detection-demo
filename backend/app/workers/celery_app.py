from celery import Celery
from celery.schedules import crontab

from app.core.config import get_settings

s = get_settings()
celery_app = Celery("fnd", broker=s.redis_url, include=["app.workers.tasks"])  # results live in PostgreSQL, so no result backend
celery_app.conf.task_track_started = True
celery_app.conf.beat_schedule = {  # run the worker with -B (compose does) to enable this
    "cleanup-guest-data": {"task": "cleanup_guest_data", "schedule": crontab(minute=15)},
}
# Fail fast when Redis is down so the API can fall back to in-process jobs instead of hanging
celery_app.conf.broker_connection_timeout = 2
celery_app.conf.broker_connection_retry_on_startup = True
celery_app.conf.task_publish_retry_policy = {"max_retries": 1, "interval_start": 0, "interval_step": 0.2, "interval_max": 0.2}
