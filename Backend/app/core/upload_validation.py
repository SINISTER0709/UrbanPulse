import os
from fastapi import HTTPException, UploadFile, status
from app.config import settings

ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
ALLOWED_IMAGE_MIME_TYPES = {"image/jpeg", "image/jpg", "image/png", "image/webp"}
ALLOWED_VIDEO_EXTENSIONS = {".webm", ".mp4", ".mov", ".mkv"}
VIDEO_MIME_EXT_MAP = {
    "video/webm": ".webm",
    "video/mp4": ".mp4",
    "video/quicktime": ".mov",
    "video/x-matroska": ".mkv",
}
CHUNK_SIZE = 1024 * 1024  # 1 MB chunks for bounded memory check


def get_max_upload_bytes() -> int:
    return settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024


def get_video_mime_type(ext: str, content_type: str | None = None) -> str:
    clean_ct = (content_type or "").split(";")[0].strip().lower()
    if clean_ct.startswith("video/"):
        return clean_ct
    ext_map = {v: k for k, v in VIDEO_MIME_EXT_MAP.items()}
    return ext_map.get(ext.lower(), "video/webm")


def is_video_evidence(ev) -> bool:
    """Returns True if an ImageEvidence row stores a citizen-recorded video clip rather than an image."""
    data_source = (getattr(ev, "data_source", None) or "").lower()
    mime = (getattr(ev, "mime_type", None) or "").lower()
    path_or_name = getattr(ev, "file_path", None) or getattr(ev, "file_name", None) or ""
    ext = os.path.splitext(path_or_name)[1].lower()
    return data_source == "live_video_clip" or mime.startswith("video/") or ext in ALLOWED_VIDEO_EXTENSIONS


def split_evidence_urls(evidence_records) -> tuple[list[str], list[str]]:
    """Splits ImageEvidence rows into (photo_urls, video_urls) served from /uploads."""
    photos: list[str] = []
    videos: list[str] = []
    for ev in evidence_records or []:
        if not getattr(ev, "file_path", None):
            continue
        url = f"/uploads/{os.path.basename(ev.file_path)}"
        if is_video_evidence(ev):
            videos.append(url)
        else:
            photos.append(url)
    return photos, videos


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


async def read_and_validate_video(upload: UploadFile) -> tuple[bytes, str]:
    """
    Validates uploaded video clip extension, MIME type, and size (up to MAX_UPLOAD_SIZE_MB).
    Returns (raw_bytes, safe_extension).
    """
    filename = upload.filename or ""
    ext = os.path.splitext(filename)[1].lower()
    content_type = (upload.content_type or "").split(";")[0].strip().lower()

    if not ext and content_type in VIDEO_MIME_EXT_MAP:
        ext = VIDEO_MIME_EXT_MAP[content_type]

    if ext not in ALLOWED_VIDEO_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported video format '{ext or filename}'. Allowed video types: WEBM, MP4, MOV, MKV.",
        )

    if content_type and not content_type.startswith("video/") and content_type != "application/octet-stream":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported content type '{content_type}' for '{filename}'. Only video files are allowed.",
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
                else status.HTTP_413_REQUEST_ENTITY_LARGE
                if hasattr(status, "HTTP_413_REQUEST_ENTITY_LARGE")
                else status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"Video '{filename}' exceeds the maximum allowed size of {settings.MAX_UPLOAD_SIZE_MB} MB.",
            )
        chunks.append(chunk)

    raw = b"".join(chunks)
    if not raw:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded video file is empty.",
        )
    return raw, ext
