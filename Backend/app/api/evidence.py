from typing import Annotated, Any, Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.core.upload_validation import read_and_validate_image
from app.models.evidence import ImageEvidence
from app.services.yolo_evidence import verify_image_evidence

router = APIRouter(prefix="/evidence", tags=["Track C - Image Verification"])


class DetectionItem(BaseModel):
    label: str
    confidence: float
    bbox: Optional[list[float]] = None


class EvidenceAnalyzeResponse(BaseModel):
    action: str = "Accept"
    verdict: str
    detections: list[DetectionItem]
    reasons: list[str] = []
    scoring_weight: float = 0.0
    detected_category: Optional[str] = None
    image_hash: Optional[str] = None
    gates: Optional[dict[str, Any]] = None


@router.post("/analyze", response_model=EvidenceAnalyzeResponse)
async def analyze_evidence(
    reported_category: Annotated[str, Form(description="Category key against which to verify image")],
    db: Annotated[Session, Depends(get_db)],
    submitted_at: Annotated[Optional[str], Form(description="Optional ISO UTC timestamp for EXIF freshness check")] = None,
    presence_mode: Annotated[Optional[str], Form(description="Optional citizen presence mode: 'present' or 'absent'")] = None,
    image: Annotated[Optional[UploadFile], File(description="Optional image to verify")] = None,
    strict: Annotated[bool, Form(description="Fail with HTTP 503 if YOLO detection fails")] = False,
) -> EvidenceAnalyzeResponse:
    """
    Track C (Updated Multi-Gate Verification):
    Runs authenticity, quality, YOLO detection, min-size visibility, category match,
    and integrity/hashing checks on submitted image evidence.
    """
    raw_bytes = None
    if image is not None and image.filename:
        raw_bytes = await read_and_validate_image(image)
        if not raw_bytes:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded image file is empty.",
            )

    is_live_camera = (presence_mode or "").strip().lower() == "present"
    persisted_hashes = None
    if not is_live_camera:
        persisted_hashes = {
            row[0]
            for row in db.query(ImageEvidence.image_hash)
            .filter(ImageEvidence.image_hash.isnot(None))
            .all()
            if row[0]
        }

    try:
        res = verify_image_evidence(
            raw_bytes,
            reported_category=reported_category,
            raise_on_error=strict,
            submitted_at=submitted_at,
            recent_hashes=persisted_hashes,
            run_gates=True,
            presence_mode=presence_mode,
            record_seen_hash=not is_live_camera,
            use_seen_hashes=not is_live_camera,
            check_duplicate_hash=not is_live_camera,
        )
    except ValueError as ve:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(ve))
    except RuntimeError as re_err:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(re_err))

    return EvidenceAnalyzeResponse(
        action=res.get("action", "Accept"),
        verdict=res["verdict"],
        detections=res.get("detections", []),
        reasons=res.get("reasons", []),
        scoring_weight=res.get("scoring_weight", 0.0),
        detected_category=res.get("detected_category"),
        image_hash=res.get("image_hash"),
        gates=res.get("gates"),
    )
