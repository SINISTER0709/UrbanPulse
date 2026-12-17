import os
import logging
from typing import Annotated, List, Optional
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified
from sqlalchemy import desc, or_

from app.api.deps import get_db, get_current_user, require_admin, require_role
from app.services.priority_engine import DAYS_TIERS, _lookup_tier
from app.services.location_risk import haversine_meters
from app.models.user import User
from app.models.incident import Incident, IncidentReport, generate_incident_id
from app.models.report import Report
from app.models.evidence import ImageEvidence
from app.models.review import AdminReview
from app.models.audit import PriorityHistory, StatusHistory
from app.models.assignment import Assignment
from app.models.action_brief import ActionBrief
from app.models.enums import UserRole, IncidentStatus, IncidentPriority, Day0Category, ReportStatus
from app.schemas.incident import (
    IncidentResponse,
    IncidentDetailResponse,
    LocationCoords,
    AdminOverrideRequest,
    DuplicateDecisionRequest,
    StatusTransitionRequest,
    AssignmentRequest,
    AdminNoteRequest,
    AssignmentResponse,
    AdminReviewResponse,
)
from app.schemas.report import format_utc_z, ReportDetailResponse
from app.core.shared_config import PRIORITY_WEIGHTS, LIVE_PRIORITY_WEIGHTS, CATEGORY_DEPARTMENT_MAPPINGS
from app.core.upload_validation import split_evidence_urls

logger = logging.getLogger("urbanpulse.api.incidents")

router = APIRouter(prefix="/incidents", tags=["Incidents & Admin Override"])


def refresh_dynamic_time_factors(db: Session, incidents: List[Incident]) -> None:
    """
    Recalculates ONLY the Time Open (T) factor and composite priority_score
    on active (non-resolved, non-closed) incidents whenever the admin views/refreshes.
    Leaves S, R, L, and E factors unchanged.
    """
    now = datetime.now(timezone.utc)
    changed = False

    for inc in incidents:
        status_val = inc.status.value if hasattr(inc.status, "value") else str(inc.status)
        if status_val in (IncidentStatus.resolved.value, IncidentStatus.closed.value):
            continue
        if not inc.created_at:
            continue

        c_time = inc.created_at if inc.created_at.tzinfo else inc.created_at.replace(tzinfo=timezone.utc)
        unresolved_days = max(0.0, (now - c_time).total_seconds() / 86400.0)
        raw_t = _lookup_tier(unresolved_days, DAYS_TIERS)

        breakdown = dict(inc.score_breakdown or {"S": 0.0, "R": 0.0, "T": 0.0, "L": 0.0, "E": 0.0})
        t_weight = LIVE_PRIORITY_WEIGHTS["T"] if "I" in breakdown else PRIORITY_WEIGHTS["T"]
        new_t = round(t_weight * raw_t, 1)
        old_t = float(breakdown.get("T", 0.0))

        # Recalculate composite priority score keeping S, R, L, E intact
        breakdown["T"] = new_t
        new_score = round(sum(float(v) for v in breakdown.values()), 1)

        if abs(new_t - old_t) > 1e-6 or abs(new_score - float(inc.priority_score or 0.0)) > 1e-6:
            inc.score_breakdown = breakdown
            inc.priority_score = new_score
            flag_modified(inc, "score_breakdown")

            sev_val = inc.severity or "Medium"
            if sev_val == "Critical" or new_score >= 75.0:
                inc.priority = IncidentPriority.critical
            elif new_score >= 50.0:
                inc.priority = IncidentPriority.high
            elif new_score >= 30.0:
                inc.priority = IncidentPriority.medium
            else:
                inc.priority = IncidentPriority.low

            changed = True

    if changed:
        db.commit()


def _recalculate_incident_volume(inc: Incident, db: Session) -> None:
    """Recomputes Report Volume (R) & composite priority_score after linking or splitting reports."""
    linked_count = max(1, db.query(IncidentReport).filter(IncidentReport.incident_id == inc.id).count())
    raw_r = 50.0 if linked_count <= 1 else min(100.0, 50.0 + (linked_count - 1) * 25.0)
    new_r = round(PRIORITY_WEIGHTS["R"] * raw_r, 1)

    breakdown = dict(inc.score_breakdown or {"S": 20.0, "R": new_r, "T": 0.0, "L": 0.0, "E": 0.0})
    breakdown["R"] = new_r
    new_score = round(sum(float(v) for v in breakdown.values()), 1)

    inc.score_breakdown = breakdown
    inc.priority_score = new_score
    flag_modified(inc, "score_breakdown")

    sev_val = inc.severity or "Medium"
    if sev_val == "Critical" or new_score >= 75.0:
        inc.priority = IncidentPriority.critical
        if inc.status in [IncidentStatus.open, IncidentStatus.triaged]:
            inc.urgent_review_flag = True
    elif new_score >= 50.0:
        inc.priority = IncidentPriority.high
    elif new_score >= 30.0:
        inc.priority = IncidentPriority.medium
    else:
        inc.priority = IncidentPriority.low


def serialize_incident_response(inc: Incident, db: Session) -> IncidentResponse:
    report_count = db.query(IncidentReport).filter(IncidentReport.incident_id == inc.id).count()
    loc = LocationCoords(latitude=inc.latitude, longitude=inc.longitude) if inc.latitude is not None and inc.longitude is not None else None

    asgns = [
        AssignmentResponse(
            id=a.id,
            department_name=a.department_name,
            assigned_user_id=a.assigned_user_id,
            status=a.status,
            notes=a.notes,
            assigned_at=format_utc_z(a.assigned_at),
        )
        for a in inc.assignments
    ] if inc.assignments else []

    revs = [
        AdminReviewResponse(
            id=rev.id,
            decision=rev.decision,
            notes=rev.notes,
            reviewer_user_id=rev.reviewer_user_id,
            reviewed_at=format_utc_z(rev.reviewed_at),
        )
        for rev in sorted(inc.admin_reviews, key=lambda x: x.reviewed_at or datetime.min)
    ] if inc.admin_reviews else []

    report_links = db.query(IncidentReport).filter(IncidentReport.incident_id == inc.id).all()
    rep_ids = [rl.report_id for rl in report_links]
    reports_data = (
        db.query(Report)
        .filter(Report.id.in_(rep_ids))
        .order_by(Report.created_at.asc(), Report.id.asc())
        .all()
        if rep_ids
        else []
    )
    r_list = [
        ReportDetailResponse(
            id=r.id,
            description=r.description,
            category=r.category,
            status=r.status,
            data_source=r.data_source,
            latitude=r.latitude,
            longitude=r.longitude,
            address=r.address,
            consent=r.consent,
            created_at=format_utc_z(r.created_at),
            updated_at=format_utc_z(r.updated_at),
        )
        for r in reports_data
    ]

    evidence_records = db.query(ImageEvidence).filter(ImageEvidence.report_id.in_(rep_ids)).all() if rep_ids else []
    photo_urls, video_urls = split_evidence_urls(evidence_records)

    resolved_address = inc.address
    if not resolved_address and reports_data and reports_data[0].address:
        resolved_address = reports_data[0].address

    return IncidentResponse(
        id=inc.id,
        title=inc.title,
        summary_text=inc.summary_text,
        category=inc.category,
        status=inc.status,
        priority=inc.priority,
        severity=inc.severity,
        priority_score=inc.priority_score,
        score_breakdown=inc.score_breakdown or {},
        urgent_review_flag=inc.urgent_review_flag,
        image_verdict=inc.image_verdict,
        data_source=inc.data_source,
        latitude=inc.latitude,
        longitude=inc.longitude,
        location=loc,
        address=resolved_address,
        photos=photo_urls,
        videos=video_urls,
        created_at=format_utc_z(inc.created_at),
        updated_at=format_utc_z(inc.updated_at),
        linked_reports_count=max(1, report_count),
        reports=r_list,
        assignments=asgns,
        admin_reviews=revs,
    )


@router.get("", response_model=List[IncidentResponse])
def list_incidents(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    status: Optional[IncidentStatus] = Query(None),
    category: Optional[Day0Category] = Query(None),
    priority: Optional[IncidentPriority] = Query(None),
    urgent_only: Optional[bool] = Query(False),
    min_score: Optional[float] = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
):
    """
    List incidents with multi-factor filtering, priority sorting, and urgent-review flags.
    Recalculates the dynamic Time Open (T) factor for active incidents on every fetch.
    """
    active_incidents = (
        db.query(Incident)
        .filter(~Incident.status.in_([IncidentStatus.resolved, IncidentStatus.closed]))
        .all()
    )
    refresh_dynamic_time_factors(db, active_incidents)

    query = db.query(Incident)
    if status:
        query = query.filter(Incident.status == status)
    if category:
        query = query.filter(Incident.category == category)
    if priority:
        query = query.filter(Incident.priority == priority)
    if urgent_only:
        query = query.filter(Incident.urgent_review_flag == True)
    if min_score is not None:
        query = query.filter(Incident.priority_score >= min_score)

    incidents = query.order_by(desc(Incident.priority_score), desc(Incident.created_at)).offset(skip).limit(limit).all()
    return [serialize_incident_response(inc, db) for inc in incidents]


@router.get("/{incident_id}", response_model=IncidentDetailResponse)
def get_incident(
    incident_id: str,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    """
    Retrieves full details of an incident including linked citizen reports,
    assignments, and admin review audit history.
    """
    inc = db.query(Incident).filter(Incident.id == incident_id).first()
    if not inc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Incident '{incident_id}' not found."
        )

    refresh_dynamic_time_factors(db, [inc])

    linked_reports_data = (
        db.query(Report)
        .join(IncidentReport, Report.id == IncidentReport.report_id)
        .filter(IncidentReport.incident_id == inc.id)
        .order_by(Report.created_at.asc(), Report.id.asc())
        .all()
    )

    base = serialize_incident_response(inc, db)
    base_data = base.model_dump()
    base_data["linked_reports"] = []
    for r in linked_reports_data:
        r_photos, r_videos = split_evidence_urls(r.image_evidence)
        base_data["linked_reports"].append(
            ReportDetailResponse(
                id=r.id,
                description=r.description,
                category=r.category,
                status=r.status,
                data_source=r.data_source,
                latitude=r.latitude,
                longitude=r.longitude,
                address=r.address,
                consent=r.consent,
                incident_id=r.incident_id or inc.id,
                photos=r_photos,
                videos=r_videos,
                created_at=format_utc_z(r.created_at),
                updated_at=format_utc_z(r.updated_at),
            )
        )
    return IncidentDetailResponse(**base_data)


@router.patch("/{incident_id}/override", response_model=IncidentResponse)
def admin_override_incident(
    incident_id: str,
    override_data: AdminOverrideRequest,
    current_user: Annotated[User, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
):
    """
    Human-in-the-Loop Admin Override Endpoint (Stage E2 Core Deliverable).
    Example: PATCH /api/incidents/inc_42/override {"severity": "Critical", "reason": "School bus route blocked"}

    Actions:
    1. RBAC: Enforces Admin role.
    2. Logs every override into admin_reviews audit row with reason and reviewer ID.
    3. Updates category/severity and recalculates the 5-factor priority score.
    4. Records priority changes in priority_history.
    """
    inc = db.query(Incident).filter(Incident.id == incident_id).first()
    if not inc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Incident '{incident_id}' not found."
        )

    refresh_dynamic_time_factors(db, [inc])

    old_priority_val = inc.priority.value if hasattr(inc.priority, "value") else str(inc.priority)
    old_severity = inc.severity

    # Find primary linked report if available to satisfy legacy constraints
    primary_report_id = None
    if inc.reports:
        primary_report_id = inc.reports[0].id
    else:
        first_link = db.query(IncidentReport).filter(IncidentReport.incident_id == inc.id).first()
        if first_link:
            primary_report_id = first_link.report_id

    # 1. Log to admin_reviews table
    review_record = AdminReview(
        incident_id=inc.id,
        report_id=primary_report_id,
        reviewer_user_id=current_user.id,
        decision="override",
        notes=override_data.reason,
        data_source="admin_override_api"
    )
    db.add(review_record)

    # 2. Apply Category override
    if override_data.category:
        inc.category = override_data.category
        new_dept = CATEGORY_DEPARTMENT_MAPPINGS.get(inc.category.value, "General Administration")
        # Update or add assignment for new department
        assignment = db.query(Assignment).filter(Assignment.incident_id == inc.id).first()
        if assignment:
            assignment.department_name = new_dept
            assignment.notes = f"Department updated to {new_dept} via admin category override."

        # Sync category to all linked citizen reports
        report_links = db.query(IncidentReport).filter(IncidentReport.incident_id == inc.id).all()
        linked_rep_ids = [rl.report_id for rl in report_links]
        if linked_rep_ids:
            db.query(Report).filter(Report.id.in_(linked_rep_ids)).update(
                {Report.category: override_data.category},
                synchronize_session=False
            )

    # 3. Apply Severity override & recalculate priority score
    if override_data.severity:
        inc.severity = override_data.severity
        severity_map = {"Critical": 100.0, "High": 75.0, "Medium": 50.0, "Low": 25.0}
        raw_s = severity_map.get(override_data.severity, 75.0)
        new_breakdown = dict(inc.score_breakdown or {"S": 30.0, "R": 10.0, "T": 0.0, "L": 15.0, "E": 0.0})
        s_weight = LIVE_PRIORITY_WEIGHTS["S"] if "I" in new_breakdown else PRIORITY_WEIGHTS["S"]
        new_s_score = round(s_weight * raw_s, 1)
        new_breakdown["S"] = new_s_score
        
        # Calculate new total priority score
        inc.score_breakdown = new_breakdown
        inc.priority_score = round(sum(new_breakdown.values()), 1)
        flag_modified(inc, "score_breakdown")

        if override_data.severity == "Critical":
            if inc.status in [IncidentStatus.open, IncidentStatus.triaged]:
                inc.urgent_review_flag = True
            inc.priority = IncidentPriority.critical
        elif inc.priority_score >= 75.0:
            inc.priority = IncidentPriority.critical
        elif inc.priority_score >= 50.0:
            inc.priority = IncidentPriority.high
        else:
            inc.priority = IncidentPriority.medium

    # 4. Manual Priority override if explicitly supplied
    if override_data.priority:
        inc.priority = override_data.priority

    new_priority_val = inc.priority.value if hasattr(inc.priority, "value") else str(inc.priority)

    # 5. Log to priority_history if priority or severity changed
    if old_priority_val != new_priority_val or old_severity != inc.severity:
        db.add(PriorityHistory(
            incident_id=inc.id,
            old_priority=old_priority_val,
            new_priority=new_priority_val,
            changed_by_user_id=current_user.id,
            reason=f"Admin override: {override_data.reason} (Severity: {old_severity} -> {inc.severity})"
        ))

    inc.updated_at = datetime.utcnow()
    db.flush()

    # 6. Triage duplicate detection across active queue when category was overridden
    if override_data.category:
        other_active = (
            db.query(Incident)
            .filter(
                Incident.id != inc.id,
                Incident.category == override_data.category,
                Incident.status.notin_([IncidentStatus.resolved, IncidentStatus.closed]),
            )
            .order_by(Incident.created_at.asc(), Incident.id.asc())
            .all()
        )
        best_cand: Incident | None = None
        best_dist = float("inf")
        for cand in other_active:
            dist_m = haversine_meters(inc.latitude, inc.longitude, cand.latitude, cand.longitude)
            if dist_m <= 250.0 and dist_m < best_dist:
                best_dist = dist_m
                best_cand = cand

        if best_cand is not None:
            moved_links = db.query(IncidentReport).filter(IncidentReport.incident_id == inc.id).all()
            moved_rep_ids = [rl.report_id for rl in moved_links]
            existing_target_rep_ids = {
                rl.report_id
                for rl in db.query(IncidentReport).filter(IncidentReport.incident_id == best_cand.id).all()
            }

            if moved_rep_ids:
                db.query(Report).filter(Report.id.in_(moved_rep_ids)).update(
                    {
                        Report.incident_id: best_cand.id,
                        Report.status: ReportStatus.duplicate_pending_review.value,
                    },
                    synchronize_session=False,
                )
                sim_score = round(max(0.70, 0.95 - (best_dist / 250.0) * 0.20), 2)
                for rep_id in moved_rep_ids:
                    if rep_id not in existing_target_rep_ids:
                        db.add(IncidentReport(
                            incident_id=best_cand.id,
                            report_id=rep_id,
                            confidence_score=sim_score,
                            data_source="override_category_triage",
                        ))

            db.query(IncidentReport).filter(IncidentReport.incident_id == inc.id).delete(synchronize_session=False)
            db.query(AdminReview).filter(AdminReview.incident_id == inc.id).update(
                {AdminReview.incident_id: best_cand.id}, synchronize_session=False
            )
            db.query(StatusHistory).filter(StatusHistory.incident_id == inc.id).update(
                {StatusHistory.incident_id: best_cand.id}, synchronize_session=False
            )
            db.query(PriorityHistory).filter(PriorityHistory.incident_id == inc.id).update(
                {PriorityHistory.incident_id: best_cand.id}, synchronize_session=False
            )
            db.query(ActionBrief).filter(ActionBrief.incident_id == inc.id).update(
                {ActionBrief.incident_id: best_cand.id}, synchronize_session=False
            )
            db.query(Assignment).filter(Assignment.incident_id == inc.id).delete(synchronize_session=False)
            db.flush()
            db.delete(inc)
            db.flush()

            _recalculate_incident_volume(best_cand, db)
            best_cand.updated_at = datetime.utcnow()
            db.commit()
            db.refresh(best_cand)
            logger.info(
                f"[Admin Override] Incident {incident_id} category -> {override_data.category.value}; "
                f"queued reports into {best_cand.id} ({best_dist:.1f}m) for duplicate triage."
            )
            return serialize_incident_response(best_cand, db)

    db.commit()
    db.refresh(inc)

    logger.info(f"[Admin Override] Incident {inc.id} overridden by Admin {current_user.id}: {override_data.reason}")
    return serialize_incident_response(inc, db)


@router.post("/{incident_id}/duplicate", response_model=IncidentResponse)
def handle_duplicate_decision(
    incident_id: str,
    decision_in: DuplicateDecisionRequest,
    current_user: Annotated[User, Depends(require_role([UserRole.Admin, UserRole.Department]))],
    db: Annotated[Session, Depends(get_db)],
):
    """
    Duplicate confirm / reject endpoint.
    - If is_duplicate=True: Confirms report is a duplicate and links it to this incident.
    - If is_duplicate=False: Splits report away from this incident and spawns a standalone incident.
    """
    inc = db.query(Incident).filter(Incident.id == incident_id).first()
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found.")

    report = db.query(Report).filter(Report.id == decision_in.report_id).first()
    if not report:
        raise HTTPException(status_code=404, detail="Report not found.")

    if decision_in.is_duplicate:
        # Confirm duplicate: Ensure link exists
        link = db.query(IncidentReport).filter(
            IncidentReport.incident_id == inc.id,
            IncidentReport.report_id == report.id
        ).first()
        if not link:
            db.add(IncidentReport(
                incident_id=inc.id,
                report_id=report.id,
                confidence_score=1.0,
                data_source="manual_confirmation"
            ))
        report.incident_id = inc.id
        report.status = "duplicate_confirmed"
        db.flush()
        _recalculate_incident_volume(inc, db)
    else:
        # Reject duplicate: prevent self-splitting an incident's sole/primary anchor report
        existing_links = db.query(IncidentReport).filter(IncidentReport.incident_id == inc.id).all()
        if len(existing_links) <= 1 and existing_links and existing_links[0].report_id == report.id:
            raise HTTPException(
                status_code=400,
                detail="Cannot split the primary standalone report from itself."
            )

        from app.services.pipeline import (
            step_compute_5factor_priority,
            step_estimate_severity,
            step_verify_photo_evidence,
        )

        # Remove link from original incident and create standalone enriched incident
        db.query(IncidentReport).filter(
            IncidentReport.incident_id == inc.id,
            IncidentReport.report_id == report.id
        ).delete()

        split_cat = report.category or inc.category
        split_severity, _ = step_estimate_severity(report.description)
        split_dept = CATEGORY_DEPARTMENT_MAPPINGS.get(split_cat.value, "General Administration")
        split_created_at = report.created_at or datetime.utcnow()

        new_inc = Incident(
            id=generate_incident_id(),
            title=f"{split_cat.value.replace('_', ' ').title()} near ({report.latitude:.4f}, {report.longitude:.4f})",
            summary_text=report.description,
            category=split_cat,
            status=IncidentStatus.open,
            severity=split_severity,
            priority=IncidentPriority.medium,
            priority_score=50.0,
            address=report.address,
            latitude=report.latitude,
            longitude=report.longitude,
            created_at=split_created_at,
            data_source="duplicate_split"
        )
        db.add(new_inc)
        db.flush()
        report.incident_id = new_inc.id
        report.status = ReportStatus.triaged.value
        db.add(IncidentReport(
            incident_id=new_inc.id,
            report_id=report.id,
            confidence_score=1.0,
            data_source="duplicate_split"
        ))
        db.add(Assignment(
            incident_id=new_inc.id,
            department_name=split_dept,
            status="assigned",
            notes=f"Auto-assigned to {split_dept} after duplicate split.",
        ))
        db.flush()

        split_verdict = step_verify_photo_evidence(report, split_cat, db)
        split_score, split_breakdown, split_urgent, split_priority = step_compute_5factor_priority(
            severity=split_severity,
            linked_report_count=1,
            created_at=split_created_at,
            lat=report.latitude,
            lng=report.longitude,
            db=db,
            presence_mode=getattr(report, "presence_mode", None),
            image_verdict=split_verdict,
            category=split_cat,
            location_text=f"{report.description or ''} {report.address or ''}".strip(),
        )
        new_inc.image_verdict = split_verdict
        new_inc.priority_score = split_score
        new_inc.score_breakdown = split_breakdown
        new_inc.urgent_review_flag = split_urgent
        new_inc.priority = split_priority
        flag_modified(new_inc, "score_breakdown")

        db.flush()
        _recalculate_incident_volume(inc, db)

    db.add(AdminReview(
        incident_id=inc.id,
        report_id=report.id,
        reviewer_user_id=current_user.id,
        decision="duplicate_confirm" if decision_in.is_duplicate else "duplicate_reject",
        notes=decision_in.reason or "Duplicate triage decision"
    ))

    db.commit()
    db.refresh(inc)
    return serialize_incident_response(inc, db)


@router.patch("/{incident_id}/status", response_model=IncidentResponse)
def update_incident_status(
    incident_id: str,
    status_in: StatusTransitionRequest,
    current_user: Annotated[User, Depends(require_role([UserRole.Admin, UserRole.Department]))],
    db: Annotated[Session, Depends(get_db)],
):
    """
    Transitions incident status and records audit history.
    """
    inc = db.query(Incident).filter(Incident.id == incident_id).first()
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found.")

    old_status = inc.status.value if hasattr(inc.status, "value") else str(inc.status)
    new_status = status_in.status.value if hasattr(status_in.status, "value") else str(status_in.status)

    inc.status = status_in.status
    if status_in.status in [
        IncidentStatus.assigned,
        IncidentStatus.investigating,
        IncidentStatus.in_progress,
        IncidentStatus.resolved,
        IncidentStatus.closed,
    ]:
        inc.urgent_review_flag = False
    elif status_in.status == IncidentStatus.open:
        if inc.severity == "Critical" or float(inc.priority_score or 0.0) >= 75.0:
            inc.urgent_review_flag = True
    inc.updated_at = datetime.utcnow()

    # Sync status to all linked citizen reports
    report_links = db.query(IncidentReport).filter(IncidentReport.incident_id == inc.id).all()
    linked_rep_ids = [rl.report_id for rl in report_links]
    if linked_rep_ids:
        db.query(Report).filter(Report.id.in_(linked_rep_ids)).update(
            {Report.status: new_status},
            synchronize_session=False
        )
        for rep_id in linked_rep_ids:
            db.add(StatusHistory(
                report_id=rep_id,
                incident_id=inc.id,
                old_status=old_status,
                new_status=new_status,
                notes=f"Updated via incident status transition: {status_in.notes or ''}"
            ))

    db.add(StatusHistory(
        incident_id=inc.id,
        old_status=old_status,
        new_status=new_status,
        changed_by_user_id=current_user.id,
        notes=status_in.notes
    ))

    # Also award citizen coins once if admin advances status to assigned/in_progress/resolved/closed via StatusModal
    if status_in.status in [
        IncidentStatus.assigned,
        IncidentStatus.investigating,
        IncidentStatus.in_progress,
        IncidentStatus.resolved,
        IncidentStatus.closed,
    ]:
        latest_assignment = (
            db.query(Assignment)
            .filter(Assignment.incident_id == inc.id)
            .order_by(desc(Assignment.assigned_at))
            .first()
        )
        cat_val = inc.category.value if hasattr(inc.category, "value") else str(inc.category)
        dept_name = (
            latest_assignment.department_name
            if latest_assignment and latest_assignment.department_name
            else CATEGORY_DEPARTMENT_MAPPINGS.get(cat_val, "Assigned Department")
        )
        from app.services.coin_service import award_coins_for_assigned_incident
        award_coins_for_assigned_incident(db, inc.id, dept_name)

    db.commit()
    db.refresh(inc)
    return serialize_incident_response(inc, db)


@router.post("/{incident_id}/assign", response_model=IncidentResponse)
def assign_incident_department(
    incident_id: str,
    assign_in: AssignmentRequest,
    current_user: Annotated[User, Depends(require_role([UserRole.Admin, UserRole.Department]))],
    db: Annotated[Session, Depends(get_db)],
):
    """
    Assigns incident to municipal department or personnel.
    """
    inc = db.query(Incident).filter(Incident.id == incident_id).first()
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found.")

    # If incident is open or triaged, promote status to assigned and clear urgent review alert
    if inc.status in [IncidentStatus.open, IncidentStatus.triaged]:
        inc.status = IncidentStatus.assigned
        inc.urgent_review_flag = False
        inc.updated_at = datetime.utcnow()
    elif inc.status != IncidentStatus.open:
        inc.urgent_review_flag = False

    assignment = Assignment(
        incident_id=inc.id,
        department_name=assign_in.department_name,
        assigned_user_id=assign_in.assigned_user_id,
        assigned_by_user_id=current_user.id,
        notes=assign_in.notes,
        due_date=assign_in.due_date,
        status="assigned"
    )
    db.add(assignment)

    # Sync linked citizen reports to assigned status
    report_links = db.query(IncidentReport).filter(IncidentReport.incident_id == inc.id).all()
    linked_rep_ids = [rl.report_id for rl in report_links]
    if linked_rep_ids:
        db.query(Report).filter(Report.id.in_(linked_rep_ids)).update(
            {Report.status: ReportStatus.assigned.value},
            synchronize_session=False
        )

    from app.services.coin_service import award_coins_for_assigned_incident
    award_coins_for_assigned_incident(db, inc.id, assign_in.department_name)

    db.commit()
    db.refresh(inc)
    return serialize_incident_response(inc, db)


@router.post("/{incident_id}/action-brief")
def generate_incident_action_brief(
    incident_id: str,
    db: Annotated[Session, Depends(get_db)],
):
    """
    Track F Deliverable:
    RAG-grounded advisory action brief with cited SOP source excerpts and mandatory disclaimer.
    Called directly by Track D Frontend SOP brief viewer.
    """
    from app.services.rag_service import generate_action_brief

    inc = db.query(Incident).filter(Incident.id == incident_id).first()
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found.")

    cat_val = inc.category.value if hasattr(inc.category, "value") else str(inc.category)
    sev_val = inc.severity or "Medium"

    l_score = float((inc.score_breakdown or {}).get("L", 0.0))
    return generate_action_brief(
        incident_id=inc.id,
        category=cat_val,
        severity=sev_val,
        location_context="school_access" if (l_score >= 13.0 or inc.urgent_review_flag) else "low_exposure",
        summary_text=inc.summary_text,
    )


@router.post("/{incident_id}/notes", response_model=IncidentResponse)
def add_incident_admin_note(
    incident_id: str,
    note_in: AdminNoteRequest,
    current_user: Annotated[User, Depends(require_role([UserRole.Admin, UserRole.Department]))],
    db: Annotated[Session, Depends(get_db)],
):
    """
    Persists an internal admin/department handoff note to AdminReview so it remains
    visible across page reloads and shift handoffs.
    """
    inc = db.query(Incident).filter(Incident.id == incident_id).first()
    if not inc:
        raise HTTPException(status_code=404, detail=f"Incident '{incident_id}' not found.")

    clean_note = note_in.notes.strip()
    if not clean_note:
        raise HTTPException(status_code=400, detail="Note text cannot be empty.")

    primary_report_id = None
    if inc.reports:
        primary_report_id = inc.reports[0].id
    else:
        first_link = db.query(IncidentReport).filter(IncidentReport.incident_id == inc.id).first()
        if first_link:
            primary_report_id = first_link.report_id

    review_record = AdminReview(
        incident_id=inc.id,
        report_id=primary_report_id,
        reviewer_user_id=current_user.id,
        decision="admin_note",
        notes=clean_note,
        data_source="admin_portal",
    )
    db.add(review_record)
    inc.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(inc)
    return serialize_incident_response(inc, db)

