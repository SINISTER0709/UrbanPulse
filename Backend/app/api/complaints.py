import os
import uuid
import logging
from typing import Annotated, Optional, List
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Response, status, UploadFile, File, Form, BackgroundTasks, Query
from sqlalchemy.orm import Session
from sqlalchemy import desc, or_
from geoalchemy2.elements import WKTElement

from app.config import settings
from app.core.upload_validation import (
    get_video_mime_type,
    read_and_validate_image,
    read_and_validate_video,
    split_evidence_urls,
)
from app.services.image_gates import compute_dhash_from_bytes, find_near_duplicate_hash
from app.api.deps import get_db, get_current_user
from app.models.user import User
from app.models.report import Report, generate_report_id
from app.models.evidence import ImageEvidence
from app.models.ai import AIPrediction
from app.models.enums import ReportStatus, DataSource, UserRole, Day0Category
from app.schemas.report import (
    ComplaintCreateResponse,
    ReportDetailResponse,
    ComplaintListResponse,
    VideoComplaintResponse,
    format_utc_z,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/complaints", tags=["Complaints Ingestion"])


def run_background_pipeline(report_id: str, db: Session):
    """
    Asynchronous Stage E2 background worker.
    Runs Track A, B, F, and C pipeline with isolated error handling.
    Fault-tolerant guarantee: If anything fails here, the 201 Created ingestion is already complete.
    """
    from app.services.pipeline import orchestrate_report_pipeline
    try:
        orchestrate_report_pipeline(report_id, db)
    except Exception as exc:
        logger.error(f"[Pipeline Worker Error] Background processing failed for report {report_id}: {exc}")


@router.post("", response_model=ComplaintCreateResponse, status_code=status.HTTP_201_CREATED)
async def submit_complaint(
    description: Annotated[str, Form(..., description="Citizen detailed description of the municipal issue")],
    consent: Annotated[str, Form(..., description="Explicit citizen consent flag; must be true")],
    background_tasks: BackgroundTasks,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    lat: Annotated[float | None, Form(description="Latitude coordinate between -90 and 90")] = None,
    lng: Annotated[float | None, Form(description="Longitude coordinate between -180 and 180")] = None,
    latitude: Annotated[float | None, Form(description="Alias for lat")] = None,
    longitude: Annotated[float | None, Form(description="Alias for lng")] = None,
    address: Annotated[str | None, Form(description="Optional reverse-geocoded street address")] = None,
    presence_mode: Annotated[str | None, Form(description="Optional citizen location presence mode: 'present' or 'absent'")] = None,
    photo: Annotated[UploadFile | None, File(description="Optional photographic evidence")] = None,
    photos: Annotated[List[UploadFile] | None, File(description="Optional multiple photographic evidence")] = None,
):
    """
    Fault-Tolerant Citizen Complaint Ingestion Endpoint.

    Strict Requirements:
    1. Authorization: Bearer <jwt> with valid user account.
    2. Explicit consent=true enforcement: minimal personal data policy.
    3. Spatial indexing: Persisted as PostGIS Geometry(POINT, 4326) with GIST indexing.
    4. Immediate persistence: Status is set to 'received_pending_ai' and data_source to 'user_submitted'.
    5. Returns 201 Created immediately with report_id (rpt_...), status, created_at (UTC Z), data_source.
    """
    # Resolve coordinate parameters
    final_lat = lat if lat is not None else latitude
    final_lng = lng if lng is not None else longitude
    if final_lat is None or final_lng is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Coordinates required: provide either (lat, lng) or (latitude, longitude)."
        )

    # 1. Enforce explicit citizen consent
    consent_normalized = str(consent).strip().lower()
    if consent_normalized not in ("true", "1", "yes"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Consent is required to submit a complaint. Please provide consent=true."
        )

    # 2. Validate input coordinates
    if not (-90.0 <= final_lat <= 90.0):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid latitude {final_lat}. Must be between -90.0 and 90.0 degrees."
        )
    if not (-180.0 <= final_lng <= 180.0):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid longitude {final_lng}. Must be between -180.0 and 180.0 degrees."
        )

    # 3. Validate description
    clean_description = description.strip()
    if not clean_description:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Complaint description cannot be empty."
        )

    # 4. Validate uploaded images BEFORE persisting report (up to MAX_UPLOAD_SIZE_MB = 30 MB each)
    all_uploads: List[UploadFile] = []
    if photo and photo.filename:
        all_uploads.append(photo)
    if photos:
        seen_names = {p.filename for p in all_uploads}
        for p in photos:
            if p and p.filename and p not in all_uploads and p.filename not in seen_names:
                all_uploads.append(p)
                seen_names.add(p.filename)

    validated_files: List[tuple[UploadFile, bytes]] = []
    for up_photo in all_uploads[:5]:
        contents = await read_and_validate_image(up_photo)
        if contents:
            validated_files.append((up_photo, contents))

    if presence_mode and presence_mode.strip().lower() == "present" and len(validated_files) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="At least one captured camera photo is required when reporting from the live incident location."
        )

    normalized_presence = "present" if (presence_mode and presence_mode.strip().lower() == "present") else "absent"

    # 5. Initialize report record with Day-0 locked defaults and 'rpt_' ID
    report_id = generate_report_id()
    # PostGIS WKT format: POINT(longitude latitude)
    point_geom = WKTElement(f"POINT({final_lng} {final_lat})", srid=4326)
    utc_now = datetime.now(timezone.utc)

    new_report = Report(
        id=report_id,
        user_id=current_user.id,
        description=clean_description,
        category=None,  # Pending AI triage
        status=ReportStatus.received_pending_ai.value,
        data_source=DataSource.user_submitted.value,
        consent=True,
        presence_mode=normalized_presence,
        address=address,
        location=point_geom,
        latitude=final_lat,
        longitude=final_lng,
        created_at=utc_now,
        updated_at=utc_now,
    )

    db.add(new_report)

    existing_hashes = {
        row[0]
        for row in db.query(ImageEvidence.image_hash)
        .filter(ImageEvidence.image_hash.isnot(None))
        .all()
        if row[0]
    }
    batch_hashes: set[str] = set()

    # 6. Persist validated photo evidence (compute perceptual dHash; flag duplicates on manual upload)
    for up_photo, contents in validated_files:
        try:
            file_ext = os.path.splitext(up_photo.filename or "")[1].lower() or ".jpg"
            safe_filename = f"{report_id}_{uuid.uuid4().hex[:8]}{file_ext}"
            file_destination = os.path.join(settings.UPLOAD_DIR, safe_filename)

            with open(file_destination, "wb") as f:
                f.write(contents)

            img_hash = compute_dhash_from_bytes(contents)
            ver_status = "pending"
            if normalized_presence != "present" and img_hash:
                if find_near_duplicate_hash(img_hash, existing_hashes | batch_hashes, max_distance=5):
                    ver_status = "duplicate_photo_reused"
                    logger.warning(
                        f"[Complaints] Duplicate manual photo hash detected for report {report_id}: {img_hash}"
                    )
            if img_hash:
                batch_hashes.add(img_hash)

            evidence = ImageEvidence(
                report_id=report_id,
                file_path=file_destination,
                file_name=up_photo.filename,
                mime_type=up_photo.content_type,
                file_size_bytes=len(contents),
                image_hash=img_hash,
                verification_status=ver_status,
                data_source="user_upload" if normalized_presence != "present" else "live_camera"
            )
            db.add(evidence)
        except Exception as upload_err:
            logger.warning(f"Failed to write photographic evidence for report {report_id}: {upload_err}")
            # Non-blocking on disk error: continue persisting the report itself

    # 6. Commit to database immediately
    db.commit()
    db.refresh(new_report)

    # 7. Asynchronous pipeline trigger (Stage E2)
    background_tasks.add_task(run_background_pipeline, report_id, db)

    # 8. Return 201 Created response
    return ComplaintCreateResponse(
        report_id=new_report.id,
        status=new_report.status,
        created_at=format_utc_z(new_report.created_at),
        data_source=new_report.data_source,
    )


@router.post("/video", response_model=VideoComplaintResponse, status_code=status.HTTP_201_CREATED)
async def submit_video_complaint(
    response: Response,
    video: Annotated[UploadFile, File(..., description="10-second live recorded civic complaint video clip")],
    consent: Annotated[str, Form(..., description="Explicit citizen consent flag; must be true")],
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    lat: Annotated[float | None, Form(description="Latitude coordinate between -90 and 90")] = None,
    lng: Annotated[float | None, Form(description="Longitude coordinate between -180 and 180")] = None,
    latitude: Annotated[float | None, Form(description="Alias for lat")] = None,
    longitude: Annotated[float | None, Form(description="Alias for lng")] = None,
    address: Annotated[str | None, Form(description="Optional reverse-geocoded street address")] = None,
):
    """
    10-Second Live Video Complaint Endpoint (No Manual Typing):
    1. Validates JWT, coordinates, consent=true, and uploaded video clip.
    2. Extracts 6 sharp/diverse frames via ported frame extractor.
    3. Evaluates all 6 frames with Gemini structured multimodal analysis.
    4. If category == 'other', returns 'rerecord_required' without saving a DB record.
    5. Otherwise persists Report, keyframe ImageEvidence, AIPrediction, and triggers Track F.
    """
    final_lat = lat if lat is not None else latitude
    final_lng = lng if lng is not None else longitude
    if final_lat is None or final_lng is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Coordinates required: provide either (lat, lng) or (latitude, longitude).",
        )
    if not (-90.0 <= final_lat <= 90.0):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid latitude {final_lat}. Must be between -90.0 and 90.0 degrees.",
        )
    if not (-180.0 <= final_lng <= 180.0):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid longitude {final_lng}. Must be between -180.0 and 180.0 degrees.",
        )

    if str(consent).strip().lower() not in ("true", "1", "yes"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Consent is required to submit a complaint. Please provide consent=true.",
        )

    raw_video_bytes, video_ext = await read_and_validate_video(video)

    from app.services.frame_extractor import extract_frames_from_video_bytes
    from app.services.gemini_video import analyze_video_frames_with_gemini
    from app.services.pipeline import orchestrate_video_complaint_pipeline

    try:
        extraction = extract_frames_from_video_bytes(
            video_bytes=raw_video_bytes,
            suffix=video_ext,
            target_frames=6,
            max_duration_sec=10.0,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    frames = extraction.get("frames") or []
    if not frames:
        response.status_code = status.HTTP_200_OK
        return VideoComplaintResponse(
            status="rerecord_required",
            category=Day0Category.other.value,
            frames_analyzed=0,
            message="Could not extract clear frames from your video (too dark or unreadable). Please re-record a clear 10-second video of the issue.",
        )

    try:
        analysis = analyze_video_frames_with_gemini(frames)
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Video vision analysis service unavailable: {exc}",
        )
    except Exception as exc:
        logger.warning(f"[Video Complaints] Gemini multimodal analysis failed: {exc}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Video AI analysis could not be completed right now. Please try again.",
        )

    cat_val = analysis.get("category", Day0Category.other.value)
    if cat_val == Day0Category.other.value:
        response.status_code = status.HTTP_200_OK
        return VideoComplaintResponse(
            status="rerecord_required",
            category=Day0Category.other.value,
            severity=analysis.get("severity"),
            generated_description=analysis.get("generated_description"),
            reasoning=analysis.get("reasoning"),
            confidence=analysis.get("confidence"),
            model_name=analysis.get("model_name"),
            frames_analyzed=len(frames),
            message="No supported civic infrastructure issue was clearly detected. Please re-record the 10-second video focusing directly on the problem.",
        )

    # Valid core category: persist report + keyframe evidence + Gemini AIPrediction + Track F
    category_enum = Day0Category(cat_val)
    severity = analysis.get("severity") or "Medium"
    gen_desc = (analysis.get("generated_description") or "").strip() or f"{cat_val.replace('_', ' ').title()} reported via 10s video."

    report_id = generate_report_id()
    point_geom = WKTElement(f"POINT({final_lng} {final_lat})", srid=4326)
    utc_now = datetime.now(timezone.utc)

    new_report = Report(
        id=report_id,
        user_id=current_user.id,
        description=gen_desc,
        category=category_enum,
        status=ReportStatus.received_pending_ai.value,
        data_source=DataSource.user_submitted.value,
        consent=True,
        presence_mode="present",
        address=address,
        location=point_geom,
        latitude=final_lat,
        longitude=final_lng,
        created_at=utc_now,
        updated_at=utc_now,
    )
    db.add(new_report)

    os.makedirs(settings.UPLOAD_DIR, exist_ok=True)

    rep_jpeg = extraction.get("representative_jpeg_bytes")
    if rep_jpeg:
        try:
            keyframe_name = f"{report_id}_{uuid.uuid4().hex[:8]}_keyframe.jpg"
            keyframe_path = os.path.join(settings.UPLOAD_DIR, keyframe_name)
            with open(keyframe_path, "wb") as kf:
                kf.write(rep_jpeg)
            kf_hash = compute_dhash_from_bytes(rep_jpeg)
            db.add(ImageEvidence(
                report_id=report_id,
                file_path=keyframe_path,
                file_name=keyframe_name,
                mime_type="image/jpeg",
                file_size_bytes=len(rep_jpeg),
                image_hash=kf_hash,
                verification_status="Visual Match",
                data_source="live_video_keyframe",
            ))
        except Exception as ev_err:
            logger.warning(f"[Video Complaints] Failed saving keyframe for {report_id}: {ev_err}")

    saved_video_url = None
    try:
        video_name = f"{report_id}_{uuid.uuid4().hex[:8]}_video{video_ext}"
        video_path = os.path.join(settings.UPLOAD_DIR, video_name)
        with open(video_path, "wb") as vf:
            vf.write(raw_video_bytes)
        video_mime = get_video_mime_type(video_ext, video.content_type)
        db.add(ImageEvidence(
            report_id=report_id,
            file_path=video_path,
            file_name=video_name,
            mime_type=video_mime,
            file_size_bytes=len(raw_video_bytes),
            image_hash=None,
            verification_status="Visual Match",
            data_source="live_video_clip",
        ))
        saved_video_url = f"/uploads/{video_name}"
    except Exception as vid_err:
        logger.warning(f"[Video Complaints] Failed saving video clip for {report_id}: {vid_err}")

    sev_score_map = {"Low": 25.0, "Medium": 50.0, "High": 75.0, "Critical": 100.0}
    db.add(AIPrediction(
        report_id=report_id,
        predicted_category=cat_val,
        confidence=float(analysis.get("confidence", 0.9)),
        severity_score=sev_score_map.get(severity, 50.0),
        data_source="gemini_video_multimodal",
        model_version=str(analysis.get("model_name") or settings.GEMINI_MODEL)[:64],
        raw_response={
            "model_name": analysis.get("model_name"),
            "predicted_category": cat_val,
            "predicted_severity": severity,
            "confidence": analysis.get("confidence"),
            "generated_description": gen_desc,
            "reasoning": analysis.get("reasoning"),
            "frames_analyzed": len(frames),
            "video_meta": extraction.get("video_meta"),
        },
    ))

    db.commit()
    db.refresh(new_report)

    incident = orchestrate_video_complaint_pipeline(
        report_id=report_id,
        category=category_enum,
        severity=severity,
        generated_description=gen_desc,
        db=db,
    )
    db.refresh(new_report)

    response.status_code = status.HTTP_201_CREATED
    return VideoComplaintResponse(
        status=new_report.status,
        report_id=new_report.id,
        incident_id=incident.id if incident else new_report.incident_id,
        category=cat_val,
        severity=severity,
        generated_description=gen_desc,
        reasoning=analysis.get("reasoning"),
        confidence=analysis.get("confidence"),
        model_name=analysis.get("model_name"),
        frames_analyzed=len(frames),
        video_url=saved_video_url,
        message="10-second video complaint verified and registered.",
        data_source=new_report.data_source,
        created_at=format_utc_z(new_report.created_at),
    )


def serialize_report_detail(item: Report) -> ReportDetailResponse:
    eff_status = item.status
    eff_cat = item.category
    inc_st = None
    inc_id = None
    if item.incident:
        inc_id = item.incident.id
        inc_st = item.incident.status.value if hasattr(item.incident.status, "value") else str(item.incident.status)
        if inc_st in ["assigned", "in_progress", "resolved", "closed"]:
            eff_status = inc_st
        if item.incident.category:
            eff_cat = item.incident.category

    photo_urls, video_urls = split_evidence_urls(item.image_evidence)

    return ReportDetailResponse(
        id=item.id,
        description=item.description,
        category=eff_cat,
        status=eff_status,
        data_source=item.data_source,
        latitude=item.latitude,
        longitude=item.longitude,
        address=item.address,
        consent=item.consent,
        incident_id=inc_id,
        incident_status=inc_st,
        photos=photo_urls,
        videos=video_urls,
        created_at=format_utc_z(item.created_at),
        updated_at=format_utc_z(item.updated_at),
    )


@router.get("", response_model=ComplaintListResponse)
def list_complaints(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    status_filter: Optional[str] = Query(None, alias="status"),
    category: Optional[Day0Category] = Query(None),
    data_source: Optional[str] = Query(None),
    q: Optional[str] = Query(None, description="Search by report ID, description keywords, or address"),
):
    """
    List complaints with RBAC scoping:
    - Citizens: view only their own submitted complaints.
    - Admins & Department: view complaints across the city with multi-parameter filtering.
    """
    query = db.query(Report)

    user_role_str = str(current_user.role.value if hasattr(current_user.role, "value") else current_user.role)
    if user_role_str == UserRole.Citizen.value:
        query = query.filter(Report.user_id == current_user.id)

    if status_filter:
        query = query.filter(Report.status == status_filter)
    if category:
        query = query.filter(Report.category == category)
    if data_source:
        query = query.filter(Report.data_source == data_source)
    if q and q.strip():
        term = f"%{q.strip()}%"
        query = query.filter(
            or_(
                Report.id.ilike(term),
                Report.description.ilike(term),
                Report.address.ilike(term),
            )
        )

    total = query.count()
    items = query.order_by(desc(Report.created_at)).offset(skip).limit(limit).all()

    return ComplaintListResponse(
        total=total,
        items=[serialize_report_detail(item) for item in items]
    )


@router.get("/{report_id}", response_model=ReportDetailResponse)
def get_complaint(
    report_id: str,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)]
):
    """
    Fetches the details of an existing complaint report with RBAC verification.
    """
    report = db.query(Report).filter(Report.id == report_id).first()
    if not report:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Report with ID '{report_id}' not found."
        )

    user_role_str = str(current_user.role.value if hasattr(current_user.role, "value") else current_user.role)
    if user_role_str == UserRole.Citizen.value and report.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied. You can only view your own complaints."
        )

    return serialize_report_detail(report)
