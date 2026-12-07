import io
import logging
from pathlib import Path
from typing import Any, Iterable

import cv2
import numpy as np
from PIL import Image, UnidentifiedImageError

from app.services.image_gates import (
    check_authenticity_gate,
    check_integrity_gate,
    check_quality_gate,
)

logger = logging.getLogger(__name__)

YOLO_PATHS = [
    Path("other_tracks/track_c_updated/weights/best.pt"),
    Path("../other_tracks/track_c_updated/weights/best.pt"),
    Path("C:/vs/URBANPULSE/other_tracks/track_c_updated/weights/best.pt"),
]

LABEL_TO_CATEGORY = {
    "pothole": "road_damage",
    "litter": "garbage_sanitation",
    "streetlight": "streetlight_electrical",
    "water_leak": "water_supply",
    "flooding": "drainage_flooding",
}

# Calibrated thresholds for track_c_v2_1 (yolo11s @ 640px)
MATCH_THRESH = {
    "pothole": 0.30,
    "litter": 0.35,
    "streetlight": 0.35,
    "water_leak": 0.25,
    "flooding": 0.40,
}

CONF_MISMATCH = 0.55
_yolo_model = None
SEEN_HASHES: set[str] = set()


def get_yolo_model():
    global _yolo_model
    if _yolo_model is not None:
        return _yolo_model

    try:
        from ultralytics import YOLO
        for path in YOLO_PATHS:
            if path.exists():
                _yolo_model = YOLO(str(path))
                logger.info(f"[YOLO Evidence] Loaded YOLO weights from {path}")
                return _yolo_model
    except Exception as exc:
        logger.info(f"[YOLO Evidence] Ultralytics YOLO not loaded: {exc}")

    return None


def verify_image_evidence(
    image_bytes: bytes | None,
    reported_category: str,
    raise_on_error: bool = False,
    submitted_at: str | None = None,
    recent_hashes: Iterable[str] | None = None,
    run_gates: bool = True,
    presence_mode: str | None = None,
    record_seen_hash: bool = True,
    use_seen_hashes: bool = True,
    check_duplicate_hash: bool = True,
) -> dict[str, Any]:
    """
    Track C Deliverable (Updated Multi-Gate Verification):
    Runs Gate 1 (Authenticity) -> Gate 2 (Quality) -> Gate 3 (YOLO) -> Gate 2b (Min Size) ->
    Gate 4 (Complaint Verification) -> Gate 5 (Integrity & Hashing).
    When presence_mode == 'present' and live evidence passes verification, scoring_weight = 0.05;
    otherwise scoring_weight = 0.0.
    """
    if not image_bytes:
        return {
            "action": "Accept",
            "verdict": "Not Provided",
            "detections": [],
            "reasons": [],
            "gates": None,
            "image_hash": None,
            "scoring_weight": 0.0,
            "detected_category": None,
        }

    try:
        pil_img = Image.open(io.BytesIO(image_bytes))
        rgb_img = pil_img.convert("RGB")
    except (UnidentifiedImageError, Exception):
        if raise_on_error:
            raise ValueError("Uploaded file is not a valid image.")
        return {
            "action": "Flag",
            "verdict": "Inconclusive",
            "detections": [],
            "reasons": ["invalid_image"],
            "gates": None,
            "image_hash": None,
            "scoring_weight": 0.0,
            "detected_category": None,
        }

    bgr = cv2.cvtColor(np.array(rgb_img), cv2.COLOR_RGB2BGR)
    img_area = max(bgr.shape[0] * bgr.shape[1], 1)

    auth = {"passed": True, "flags": [], "metrics": {}}
    quality = {"passed": True, "issues": [], "metrics": {}}

    if run_gates:
        # Gate 1: Authenticity (screen bezel / FFT moire / printed border / edited EXIF)
        auth = check_authenticity_gate(pil_img, bgr)

        # Gate 2: Image Quality (resolution / sharpness / brightness / contrast)
        quality = check_quality_gate(bgr)
        if not quality["passed"] and auth["passed"]:
            return {
                "action": "Retry",
                "verdict": "Inconclusive",
                "detections": [],
                "reasons": list(quality["issues"]),
                "gates": {"authenticity": auth, "quality": quality},
                "image_hash": None,
                "scoring_weight": 0.0,
                "detected_category": None,
            }

    model = get_yolo_model()
    if model is None:
        if raise_on_error:
            raise RuntimeError("YOLO image detection model is currently unavailable. Please retry.")
        return {
            "action": "Flag",
            "verdict": "Inconclusive",
            "detections": [],
            "reasons": ["yolo_model_unavailable"],
            "gates": {"authenticity": auth, "quality": quality} if run_gates else None,
            "image_hash": None,
            "scoring_weight": 0.0,
            "detected_category": None,
        }

    try:
        # Gate 3: YOLO Detection (track_c_v2_1 @ 640px with TTA)
        min_conf = min(MATCH_THRESH.values())
        result = model.predict(
            rgb_img, imgsz=640, conf=min_conf, iou=0.5, augment=True, verbose=False
        )[0]
        detections = []
        max_box_ratio = 0.0
        has_xyxy = False

        for b in result.boxes:
            label = result.names[int(b.cls[0])]
            conf = float(b.conf[0])
            if conf >= MATCH_THRESH.get(label, 0.35):
                item: dict[str, Any] = {"label": label, "confidence": round(conf, 2)}
                xyxy_attr = getattr(b, "xyxy", None)
                if xyxy_attr is not None:
                    has_xyxy = True
                    coords = xyxy_attr[0].tolist() if hasattr(xyxy_attr[0], "tolist") else list(xyxy_attr[0])
                    x1, y1, x2, y2 = coords
                    max_box_ratio = max(max_box_ratio, ((x2 - x1) * (y2 - y1)) / img_area)
                    item["bbox"] = [round(float(v), 1) for v in (x1, y1, x2, y2)]
                detections.append(item)

        detections.sort(key=lambda d: d["confidence"], reverse=True)

        # Gate 2b: Minimum incident size check (subject too tiny/far away)
        if run_gates and detections and has_xyxy and max_box_ratio < 0.01 and auth["passed"]:
            return {
                "action": "Retry",
                "verdict": "Inconclusive",
                "detections": detections,
                "reasons": ["incident_too_small_move_closer"],
                "gates": {"authenticity": auth, "quality": quality},
                "image_hash": None,
                "scoring_weight": 0.0,
                "detected_category": LABEL_TO_CATEGORY.get(detections[0]["label"]),
            }

        top_detected_cat = (
            LABEL_TO_CATEGORY.get(detections[0]["label"])
            if detections
            else None
        )

        # Gate 4: Complaint Verification (YOLO vs LLM / reported category)
        if reported_category not in LABEL_TO_CATEGORY.values() or not detections:
            verdict = "Inconclusive"
        elif any(LABEL_TO_CATEGORY.get(d["label"]) == reported_category for d in detections):
            verdict = "Visual Match"
        elif any(d["confidence"] >= CONF_MISMATCH for d in detections):
            verdict = "Mismatch"
        else:
            verdict = "Inconclusive"

        # Gate 5: Integrity (perceptual duplicate hash + EXIF timestamp freshness)
        active_hashes: set[str] | None = None
        if check_duplicate_hash:
            active_hashes = set(SEEN_HASHES) if use_seen_hashes else set()
            if recent_hashes:
                active_hashes.update(h for h in recent_hashes if h)
        integrity = check_integrity_gate(
            pil_img, bgr, submitted_at=submitted_at, recent_hashes=active_hashes
        )
        if record_seen_hash and check_duplicate_hash and integrity.get("image_hash"):
            SEEN_HASHES.add(integrity["image_hash"])

        # Final Action Routing: Accept | Retry | Flag
        reasons = list(auth["flags"]) + list(quality["issues"]) + list(integrity["flags"])
        if not auth["passed"] or not integrity["passed"] or verdict == "Mismatch":
            action = "Flag"
        elif not quality["passed"]:
            action = "Retry"
        elif verdict == "Visual Match":
            action = "Accept"
        else:
            action = "Flag"

        is_live_verified = (
            (presence_mode or "").strip().lower() == "present"
            and auth["passed"]
            and quality["passed"]
            and integrity["passed"]
            and (verdict == "Visual Match" or reported_category == "other")
        )

        return {
            "action": action,
            "verdict": verdict,
            "detections": detections,
            "reasons": reasons,
            "image_hash": integrity["image_hash"],
            "gates": {
                "authenticity": auth,
                "quality": quality,
                "integrity": integrity,
            },
            "scoring_weight": 0.05 if is_live_verified else 0.0,
            "detected_category": top_detected_cat,
        }
    except Exception as exc:
        logger.warning(f"[YOLO Evidence] Prediction failed: {exc}")
        if raise_on_error:
            raise RuntimeError(f"YOLO image detection failed: {exc}")
        return {
            "action": "Flag",
            "verdict": "Inconclusive",
            "detections": [],
            "reasons": ["yolo_prediction_error"],
            "gates": {"authenticity": auth, "quality": quality} if run_gates else None,
            "image_hash": None,
            "scoring_weight": 0.0,
            "detected_category": None,
        }
