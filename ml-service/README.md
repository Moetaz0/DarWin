# DarWin ML service

## Layout

- `src/darwin_ml/api/` - FastAPI application and HTTP routes.
- `src/darwin_ml/inference/` - room classification, fake-image screening, and duplicate detection.
- `src/darwin_ml/workers/` - Celery application and background tasks.
- `src/darwin_ml/settings.py` - shared runtime paths and configuration.
- `scripts/dataset/` - dataset validation, manifest generation, and duplicate checks.
- `scripts/training/` - model training and fine-tuning entry points.
- `scripts/evaluation/` - validation, test, and real-world evaluation entry points.
- `tests/` - unit and integration tests.
- `dataset/` - source images and generated split manifest.
- `models/` - trained model checkpoints and evaluation reports.
- `tmp_uploads/` - temporary files consumed by Celery prediction jobs.

## Common commands

Run these commands from `ml-service/`:

```powershell
python scripts/dataset/check_dataset.py
python scripts/dataset/prepare_dataset.py
python scripts/training/train_with_tayara.py
python scripts/evaluation/evaluate_real_world.py
```

The API starts with:

```powershell
python -m pip install -e .
python -m uvicorn darwin_ml.api.main:app --host 0.0.0.0 --port 8001
```

The Buildings API sends each uploaded listing photo to `POST /analyze-photo`
as raw image bytes. The endpoint returns its predicted room category, model
confidence, brightness, quality score, quality warnings, and a normalized
MobileNet embedding used for visual similarity search. Set
`DARWIN_ML_SERVICE_URL` in the backend environment if the ML API is not at
`http://127.0.0.1:8001`.

Request `/analyze-photo?include_grad_cam=true` to include a Grad-CAM PNG data
URL for the predicted room category. The heatmap overlays the model's 224x224
center-cropped input; it is an explanation of the model activation, not proof
that a highlighted object caused the classification. The fake-image detector
uses a Vision Transformer, so Grad-CAM is not appropriate for that model;
attention rollout would be a separate explainability feature.
In `/docs`, choose a JPEG, PNG, WebP, or GIF file for the raw image request
body; this endpoint does not accept a multipart form upload.

Visual search returns the 12 nearest homes by photo embedding. Its similarity
score is a cosine-ranking value, not a calibrated probability.

## Local DarWin assistant

The assistant uses local Transformers models: Qwen2.5-0.5B-Instruct for
multilingual chat and polishing room descriptions, and BLIP image captioning
for visual details. Model weights are downloaded from Hugging Face on first
use; chat and photo inference then run on this machine, with no hosted
inference API. Override the defaults with `DARWIN_ASSISTANT_MODEL` and
`DARWIN_ROOM_CAPTION_MODEL`. CPU inference may take a while, especially on the
first request.

The ML API provides `POST /assistant/chat` and
`POST /assistant/describe-room?language=en|fr|ar`. The Vue page at `/assistant`
requires login and uses the Django endpoints `/api/assistant/chat/` and
`/api/assistant/describe-room/`. Chat receives a small keyword-matched set of
current listing records. Listings do not store price or availability, so the
assistant is instructed not to invent those details. Room descriptions are
editable drafts and are never saved automatically.

The Buildings API stores embeddings in PostgreSQL with pgvector. Install
pgvector 0.5 or later on the PostgreSQL server and allow the database role to
create the extension. Then run these commands from `backend/` to add vector
storage and index existing listing photos:

```powershell
python manage.py migrate
python manage.py index_photo_embeddings
```

Keep the ML API running while the backfill command processes stored photos.

For a CUDA-enabled prediction worker, use Docker on a host with the NVIDIA
Container Toolkit installed:

```powershell
docker compose -f ..\docker-compose.yml --profile gpu up --build ml-worker
```

The worker mounts `tmp_uploads/` so it can consume prediction jobs queued by
an API running on the host. Verify GPU visibility with:

```powershell
docker compose -f ..\docker-compose.yml --profile gpu run --rm ml-worker nvidia-smi
```

Submit an image for room classification:

```powershell
curl.exe -X POST http://127.0.0.1:8001/predict -F "file=@room.jpg"
```

Poll the returned `/tasks/{task_id}` URL for the prediction result.

`create_tayara_review_set.py` requires the Tesseract OCR executable on `PATH`.
It creates a manually reviewed candidate set under
`dataset/candidates/tayara/`, allows Tayara watermarks, records OCR output,
and writes `dataset/tayara_review_manifest.csv`. Do not copy candidates into
`dataset/raw/` until `review_status` is changed from `pending` to `approved`.

`train_with_tayara.py` trains with `places365` and the labelled images currently
under `dataset/raw/tayara/`. The `collected` images remain reserved for
real-world evaluation.
