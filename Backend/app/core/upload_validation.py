import os
from fastapi import HTTPException, UploadFile, status
from app.config import settings

ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
ALLOWED_IMAGE_MIME_TYPES = {"image/jpeg", "image/jpg", "image/png", "image/webp"}
CHUNK_SIZE = 1024 * 1024  # 1 MB chunks for bounded memory check


def get_max_upload_bytes() -> int:
    return settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024


async def read_and_validate_image(upload: UploadFile) -> bytes:
    """
    Validates file extension, MIME type, and size limit (up to MAX_UPLOAD_SIZE_MB).
    Reads stream in chunks to reject oversized files early with HTTP 413.
    """
    filename = upload.filename or ""
    ext = os.path.splitext(filename)[1].lower()
    content_type = (upload.content_type or "").split(";")[0].strip().lower()

    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file format '{ext or filename}'. Allowed image types: JPG, JPEG, PNG, WEBP.",
        )

    if content_type and content_type not in ALLOWED_IMAGE_MIME_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported content type '{content_type}' for '{filename}'. Only image files are allowed.",
        )

    max_bytes = get_max_upload_bytes()
    total = 0
    chunks: list[bytes] = []

    while True:
        chunk = await upload.read(CHUNK_SIZE)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE
                if hasattr(status, "HTTP_413_CONTENT_TOO_LARGE")
                else status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"Image '{filename}' exceeds the maximum allowed size of {settings.MAX_UPLOAD_SIZE_MB} MB.",
            )
        chunks.append(chunk)

    return b"".join(chunks)
