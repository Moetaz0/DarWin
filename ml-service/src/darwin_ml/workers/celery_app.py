from celery import Celery

from darwin_ml.settings import REDIS_URL


celery_app = Celery(
    "darwin_ai",
    broker=f"{REDIS_URL}/1",
    backend=f"{REDIS_URL}/2",
    include=["darwin_ml.workers.tasks"],
)
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    task_track_started=True,
    result_expires=3600,
    broker_connection_retry_on_startup=True,
)
