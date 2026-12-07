from typing import Any, Literal
from datetime import datetime
from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field

from app.services.llm_client import classify_complaint_text
from app.services.ml_severity import estimate_severity_text, get_severity_health_info

router = APIRouter(prefix="/analyze", tags=["Track A & B - AI Analysis"])


class AnalyzeCategoryRequest(BaseModel):
    text: str = Field(..., min_length=3, max_length=2000, description="Complaint free text")
    require_llm: bool = Field(default=False, description="Fail with 503 instead of heuristic fallback if LLM is unreachable")


class AnalyzeCategoryResponse(BaseModel):
    category: str
    department: str
    fallback_used: bool = False
    model_used: str | None = None


class AnalyzeSeverityRequest(BaseModel):
    text: str = Field(..., min_length=3, max_length=2000, description="Complaint free text")
    submitted_at: datetime | str | None = None


class AnalyzeSeverityResponse(BaseModel):
    severity: Literal["Low", "Medium", "High", "Critical"]
    model_confidence: float
    class_probabilities: dict[str, float] = {}
    model_version: str = "v2"


@router.post("/category", response_model=AnalyzeCategoryResponse)
def analyze_category(payload: AnalyzeCategoryRequest) -> AnalyzeCategoryResponse:
    """
    Track A: Classify free-text complaints into one of 6 fixed categories with department mapping.
    """
    try:
        res = classify_complaint_text(payload.text, allow_fallback=not payload.require_llm)
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    return AnalyzeCategoryResponse(
        category=res["category"],
        department=res["department"],
        fallback_used=res.get("fallback_used", False),
        model_used=res.get("model_used"),
    )


@router.post("/severity", response_model=AnalyzeSeverityResponse)
def analyze_severity(payload: AnalyzeSeverityRequest) -> AnalyzeSeverityResponse:
    """
    Track B v2: Text-only severity estimation using calibrated TF-IDF + LogisticRegression.
    `submitted_at` is accepted for backwards compatibility and ignored (uses_time_features=False).
    """
    sub_str = str(payload.submitted_at) if payload.submitted_at else None
    res = estimate_severity_text(payload.text, submitted_at=sub_str)
    return AnalyzeSeverityResponse(
        severity=res["severity"],
        model_confidence=res["model_confidence"],
        class_probabilities=res.get("class_probabilities", {}),
        model_version=res.get("model_version", "v2"),
    )


@router.get("/severity/info")
def severity_model_info() -> dict[str, Any]:
    """Returns Track B v2 metadata, classes, feature flags, and metrics."""
    return get_severity_health_info()
