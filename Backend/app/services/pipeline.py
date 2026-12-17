"""
Stage E2: Pipeline Integration Service.
Orchestrates asynchronous execution for:
- Track A: Category classification & Department mapping
- Track B: Baseline ML severity estimation
- Track F: Spatial deduplication, incident clustering, and 5-factor priority scoring
- Track C (Optional): Photo visual verification
Includes isolated per-step error handling so failures never corrupt records.
"""
import os
import math
import logging
from datetime import datetime, timezone
from typing import Tuple, Dict, Any, Optional

from sqlalchemy.orm import Session
from sqlalchemy import desc

from app.models.report import Report
from app.models.incident import Incident, IncidentReport, generate_incident_id
from app.models.ai import AIPrediction
from app.models.evidence import ImageEvidence
from app.models.poi import POI
from app.models.audit import PriorityHistory, StatusHistory
from app.models.assignment import Assignment
from app.models.enums import Day0Category, IncidentStatus, IncidentPriority, ReportStatus
from app.core.shared_config import CATEGORY_DEPARTMENT_MAPPINGS, PRIORITY_WEIGHTS, LIVE_PRIORITY_WEIGHTS
from app.services.location_risk import compute_location_risk

logger = logging.getLogger("urbanpulse.pipeline")


def haversine_distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculates geodesic distance in meters between two lat/lng coordinates."""
    R = 6371000.0  # Earth radius in meters
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lon2 - lon1)

    a = (math.sin(delta_phi / 2.0) ** 2 +
         math.cos(phi1) * math.cos(phi2) * (math.sin(delta_lambda / 2.0) ** 2))
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return R * c


# ==============================================================================
# STEP 1: Track A - Category Classification & Department Mapping
# ==============================================================================
def step_classify_category_detailed(text: str) -> Tuple[Day0Category, str, float, str]:
    """
    Classifies complaint text into one of 6 locked Day-0 categories and maps department
    using Track A fine-tuned Ollama model (`urbanpulse-classifier`) with safe fallback.
    """
    from app.services.llm_client import classify_complaint_text
    try:
        res = classify_complaint_text(text)
        cat_key = res.get("category", "other")
        category = Day0Category(cat_key) if hasattr(Day0Category, cat_key) else Day0Category.other
        dept = res.get("department", CATEGORY_DEPARTMENT_MAPPINGS.get(category.value, "General Administration"))
        fallback_used = bool(res.get("fallback_used", False))
        model_used = str(res.get("model_used") or ("rule_heuristic_v1" if fallback_used else "urbanpulse-classifier"))
        confidence = 0.80 if fallback_used else 0.95
        return category, dept, confidence, model_used
    except Exception as e:
        logger.warning(f"[Pipeline] Track A category classification fallback on error: {e}")
        return Day0Category.other, "General Administration", 0.50, "rule_heuristic_v1"


def step_classify_category(text: str) -> Tuple[Day0Category, str, float]:
    """
    Backwards-compatible Track A wrapper returning (category, department, confidence).
    """
    category, dept, confidence, _ = step_classify_category_detailed(text)
    return category, dept, confidence


# ==============================================================================
# STEP 2: Track B - Baseline ML Severity Estimation
# ==============================================================================
def step_estimate_severity_detailed(text: str) -> Dict[str, Any]:
    """
    Estimates complaint severity using Track B v2 text-only model and returns full details
    including model_version and class_probabilities for audit logging in ai_predictions.
    """
    from app.services.ml_severity import estimate_severity_text
    try:
        res = estimate_severity_text(text)
        return {
            "severity": res.get("severity", "Medium"),
            "model_confidence": float(res.get("model_confidence", 0.85)),
            "class_probabilities": res.get("class_probabilities", {}),
            "model_version": str(res.get("model_version", "v2")),
        }
    except Exception as e:
        logger.warning(f"[Pipeline] Track B severity estimation fallback on error: {e}")
        return {
            "severity": "Medium",
            "model_confidence": 0.60,
            "class_probabilities": {},
            "model_version": "rule_fallback",
        }


def step_estimate_severity(text: str) -> Tuple[str, float]:
    """
    Estimates complaint severity using Track B TF-IDF + Scikit-learn trained model.
    """
    detailed = step_estimate_severity_detailed(text)
    return detailed["severity"], detailed["model_confidence"]



# ==============================================================================
# STEP 3: Track F - Geospatial Deduplication & Incident Clustering
# ==============================================================================
def step_find_or_create_incident(
    report: Report,
    category: Day0Category,
    severity: str,
    db: Session,
    radius_m: float = 100.0
) -> Tuple[Incident, bool, float]:
    """
    Matches report to an existing open incident within radius_m or creates a new incident.
    Returns: (Incident, is_new_incident, confidence_score)
    """
    candidate_incidents = (
        db.query(Incident)
        .filter(
            Incident.category == category,
            Incident.status.in_([IncidentStatus.open, IncidentStatus.investigating, IncidentStatus.in_progress])
        )
        .all()
    )

    best_match: Optional[Incident] = None
    min_dist = float("inf")

    for inc in candidate_incidents:
        dist = haversine_distance_m(report.latitude, report.longitude, inc.latitude, inc.longitude)
        if dist <= radius_m and dist < min_dist:
            min_dist = dist
            best_match = inc

    if best_match:
        if not best_match.address and report.address:
            best_match.address = report.address
        # Calculate similarity score based on proximity (100m -> 0.75, 0m -> 0.95)
        similarity = max(0.70, round(0.95 - (min_dist / radius_m) * 0.20, 2))
        return best_match, False, similarity

    # Create new incident record
    new_inc_id = generate_incident_id()
    new_incident = Incident(
        id=new_inc_id,
        title=f"{category.value.replace('_', ' ').title()} near ({report.latitude:.4f}, {report.longitude:.4f})",
        summary_text=report.description,
        category=category,
        status=IncidentStatus.open,
        severity=severity,
        priority=IncidentPriority.medium,
        priority_score=50.0,
        urgent_review_flag=False,
        address=report.address,
        latitude=report.latitude,
        longitude=report.longitude,
        location=report.location,
        data_source=report.data_source,
    )
    db.add(new_incident)
    db.flush()
    return new_incident, True, 1.0


# ==============================================================================
# STEP 4: Track F - Priority Scoring Engine (Standard 5-Factor vs Live 6-Factor)
# Standard: P = 0.40S + 0.20R + 0.15T + 0.15L + 0.10E
# Live (presence_mode='present'): P = 0.39S + 0.20R + 0.13T + 0.13L + 0.10E + 0.05I
# ==============================================================================
def step_compute_5factor_priority(
    severity: str,
    linked_report_count: int,
    created_at: datetime,
    lat: float,
    lng: float,
    db: Session,
    escalation_level: float = 0.0,
    presence_mode: str | None = None,
    image_verdict: str | None = None,
    category: Day0Category | None = None,
    location_text: str | None = None,
) -> Tuple[float, Dict[str, float], bool, IncidentPriority]:
    """
    Computes auditable priority score:
    - Standard / absent report: P = 0.40S + 0.20R + 0.15T + 0.15L + 0.10E
    - Live present report:      P = 0.39S + 0.20R + 0.13T + 0.13L + 0.10E + 0.05I
    Unifies L-factor calculation with location_risk.compute_location_risk (GeoJSON + DB POIs).
    """
    is_live = (presence_mode or "").strip().lower() == "present"
    w = LIVE_PRIORITY_WEIGHTS if is_live else PRIORITY_WEIGHTS

    # 1. Severity Factor (S) (0-100)
    severity_map = {"Critical": 100.0, "High": 75.0, "Medium": 50.0, "Low": 25.0}
    raw_s = severity_map.get(severity, 50.0)
    score_s = round(w["S"] * raw_s, 1)

    # 2. Repeat / Frequency Factor (R) (0-100)
    raw_r = 50.0 if linked_report_count <= 1 else min(100.0, 50.0 + (linked_report_count - 1) * 25.0)
    score_r = round(w["R"] * raw_r, 1)

    # 3. Time Decay Factor (T) (0-100)
    now = datetime.now(timezone.utc)
    c_time = created_at if created_at.tzinfo else created_at.replace(tzinfo=timezone.utc)
    hours_old = max(0.0, (now - c_time).total_seconds() / 3600.0)
    raw_t = min(100.0, hours_old * 2.0)
    score_t = round(w["T"] * raw_t, 1)

    # 4. Location Risk Factor (L) (0-100) unified across GeoJSON + DB POIs + landmarks
    db_pois = db.query(POI).all()
    extra_pois = [
        {
            "name": poi.name,
            "poi_type": poi.poi_type,
            "lat": poi.latitude,
            "lng": poi.longitude,
            "radius_m": poi.buffer_meters,
        }
        for poi in db_pois
    ]
    raw_l, _, _ = compute_location_risk(
        lat=lat,
        lng=lng,
        location_context=location_text,
        extra_pois=extra_pois,
    )
    score_l = round(w["L"] * raw_l, 1)

    # 5. Escalation History Factor (E) (0-100)
    raw_e = min(100.0, max(0.0, escalation_level))
    score_e = round(w["E"] * raw_e, 1)

    breakdown: Dict[str, float] = {
        "S": score_s,
        "R": score_r,
        "T": score_t,
        "L": score_l,
        "E": score_e,
    }

    # 6. Optional Live Image Verification Factor (I) (5% weight ONLY when presence_mode == 'present')
    if is_live:
        cat_val = category.value if hasattr(category, "value") else str(category or "")
        ver = image_verdict or "Not Provided"
        if ver == "Visual Match" or (cat_val == "other" and not ver.startswith("Flagged") and ver not in ("Not Provided", "Mismatch")):
            raw_i = 100.0
        elif ver == "Inconclusive":
            raw_i = 50.0
        else:
            raw_i = 0.0
        score_i = round(w["I"] * raw_i, 1)
        breakdown["I"] = score_i
        total_priority = round(score_s + score_r + score_t + score_l + score_e + score_i, 1)
    else:
        total_priority = round(score_s + score_r + score_t + score_l + score_e, 1)

    urgent_review = (severity == "Critical") or (total_priority >= 75.0)

    if total_priority >= 75.0 or severity == "Critical":
        priority_enum = IncidentPriority.critical
    elif total_priority >= 50.0:
        priority_enum = IncidentPriority.high
    elif total_priority >= 30.0:
        priority_enum = IncidentPriority.medium
    else:
        priority_enum = IncidentPriority.low

    return total_priority, breakdown, urgent_review, priority_enum


# ==============================================================================
# STEP 5: Track C - Photo Verification (Full Gates on Live Camera; dHash on Manual)
# ==============================================================================
def step_verify_photo_evidence(report: Report, category: Day0Category, db: Session) -> str:
    """
    Evaluates photographic evidence:
    - Scenario B (manual upload): preserves perceptual hashing duplicate check done at ingestion;
      skips YOLO/camera gate restrictions.
    - Scenario A (live camera present): runs multi-gate Track C verification.
    """
    from app.services.yolo_evidence import verify_image_evidence
    from app.core.upload_validation import is_video_evidence

    evidences = [
        ev
        for ev in db.query(ImageEvidence).filter(ImageEvidence.report_id == report.id).all()
        if not is_video_evidence(ev)
    ]
    if not evidences:
        return "Not Provided"

    if any(ev.verification_status == "duplicate_photo_reused" for ev in evidences):
        return "Flagged - Duplicate Photo"

    is_present = (getattr(report, "presence_mode", None) or "").strip().lower() == "present"
    if not is_present:
        for ev in evidences:
            if ev.verification_status == "pending":
                ev.verification_status = "Manual Upload (Hashed)"
        return "Manual Upload (Hashed)"

    primary_ev = evidences[0]
    try:
        raw_bytes = None
        if primary_ev.file_path and os.path.exists(primary_ev.file_path):
            with open(primary_ev.file_path, "rb") as f:
                raw_bytes = f.read()

        submitted_iso = report.created_at.isoformat() if report.created_at else None

        res = verify_image_evidence(
            raw_bytes,
            reported_category=category.value,
            submitted_at=submitted_iso,
            recent_hashes=None,
            run_gates=True,
            presence_mode="present",
            record_seen_hash=False,
            use_seen_hashes=False,
            check_duplicate_hash=False,
        )
        verdict = res.get("verdict", "Inconclusive")
        action = res.get("action", "Accept")
        reasons = res.get("reasons") or []

        if res.get("image_hash") and not primary_ev.image_hash:
            primary_ev.image_hash = res["image_hash"]

        if action == "Flag" and reasons:
            final_verdict = f"Flagged ({', '.join(reasons[:2])})"
        elif category == Day0Category.other and action != "Flag":
            final_verdict = "Accepted (Other)"
        else:
            final_verdict = verdict

        primary_ev.verification_status = final_verdict
        return final_verdict
    except Exception as e:
        logger.warning(f"[Pipeline] Track C verification fallback on error: {e}")
        primary_ev.verification_status = "Inconclusive"
        return "Inconclusive"


# ==============================================================================
# MASTER ORCHESTRATION PIPELINE (Stage E2)
# ==============================================================================
def orchestrate_report_pipeline(report_id: str, db: Session) -> Optional[Incident]:
    """
    Full Stage E2 pipeline execution for a newly persisted citizen report.
    Each step is isolated so failures do not interrupt subsequent tasks or corrupt state.
    """
    report = db.query(Report).filter(Report.id == report_id).first()
    if not report:
        logger.error(f"[Pipeline] Report {report_id} not found.")
        return None

    logger.info(f"[Pipeline] Starting Stage E2 orchestration for Report {report_id}...")
    report.status = ReportStatus.processing.value
    db.commit()

    # Step 1: Category & Department (Track A)
    try:
        category, department, cat_conf, cat_model_used = step_classify_category_detailed(report.description)
        report.category = category
        db.add(AIPrediction(
            report_id=report.id,
            predicted_category=category.value,
            confidence=cat_conf,
            model_version=cat_model_used,
            data_source="track_a_category" if cat_model_used != "rule_heuristic_v1" else "ai_inference"
        ))
    except Exception as e:
        logger.warning(f"[Pipeline Step 1 Error] Classification failed: {e}")
        category = Day0Category.other
        department = "General Administration"

    # Step 2: Severity Estimation (Track B v2 text-only inference + ai_predictions audit log)
    try:
        sev_res = step_estimate_severity_detailed(report.description)
        severity = sev_res["severity"]
        sev_conf = sev_res["model_confidence"]
        sev_map = {"Low": 25.0, "Medium": 50.0, "High": 75.0, "Critical": 100.0}
        db.add(AIPrediction(
            report_id=report.id,
            predicted_category=category.value,
            confidence=sev_conf,
            severity_score=sev_map.get(severity, 50.0),
            raw_response={
                "severity": severity,
                "class_probabilities": sev_res.get("class_probabilities", {}),
                "model_version": sev_res.get("model_version", "v2"),
            },
            model_version=sev_res.get("model_version", "v2"),
            data_source="track_b_severity",
        ))
    except Exception as e:
        logger.warning(f"[Pipeline Step 2 Error] Severity estimation failed: {e}")
        severity, sev_conf = "Medium", 0.50

    # Step 3: Incident Matching & Deduplication
    try:
        incident, is_new, match_conf = step_find_or_create_incident(report, category, severity, db)
        
        # Link report to incident
        report.incident_id = incident.id
        db.add(IncidentReport(
            incident_id=incident.id,
            report_id=report.id,
            confidence_score=match_conf,
            data_source="clustering_engine"
        ))
        db.flush()
    except Exception as e:
        logger.error(f"[Pipeline Step 3 Error] Incident clustering failed: {e}")
        db.rollback()
        return None

    # Step 4: Image Evidence Verification (runs before scoring so live presence_mode gets 5% weight)
    verdict = "Not Provided"
    try:
        verdict = step_verify_photo_evidence(report, category, db)
        incident.image_verdict = verdict
    except Exception as e:
        logger.warning(f"[Pipeline Step 4 Error] Image verification failed: {e}")

    # Step 5: Priority Scoring (5-factor standard vs 6-factor live-location with +5% image weight)
    try:
        linked_count = db.query(IncidentReport).filter(IncidentReport.incident_id == incident.id).count()
        location_text = f"{report.description or ''} {report.address or ''}".strip()
        score, breakdown, urgent, priority_tier = step_compute_5factor_priority(
            severity=severity,
            linked_report_count=linked_count,
            created_at=incident.created_at,
            lat=incident.latitude,
            lng=incident.longitude,
            db=db,
            presence_mode=getattr(report, "presence_mode", None),
            image_verdict=verdict,
            category=category,
            location_text=location_text,
        )

        incident.severity = severity
        incident.priority = priority_tier
        incident.priority_score = score
        incident.score_breakdown = breakdown
        incident.urgent_review_flag = urgent
    except Exception as e:
        logger.warning(f"[Pipeline Step 5 Error] Priority scoring failed: {e}")

    # Finalize: Create default department assignment & update report status
    try:
        existing_assign = db.query(Assignment).filter(Assignment.incident_id == incident.id).first()
        if not existing_assign:
            db.add(Assignment(
                incident_id=incident.id,
                department_name=department,
                status="assigned",
                notes=f"Auto-assigned to {department} based on category '{category.value}'."
            ))

        new_status = ReportStatus.triaged.value if is_new else ReportStatus.duplicate_pending_review.value
        report.status = new_status
        db.add(StatusHistory(
            report_id=report.id,
            incident_id=incident.id,
            old_status=ReportStatus.received_pending_ai.value,
            new_status=new_status,
            notes="Stage E2 asynchronous pipeline completed successfully."
        ))

        db.commit()
        db.refresh(incident)
        logger.info(f"[Pipeline] Successfully enriched Incident {incident.id} (Score: {incident.priority_score}, Tier: {incident.priority.value}).")
        return incident
    except Exception as e:
        logger.error(f"[Pipeline Finalize Error] Failed to commit enriched state: {e}")
        db.rollback()
        return incident


def orchestrate_video_complaint_pipeline(
    report_id: str,
    category: Day0Category,
    severity: str,
    generated_description: str,
    db: Session,
) -> Optional[Incident]:
    """
    Runs downstream Track F (PostGIS clustering + semantic duplicate check, 5/6-factor priority engine,
    urgent review flagging, and default department assignment) for Gemini-analyzed video complaints
    WITHOUT overwriting Gemini's visual category or severity via Track A/B.
    """
    report = db.query(Report).filter(Report.id == report_id).first()
    if not report:
        logger.error(f"[Video Pipeline] Report {report_id} not found.")
        return None

    department = CATEGORY_DEPARTMENT_MAPPINGS.get(category.value, "General Administration")
    report.category = category

    # Semantic dedup check on generated_description (Track F) alongside geospatial clustering
    incident, is_new, match_conf = step_find_or_create_incident(report, category, severity, db)
    if is_new and generated_description:
        try:
            from app.services.dedup_service import find_duplicate_candidates

            dedup_res = find_duplicate_candidates(
                text=generated_description,
                category=category.value,
                lat=report.latitude,
                lng=report.longitude,
                created_at=report.created_at,
                report_id=report.id,
                db=db,
            )
            auto_cand = next(
                (c for c in dedup_res.get("candidates", []) if c.get("incident_id") != incident.id and c.get("status") == "auto_linked"),
                None,
            )
            if auto_cand:
                existing_inc = db.query(Incident).filter(Incident.id == auto_cand["incident_id"]).first()
                if existing_inc:
                    db.delete(incident)
                    db.flush()
                    incident = existing_inc
                    is_new = False
                    match_conf = float(auto_cand.get("similarity", match_conf))
        except Exception as dedup_exc:
            logger.debug(f"[Video Pipeline] Semantic dedup skipped: {dedup_exc}")

    report.incident_id = incident.id
    db.add(IncidentReport(
        incident_id=incident.id,
        report_id=report.id,
        confidence_score=match_conf,
        data_source="clustering_engine",
    ))
    db.flush()

    incident.image_verdict = "Visual Match"

    linked_count = db.query(IncidentReport).filter(IncidentReport.incident_id == incident.id).count()
    location_text = f"{generated_description or ''} {report.address or ''}".strip()
    score, breakdown, urgent, priority_tier = step_compute_5factor_priority(
        severity=severity,
        linked_report_count=linked_count,
        created_at=incident.created_at,
        lat=incident.latitude,
        lng=incident.longitude,
        db=db,
        presence_mode="present",
        image_verdict="Visual Match",
        category=category,
        location_text=location_text,
    )

    incident.severity = severity
    incident.priority = priority_tier
    incident.priority_score = score
    incident.score_breakdown = breakdown
    incident.urgent_review_flag = urgent

    existing_assign = db.query(Assignment).filter(Assignment.incident_id == incident.id).first()
    if not existing_assign:
        db.add(Assignment(
            incident_id=incident.id,
            department_name=department,
            status="assigned",
            notes=f"Auto-routed from Gemini video analysis to {department} ({category.value}).",
        ))

    # Persist RAG SOP ActionBrief if not already generated for this incident
    try:
        from app.models.action_brief import ActionBrief
        from app.services.rag_service import DISCLAIMER, generate_action_brief, read_sop_excerpt
        from app.config import settings

        existing_brief = db.query(ActionBrief).filter(ActionBrief.incident_id == incident.id).first()
        if not existing_brief:
            if settings.AI_SERVICE_ENABLED and settings.ENVIRONMENT != "testing":
                brief_payload = generate_action_brief(
                    incident_id=incident.id,
                    category=category.value,
                    severity=severity,
                    location_context=location_text or "low_exposure",
                    summary_text=generated_description,
                )
                brief_text = brief_payload["brief"]
                brief_sources = brief_payload.get("sources")
                brief_disclaimer = brief_payload.get("disclaimer", DISCLAIMER)
            else:
                doc_name, excerpt, default_brief = read_sop_excerpt(category.value, severity)
                brief_text = default_brief
                brief_sources = [{"doc": doc_name, "excerpt": excerpt}]
                brief_disclaimer = DISCLAIMER
            db.add(ActionBrief(
                incident_id=incident.id,
                summary=brief_text,
                equipment_needed=brief_sources,
                safety_precautions=brief_disclaimer,
            ))
    except Exception as brief_exc:
        logger.debug(f"[Video Pipeline] ActionBrief generation skipped: {brief_exc}")

    new_status = ReportStatus.triaged.value if is_new else ReportStatus.duplicate_pending_review.value
    report.status = new_status
    db.add(StatusHistory(
        report_id=report.id,
        incident_id=incident.id,
        old_status=ReportStatus.received_pending_ai.value,
        new_status=new_status,
        notes="10s Video Gemini multimodal analysis + Track F priority pipeline completed.",
    ))

    db.commit()
    db.refresh(incident)
    return incident
