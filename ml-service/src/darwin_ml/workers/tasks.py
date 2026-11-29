from pathlib import Path

from darwin_ml.inference.classifier import predict_image
from darwin_ml.workers.celery_app import celery_app


@celery_app.task(
    name="darwin_ml.workers.tasks.predict_photo",
    bind=True,
    max_retries=2,
    default_retry_delay=3,
)
def predict_photo(self, image_path: str) -> dict:
    path = Path(image_path)
    try:
        image_bytes = path.read_bytes()
    except OSError as exc:
        if self.request.retries < self.max_retries:
            raise self.retry(exc=exc)
        path.unlink(missing_ok=True)
        raise

    try:
        return predict_image(image_bytes)
    finally:
        path.unlink(missing_ok=True)
