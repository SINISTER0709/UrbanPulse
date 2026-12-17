import logging
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.coin import CoinTransaction
from app.models.enums import DataSource
from app.models.incident import IncidentReport
from app.models.report import Report

logger = logging.getLogger("urbanpulse.coins")

POINTS_PER_REPORT = 20
POINTS_PER_RUPEE = 5
MIN_REDEEM_POINTS = 100
MIN_REDEEM_RUPEES = 20
CONVERSION_RATE = "5 points = ₹1"


def award_coins_for_assigned_incident(db: Session, incident_id: str, department_name: str) -> int:
    """
    Award +20 points once per eligible user_submitted report linked to an assigned incident.
    Uses a DB savepoint per insert and catches errors so department assignment never fails.
    """
    awarded_count = 0
    try:
        link_rows = (
            db.query(IncidentReport.report_id)
            .filter(IncidentReport.incident_id == incident_id)
            .all()
        )
        direct_rows = (
            db.query(Report.id)
            .filter(Report.incident_id == incident_id)
            .all()
        )
        linked_ids = {row[0] for row in link_rows if row[0]} | {row[0] for row in direct_rows if row[0]}
        if not linked_ids:
            return 0

        eligible_reports = (
            db.query(Report)
            .filter(
                Report.id.in_(list(linked_ids)),
                Report.data_source == DataSource.user_submitted.value,
                Report.user_id.isnot(None),
            )
            .all()
        )
        if not eligible_reports:
            return 0

        eligible_ids = [r.id for r in eligible_reports]
        existing_ids = {
            row[0]
            for row in db.query(CoinTransaction.report_id)
            .filter(CoinTransaction.report_id.in_(eligible_ids))
            .all()
        }

        dept_label = (department_name or "Assigned Department").strip() or "Assigned Department"
        for rep in eligible_reports:
            if rep.id in existing_ids:
                continue
            try:
                with db.begin_nested():
                    tx = CoinTransaction(
                        user_id=rep.user_id,
                        report_id=rep.id,
                        incident_id=incident_id,
                        department_name=dept_label,
                        points=POINTS_PER_REPORT,
                    )
                    db.add(tx)
                    db.flush()
                existing_ids.add(rep.id)
                awarded_count += 1
            except IntegrityError:
                # Duplicate report_id constraint hit concurrently; skip safely.
                continue
    except Exception as exc:
        logger.warning("Coin reward credit skipped for incident %s due to error: %s", incident_id, exc)
    return awarded_count


def get_citizen_coin_summary(db: Session, user_id: str) -> dict:
    """
    Build the Citizen coin balance, rupee conversion (5 points = ₹1), and credit history.
    """
    rows = (
        db.query(CoinTransaction)
        .filter(CoinTransaction.user_id == user_id)
        .order_by(CoinTransaction.created_at.desc())
        .all()
    )
    total_points = sum(int(tx.points or 0) for tx in rows)
    rupee_value = round(total_points / POINTS_PER_RUPEE, 2)

    return {
        "total_points": total_points,
        "rupee_value": rupee_value,
        "min_redeem_points": MIN_REDEEM_POINTS,
        "min_redeem_rupees": MIN_REDEEM_RUPEES,
        "points_per_report": POINTS_PER_REPORT,
        "conversion_rate": CONVERSION_RATE,
        "can_redeem": total_points >= MIN_REDEEM_POINTS,
        "transactions": [
            {
                "id": tx.id,
                "report_id": tx.report_id,
                "incident_id": tx.incident_id,
                "points": tx.points,
                "department_name": tx.department_name,
                "created_at": tx.created_at,
            }
            for tx in rows
        ],
    }
