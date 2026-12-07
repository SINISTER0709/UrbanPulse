import json
import logging
import re
import unicodedata
from pathlib import Path
from typing import Any

import joblib
import pandas as pd

logger = logging.getLogger(__name__)

MODEL_PATHS = [
    Path("other_tracks/track_b/severity_pipeline_v2.joblib"),
    Path("../other_tracks/track_b/severity_pipeline_v2.joblib"),
    Path("C:/vs/URBANPULSE/other_tracks/track_b/severity_pipeline_v2.joblib"),
    Path("models/severity_pipeline_v2.joblib"),
    Path("../models/severity_pipeline_v2.joblib"),
    Path("C:/vs/URBANPULSE/models/severity_pipeline_v2.joblib"),
    Path("severity_pipeline_v2.joblib"),
]

METADATA_PATHS = [
    Path("other_tracks/track_b/model_metadata_v2.json"),
    Path("../other_tracks/track_b/model_metadata_v2.json"),
    Path("C:/vs/URBANPULSE/other_tracks/track_b/model_metadata_v2.json"),
    Path("models/model_metadata_v2.json"),
    Path("../models/model_metadata_v2.json"),
    Path("C:/vs/URBANPULSE/models/model_metadata_v2.json"),
    Path("model_metadata_v2.json"),
]

CRIT_KEYWORDS = {
    "sinkhole", "collapsed", "electrocution", "live wire", "sparking", "fire",
    "gas leak", "trapped", "danger", "urgent", "ambulance", "death", "injury",
    "emergency", "explosion", "manhole cover missing", "rabid",
}

HIGH_KEYWORDS = {
    "pothole", "traffic", "school", "hospital", "burst", "overflowing", "broken",
    "choked", "accident", "deep", "major", "risk", "flooding", "blackout",
}

LOW_KEYWORDS = {
    "flickering", "delay", "small", "minor", "cleaning", "noise", "dust", "faded",
    "paint", "park", "bench", "litter",
}

_cached_pipeline = None
_cached_metadata: dict[str, Any] | None = None


def get_model_metadata() -> dict[str, Any]:
    """Loads Track B v2 metadata JSON once and caches it cleanly."""
    global _cached_metadata
    if _cached_metadata is not None:
        return _cached_metadata

    for path in METADATA_PATHS:
        if path.exists():
            try:
                with path.open("r", encoding="utf-8") as f:
                    _cached_metadata = json.load(f)
                logger.info(f"[ML Severity] Loaded model metadata from {path}")
                return _cached_metadata
            except Exception as e:
                logger.warning(f"[ML Severity] Could not load metadata from {path}: {e}")

    _cached_metadata = {
        "model_version": "v2",
        "model_name": "LogReg | word+char | C=4.0 | w_nat=6.0",
        "classes": ["Critical", "High", "Low", "Medium"],
        "uses_time_features": False,
        "uses_char_ngrams": True,
    }
    return _cached_metadata


def get_pipeline():
    """Loads Track B v2 compressed sklearn pipeline."""
    global _cached_pipeline
    if _cached_pipeline is not None:
        return _cached_pipeline

    for path in MODEL_PATHS:
        if path.exists():
            try:
                _cached_pipeline = joblib.load(str(path))
                logger.info(f"[ML Severity] Loaded v2 severity pipeline from {path}")
                return _cached_pipeline
            except Exception as e:
                logger.warning(f"[ML Severity] Could not unpickle model from {path}: {e}")

    return None


def get_severity_health_info() -> dict[str, Any]:
    """Metadata summary for /api/health and /api/analyze/severity/info checks."""
    meta = dict(get_model_metadata())
    meta["model_loaded"] = get_pipeline() is not None
    return meta


def clean_text_fn(text: str) -> str:
    """
    Exact Track B v2 text normalization (matches training preprocessing):
    - unicodedata.normalize("NFKC", str(text))
    - replace em-dash/en-dash with " - ", curly quotes with straight quotes, "faÃ§ade" with "facade"
    - collapse whitespace, strip, lowercase
    """
    norm = unicodedata.normalize("NFKC", str(text))
    norm = (
        norm.replace("\u2014", " - ")
        .replace("\u2013", " - ")
        .replace("\u2018", "'")
        .replace("\u2019", "'")
        .replace("\u201c", '"')
        .replace("\u201d", '"')
        .replace("faÃ§ade", "facade")
        .replace("fa\u00e7ade", "facade")
    )
    return re.sub(r"\s+", " ", norm).strip().lower()


def extract_features(text: str) -> pd.DataFrame:
    """Builds the 1-row text-only DataFrame expected by severity_pipeline_v2.joblib."""
    return pd.DataFrame([{"clean_text": clean_text_fn(text)}])


def estimate_severity_text(text: str, submitted_at: str | None = None) -> dict[str, Any]:
    """
    Track B v2 Deliverable:
    Predicts severity strictly from complaint text (uses_time_features=False, zero image/category leakage).
    `submitted_at` is kept optional for API backwards compatibility and ignored for inference.
    """
    meta = get_model_metadata()
    model_version = str(meta.get("model_version", "v2"))
    pipeline = get_pipeline()

    if pipeline is not None:
        try:
            df = extract_features(text)
            probs_arr = pipeline.predict_proba(df)[0]
            classes = [str(c).capitalize() for c in getattr(pipeline, "classes_", meta.get("classes", []))]
            class_probs = {
                cls_name: round(float(prob), 4)
                for cls_name, prob in zip(classes, probs_arr)
            }
            best_idx = max(range(len(probs_arr)), key=lambda idx: float(probs_arr[idx]))
            sev_str = classes[best_idx]
            confidence = round(float(probs_arr[best_idx]), 4)

            if sev_str in ("Low", "Medium", "High", "Critical"):
                return {
                    "severity": sev_str,
                    "model_confidence": confidence,
                    "class_probabilities": class_probs,
                    "model_version": model_version,
                    "model_used": f"joblib_{model_version}",
                }
        except Exception as exc:
            logger.warning(f"[ML Severity] Pipeline predict error: {exc}. Using rule fallback.")

    # Rule-based fallback if ML pipeline is missing or fails
    clean = clean_text_fn(text)
    fallback_probs = {"Critical": 0.0, "High": 0.0, "Low": 0.0, "Medium": 0.0}
    if any(k in clean for k in CRIT_KEYWORDS):
        fallback_probs["Critical"] = 0.90
        return {
            "severity": "Critical",
            "model_confidence": 0.90,
            "class_probabilities": fallback_probs,
            "model_version": "rule_fallback",
            "model_used": "rule_fallback",
        }
    if any(k in clean for k in HIGH_KEYWORDS):
        fallback_probs["High"] = 0.75
        return {
            "severity": "High",
            "model_confidence": 0.75,
            "class_probabilities": fallback_probs,
            "model_version": "rule_fallback",
            "model_used": "rule_fallback",
        }
    if any(k in clean for k in LOW_KEYWORDS):
        fallback_probs["Low"] = 0.70
        return {
            "severity": "Low",
            "model_confidence": 0.70,
            "class_probabilities": fallback_probs,
            "model_version": "rule_fallback",
            "model_used": "rule_fallback",
        }

    fallback_probs["Medium"] = 0.60
    return {
        "severity": "Medium",
        "model_confidence": 0.60,
        "class_probabilities": fallback_probs,
        "model_version": "rule_fallback",
        "model_used": "rule_fallback",
    }
