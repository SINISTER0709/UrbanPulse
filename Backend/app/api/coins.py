from datetime import datetime
from typing import Annotated, List
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.rbac import require_citizen
from app.db.session import get_db
from app.models.user import User
from app.services.coin_service import get_citizen_coin_summary

router = APIRouter(tags=["Citizen Rewards"])


class CoinTransactionOut(BaseModel):
    id: str
    report_id: str
    incident_id: str
    points: int
    department_name: str
    created_at: datetime


class CitizenCoinsResponse(BaseModel):
    total_points: int
    rupee_value: float
    min_redeem_points: int
    min_redeem_rupees: int
    points_per_report: int
    conversion_rate: str
    can_redeem: bool
    transactions: List[CoinTransactionOut]


@router.get("/citizen/coins", response_model=CitizenCoinsResponse)
@router.get("/coins/me", response_model=CitizenCoinsResponse)
def read_my_citizen_coins(
    current_user: Annotated[User, Depends(require_citizen)],
    db: Annotated[Session, Depends(get_db)],
):
    """
    Return the authenticated citizen's reward points, rupee conversion (5 points = ₹1),
    redemption threshold status, and transaction history (read-only).
    """
    return get_citizen_coin_summary(db, current_user.id)
