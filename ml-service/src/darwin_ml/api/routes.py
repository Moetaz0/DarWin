import uuid
from typing import Literal

from celery.result import AsyncResult
from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from darwin_ml.api.dependencies import read_image, remove_file
from darwin_ml.api.schemas import (
    AssistantChatRequest,
    AssistantChatResponse,
    RoomDescriptionResponse,
)
from darwin_ml.inference.duplicate_detection import (
    compare_fingerprints,
    fingerprint_image,
)
from darwin_ml.inference.assistant import (
    answer_darwin_question,
    generate_room_description,
)
from darwin_ml.inference.fake_detection import analyze_fake_image
from darwin_ml.inference.photo_coach import analyze_photo
from darwin_ml.settings import ALLOWED_CONTENT_TYPES, MAX_FILE_SIZE, UPLOAD_DIR
from darwin_ml.workers.celery_app import celery_app
from darwin_ml.workers.tasks import predict_photo


router = APIRouter()
duplicate_router = APIRouter(prefix="/duplicates", tags=["Duplicate Detection"])
assistant_router = APIRouter(prefix="/assistant", tags=["DarWin Assistant"])
PHOTO_CONTENT_TYPES = ALLOWED_CONTENT_TYPES | {"image/gif"}
ANALYZE_PHOTO_OPENAPI_EXTRA = {
    "requestBody": {
        "required": True,
        "content": {
            content_type: {"schema": {"type": "string", "format": "binary"}}
            for content_type in sorted(PHOTO_CONTENT_TYPES)
        },
    }
}


async def _read_raw_image(request: Request) -> bytes:
    content_type = request.headers.get("content-type", "").split(";", 1)[0].strip()
    if content_type not in PHOTO_CONTENT_TYPES:
        raise HTTPException(
            status_code=415,
            detail="Upload a JPEG, PNG, WebP, or GIF image.",
        )

    image_bytes = bytearray()
    async for chunk in request.stream():
        if len(image_bytes) + len(chunk) > MAX_FILE_SIZE:
            raise HTTPException(status_code=413, detail="Image exceeds 10 MB.")
        image_bytes.extend(chunk)
    if not image_bytes:
        raise HTTPException(status_code=400, detail="Empty image file.")
    return bytes(image_bytes)


@router.post("/analyze-photo", openapi_extra=ANALYZE_PHOTO_OPENAPI_EXTRA)
async def analyze_uploaded_photo(
    request: Request,
    include_grad_cam: bool = False,
):
    try:
        return await run_in_threadpool(
            analyze_photo,
            await _read_raw_image(request),
            include_grad_cam,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@assistant_router.post(
    "/chat",
    response_model=AssistantChatResponse,
)
async def assistant_chat(request: AssistantChatRequest):
    reply = await run_in_threadpool(
        answer_darwin_question,
        request.message,
        [message.model_dump() for message in request.history],
        [listing.model_dump() for listing in request.listings],
    )
    return {"reply": reply}


@assistant_router.post(
    "/describe-room",
    response_model=RoomDescriptionResponse,
    openapi_extra=ANALYZE_PHOTO_OPENAPI_EXTRA,
)
async def describe_room(
    request: Request,
    language: Literal["en", "fr", "ar"] = "en",
):
    image_bytes = await _read_raw_image(request)
    try:
        return await run_in_threadpool(
            generate_room_description,
            image_bytes,
            language,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/detect-fake")
async def detect_fake_image(file: UploadFile = File(...)):
    contents = await read_image(file)
    try:
        result = analyze_fake_image(contents)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"status": "completed", "filename": file.filename, **result}


@router.get("/health")
def health():
    redis_ok = False
    worker_ok = False
    try:
        with celery_app.connection_for_read() as connection:
            connection.ensure_connection(max_retries=1)
        redis_ok = True
    except Exception:
        pass

    if redis_ok:
        try:
            worker_ok = bool(celery_app.control.inspect(timeout=1).ping())
        except Exception:
            worker_ok = False

    healthy = redis_ok and worker_ok
    return JSONResponse(
        status_code=200 if healthy else 503,
        content={
            "status": "healthy" if healthy else "degraded",
            "service": "darwin-ai",
            "redis": "connected" if redis_ok else "unavailable",
            "celery_worker": "available" if worker_ok else "unavailable",
        },
    )


@router.post("/predict", status_code=202)
async def predict(file: UploadFile = File(...)):
    contents = await read_image(file)
    image_path = UPLOAD_DIR / f"{uuid.uuid4().hex}.upload"
    try:
        image_path.write_bytes(contents)
        task = predict_photo.delay(str(image_path))
    except Exception as exc:
        remove_file(image_path)
        raise HTTPException(
            status_code=503,
            detail="Unable to queue prediction. Check Redis and Celery.",
        ) from exc

    return {
        "task_id": task.id,
        "status": "queued",
        "status_url": f"/tasks/{task.id}",
        "message": "Photo accepted for background analysis.",
    }


@router.get("/tasks/{task_id}")
def get_task_status(task_id: str):
    if not task_id or len(task_id) > 100:
        raise HTTPException(status_code=400, detail="Invalid task ID.")

    task = AsyncResult(task_id, app=celery_app)
    if task.state == "SUCCESS":
        return {
            "task_id": task_id,
            "status": "completed",
            "result": task.result,
        }
    if task.state == "FAILURE":
        error = str(task.info) if task.info else "Worker task failed."
        return JSONResponse(
            status_code=200,
            content={
                "task_id": task_id,
                "status": "failed",
                "error": error,
            },
        )
    if task.state == "PROGRESS":
        progress = task.info if isinstance(task.info, dict) else {}
        return {
            "task_id": task_id,
            "status": "processing",
            "progress": progress,
            "result": None,
        }
    return {"task_id": task_id, "status": task.state.lower(), "result": None}


@duplicate_router.post("/compare")
async def compare_images(
    file: UploadFile = File(...),
    candidate: UploadFile = File(...),
):
    uploaded_bytes = await read_image(file)
    candidate_bytes = await read_image(candidate)
    try:
        comparison = compare_fingerprints(
            await run_in_threadpool(fingerprint_image, uploaded_bytes),
            await run_in_threadpool(fingerprint_image, candidate_bytes),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return {
        "status": "completed",
        "uploaded_filename": file.filename,
        "candidate_filename": candidate.filename,
        **comparison,
        "note": (
            "A visual match is a warning signal, not proof of fraud. "
            "Embedding similarity can match resized or cropped copies, but "
            "similar-looking images may also be flagged. Review matches manually."
        ),
    }
