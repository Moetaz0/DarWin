from pathlib import Path

from fastapi import HTTPException, UploadFile

from darwin_ml.settings import ALLOWED_CONTENT_TYPES, MAX_FILE_SIZE


async def read_image(upload: UploadFile) -> bytes:
    if upload.content_type not in ALLOWED_CONTENT_TYPES:
        raise HTTPException(
            status_code=415,
            detail="Upload a JPEG, PNG, or WebP image.",
        )

    contents = await upload.read(MAX_FILE_SIZE + 1)
    if not contents:
        raise HTTPException(status_code=400, detail="Empty image file.")
    if len(contents) > MAX_FILE_SIZE:
        raise HTTPException(status_code=413, detail="Image exceeds 10 MB.")
    return contents


def remove_file(path: Path) -> None:
    path.unlink(missing_ok=True)
