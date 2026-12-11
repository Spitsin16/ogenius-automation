from celery import Celery

from app.core.settings import get_settings


celery = Celery("ogenius_automation", broker=get_settings().redis_url.get_secret_value())
celery.conf.update(
    accept_content=["json"],
    task_serializer="json",
    task_ignore_result=True,
    broker_connection_retry_on_startup=True,
)
