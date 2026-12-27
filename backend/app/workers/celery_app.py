"""Celery application and periodic tasks. Used when REDIS_URL is configured (docker compose worker)."""
from __future__ import annotations

from celery import Celery
from celery.schedules import crontab

from app.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "pickwise",
    broker=settings.REDIS_URL or "redis://localhost:6379/0",
    backend=settings.REDIS_URL or "redis://localhost:6379/0",
    include=["app.workers.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    task_time_limit=600,
    task_soft_time_limit=540,
    worker_max_tasks_per_child=200,
)

celery_app.conf.beat_schedule = {
    "check-price-alerts": {"task": "pickwise.check_price_alerts", "schedule": crontab(minute="*/15")},
    "refresh-catalog": {"task": "pickwise.refresh_catalog", "schedule": crontab(minute="0", hour="*/6")},
    "cleanup-sessions": {"task": "pickwise.cleanup_sessions", "schedule": crontab(minute="30", hour="3")},
}
