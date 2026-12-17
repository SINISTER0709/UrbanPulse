import logging
from typing import Any, Literal

from google import genai
from google.genai import types
from pydantic import BaseModel, Field

from app.config import settings
from app.models.enums import Day0Category

logger = logging.getLogger("urbanpulse.gemini_video")

CORE_CIVIC_CATEGORIES = {
    "road_damage",
    "garbage_sanitation",
    "streetlight_electrical",
    "water_supply",
    "drainage_flooding",
}

VIDEO_SYSTEM_INSTRUCTION = """You are an expert municipal civic hazard inspector analyzing 6 chronological frames extracted from a 10-second citizen complaint video.

Evaluate ALL 6 frames together and classify the scene into EXACTLY ONE of these 6 Day-0 categories:
- road_damage: Potholes, broken/cracked asphalt, sinkholes, damaged footpaths, broken speed breakers.
- garbage_sanitation: Uncollected garbage piles, overflowing dustbins, illegal dumping, biomedical/filthy waste.
- streetlight_electrical: Dead/broken streetlights, exposed live wires, sparking transformers, leaning/fallen electric poles, open feeder boxes.
- water_supply: Clean drinking-water pipeline bursts, clean water leaks/wastage, broken standposts/valves.
- drainage_flooding: Choked/overflowing storm drains or nallahs, sewage backup, open/missing manhole covers, waterlogging/flooded roads.
- other: ONLY when NO core municipal problem from the 5 categories above is clearly visible (e.g., irrelevant indoor objects, personal faces/selfies, completely dark/unreadable scene, or non-municipal content).

STRICT CLASSIFICATION & TIE-BREAKER RULES:
1. MULTI-CATEGORY TIE-BREAKER: If the 6 frames depict multiple municipal problems simultaneously (for example: waterlogging + potholes + garbage), evaluate which problem carries the HIGHEST visual dominance AND highest operational safety/urgency weight, and classify STRICTLY into that SINGLE highest-weight core category among the 5 core categories above. NEVER output "other" if ANY valid core civic problem is visible in any frame.
2. REJECTION / RE-RECORD RULE: Output "other" ONLY if the video does not clearly depict any of the 5 core civic infrastructure issues.
3. SEVERITY SCALE (pick strictly one):
   - Critical: Immediate threat to life/safety (exposed live wire, sinkhole, open manhole, severe street flooding blocking traffic, major burst main).
   - High: Serious hazard disrupting traffic, pedestrians, sanitation, or schools/hospitals (deep pothole, large overflowing dump, dark arterial streetlights, heavy drainage overflow).
   - Medium: Clear municipal repair needed without immediate danger (moderate road cracks, routine bin overflow, moderate leak).
   - Low: Minor cosmetic/low-urgency defect (minor litter, small crack, single flickering bulb).
4. GENERATED DESCRIPTION: Write a concise, factual 1-2 sentence description of the visible civic issue(s) suitable as the official complaint description (no filler phrases like "In this video...").
5. Output ONLY valid structured JSON matching the schema."""


class VideoAnalysisSchema(BaseModel):
    category: Day0Category
    severity: Literal["Low", "Medium", "High", "Critical"]
    confidence: float = Field(..., ge=0.0, le=1.0)
    generated_description: str = Field(..., min_length=5, max_length=600)
    reasoning: str = Field(..., min_length=3, max_length=600)


def _normalize_gemini_response(parsed: VideoAnalysisSchema, model_name: str) -> dict[str, Any]:
    cat_val = parsed.category.value if hasattr(parsed.category, "value") else str(parsed.category)
    return {
        "category": cat_val,
        "severity": parsed.severity,
        "confidence": round(float(parsed.confidence), 4),
        "generated_description": parsed.generated_description.strip(),
        "reasoning": parsed.reasoning.strip(),
        "model_name": model_name,
    }


DEFAULT_FALLBACK_MODELS = ("gemini-3.5-flash-lite", "gemini-3.5-flash")
RETRYABLE_HTTP_CODES = {404, 429, 500, 502, 503, 504}


def _build_candidate_models(primary_model: str) -> list[str]:
    ordered: list[str] = []
    for name in (primary_model, *DEFAULT_FALLBACK_MODELS):
        clean = (name or "").strip()
        if clean and clean not in ordered:
            ordered.append(clean)
    return ordered


def _should_retry_with_fallback(exc: Exception) -> bool:
    code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    if code in RETRYABLE_HTTP_CODES:
        return True
    msg = str(exc).lower()
    return any(
        token in msg
        for token in (
            "503",
            "unavailable",
            "high demand",
            "429",
            "resource_exhausted",
            "quota",
            "404",
            "not_found",
            "500",
            "502",
            "504",
            "deadline_exceeded",
            "timeout",
            "timed out",
        )
    )


def analyze_video_frames_with_gemini(frames: list[dict[str, Any]]) -> dict[str, Any]:
    """
    Sends up to 6 sampled JPEG frames in a single multimodal generate_content call
    using the official google-genai SDK and Structured JSON Output.
    Automatically falls back to gemini-3.5-flash-lite / gemini-3.5-flash if the primary
    model returns a transient 503/429/404 availability error.
    """
    if not frames:
        raise ValueError("No usable frames available for Gemini analysis.")

    api_key = (settings.GEMINI_API_KEY or "").strip()
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not configured in Backend/.env.")

    primary_model = (settings.GEMINI_MODEL or "gemini-3.5-flash-lite").strip() or "gemini-3.5-flash-lite"
    candidate_models = _build_candidate_models(primary_model)

    parts: list[Any] = [
        types.Part.from_bytes(data=frame["jpeg_bytes"], mime_type="image/jpeg")
        for frame in frames[:6]
        if frame.get("jpeg_bytes")
    ]
    if not parts:
        raise ValueError("Frame payloads contained no JPEG bytes.")

    timestamps = ", ".join(f"#{f.get('rank')}@{f.get('timestamp_sec')}s" for f in frames[:6])
    parts.append(
        f"Inspect these {len(parts)} chronological frames ({timestamps}) from a 10-second live citizen complaint video. "
        "Apply the multi-category dominance/urgency tie-breaker rule if more than one issue is present. "
        "Return category, severity, confidence (0.0-1.0), concise factual generated_description, and reasoning."
    )

    config_kwargs: dict[str, Any] = {
        "system_instruction": VIDEO_SYSTEM_INSTRUCTION,
        "temperature": 0.1,
        "response_mime_type": "application/json",
        "response_schema": VideoAnalysisSchema,
    }
    if hasattr(types, "HttpOptions") and hasattr(types, "HttpRetryOptions"):
        config_kwargs["http_options"] = types.HttpOptions(
            retry_options=types.HttpRetryOptions(attempts=1),
            timeout=20000,
        )
    gen_config = types.GenerateContentConfig(**config_kwargs)

    client = genai.Client(api_key=api_key)
    last_exc: Exception | None = None

    for idx, model_name in enumerate(candidate_models):
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=parts,
                config=gen_config,
            )
            parsed_obj = getattr(response, "parsed", None)
            if parsed_obj is not None:
                validated = (
                    parsed_obj
                    if isinstance(parsed_obj, VideoAnalysisSchema)
                    else VideoAnalysisSchema.model_validate(parsed_obj, from_attributes=True)
                )
                return _normalize_gemini_response(validated, model_name)

            raw_text = (getattr(response, "text", None) or "").strip()
            if not raw_text:
                raise RuntimeError("Gemini returned an empty response.")

            validated = VideoAnalysisSchema.model_validate_json(raw_text)
            return _normalize_gemini_response(validated, model_name)
        except Exception as exc:
            last_exc = exc
            has_next = idx < len(candidate_models) - 1
            if has_next and _should_retry_with_fallback(exc):
                logger.warning(
                    f"[Gemini Video] Model '{model_name}' unavailable ({exc}); "
                    f"retrying with fallback '{candidate_models[idx + 1]}'."
                )
                continue
            raise

    if last_exc is not None:
        raise last_exc
    raise RuntimeError("Gemini video analysis failed.")
