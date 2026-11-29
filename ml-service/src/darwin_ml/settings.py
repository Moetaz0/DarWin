import os
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATASET_DIR = PROJECT_ROOT / "dataset"
MODEL_DIR = PROJECT_ROOT / "models"
UPLOAD_DIR = PROJECT_ROOT / "tmp_uploads"

REDIS_URL = os.getenv("DARWIN_REDIS_URL", "redis://127.0.0.1:6379")
MAX_FILE_SIZE = 10 * 1024 * 1024
ALLOWED_CONTENT_TYPES = {"image/jpeg", "image/png", "image/webp"}
ASSISTANT_MODEL_ID = os.getenv(
    "DARWIN_ASSISTANT_MODEL",
    "Qwen/Qwen2.5-0.5B-Instruct",
)
ROOM_CAPTION_MODEL_ID = os.getenv(
    "DARWIN_ROOM_CAPTION_MODEL",
    "Salesforce/blip-image-captioning-base",
)

UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
