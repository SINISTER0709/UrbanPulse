import io
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from PIL import Image, UnidentifiedImageError
from ultralytics import YOLO

from app.image_gates import (
    check_authenticity_gate,
    check_integrity_gate,
    check_quality_gate,
)

router = APIRouter(prefix="/api/evidence", tags=["Track C - Image Evidence"])
WEIGHTS_PATH = Path("weights/best.pt")

LABEL_TO_CATEGORY = {
    "pothole":     "road_damage",
    "litter":      "garbage_sanitation",
    "streetlight": "streetlight_electrical",
    "water_leak":  "water_supply",
    "flooding":    "drainage_flooding",
}

# Calibrated thresholds for track_c_v2_1 (yolo11s @ 640px)
MATCH_THRESH = {
    "pothole":     0.30,
    "litter":      0.35,
    "streetlight": 0.35,
    "water_leak":  0.25,
    "flooding":    0.40,
}
MIN_CONF = min(MATCH_THRESH.values())
CONF_MISMATCH = 0.55

# In-memory hash store (replace with PostgreSQL image_evidence.image_hash in Track E1)
SEEN_HASHES: set[str] = set()


@lru_cache(maxsize=1)
def get_model() -> YOLO:
    return YOLO(str(WEIGHTS_PATH))


@router.post("/analyze")
async def analyze_evidence(
    reported_category: str = Form(...),
    submitted_at: str | None = Form(default=None),
    image: UploadFile | None = File(default=None),
):
    if image is None or not image.filename:
        return {
            "action": "Accept",
            "verdict": "Not Provided",
            "detections": [],
            "reasons": [],
            "scoring_weight": 0.0,
        }

    raw_bytes = await image.read()
    try:
        pil_img = Image.open(io.BytesIO(raw_bytes))
        rgb_img = pil_img.convert("RGB")
    except UnidentifiedImageError:
        raise HTTPException(status_code=400, detail="Uploaded file is not a valid image.")

    bgr = cv2.cvtColor(np.array(rgb_img), cv2.COLOR_RGB2BGR)
    img_area = bgr.shape[0] * bgr.shape[1]

    # Gate 1: Authenticity (screen / printed photo / edited)
    auth = check_authenticity_gate(pil_img, bgr)

    # Gate 2: Image Quality (blur / brightness / resolution / contrast)
    quality = check_quality_gate(bgr)
    if not quality["passed"] and auth["passed"]:
        return {
            "action": "Retry",
            "verdict": "Inconclusive",
            "detections": [],
            "reasons": quality["issues"],
            "gates": {"authenticity": auth, "quality": quality},
            "scoring_weight": 0.0,
        }

    # Gate 3: YOLO Detection (track_c_v2_1 @ 640px with TTA)
    result = get_model().predict(
        rgb_img, imgsz=640, conf=MIN_CONF, iou=0.5, augment=True, verbose=False
    )[0]
    detections = []
    max_box_ratio = 0.0
    for b in result.boxes:
        label = result.names[int(b.cls[0])]
        conf = float(b.conf[0])
        if conf >= MATCH_THRESH.get(label, 0.35):
            x1, y1, x2, y2 = b.xyxy[0].tolist()
            max_box_ratio = max(max_box_ratio, ((x2 - x1) * (y2 - y1)) / img_area)
            detections.append({
                "label": label,
                "confidence": round(conf, 2),
                "bbox": [round(v, 1) for v in (x1, y1, x2, y2)],
            })
    detections.sort(key=lambda d: d["confidence"], reverse=True)

    # Gate 2b: Minimum incident size check (subject too tiny/far away)
    if detections and max_box_ratio < 0.01 and auth["passed"]:
        return {
            "action": "Retry",
            "verdict": "Inconclusive",
            "detections": detections,
            "reasons": ["incident_too_small_move_closer"],
            "gates": {"authenticity": auth, "quality": quality},
            "scoring_weight": 0.0,
        }

    # Gate 4: Complaint Verification (YOLO vs reported/LLM category)
    if reported_category not in LABEL_TO_CATEGORY.values() or not detections:
        verdict = "Inconclusive"
    elif any(LABEL_TO_CATEGORY[d["label"]] == reported_category for d in detections):
        verdict = "Visual Match"
    elif any(d["confidence"] >= CONF_MISMATCH for d in detections):
        verdict = "Mismatch"
    else:
        verdict = "Inconclusive"

    # Gate 5: Integrity (duplicate perceptual hash + EXIF timestamp)
    integrity = check_integrity_gate(
        pil_img, bgr, submitted_at=submitted_at, recent_hashes=SEEN_HASHES
    )
    SEEN_HASHES.add(integrity["image_hash"])

    # Final Action Routing: Accept | Retry | Flag
    reasons = auth["flags"] + quality["issues"] + integrity["flags"]
    if not auth["passed"] or not integrity["passed"] or verdict == "Mismatch":
        action = "Flag"
    elif not quality["passed"]:
        action = "Retry"
    elif verdict == "Visual Match":
        action = "Accept"
    else:
        action = "Flag"

    return {
        "action": action,
        "verdict": verdict,
        "detections": detections,
        "reasons": reasons,
        "image_hash": integrity["image_hash"],
        "gates": {"authenticity": auth, "quality": quality, "integrity": integrity},
        "scoring_weight": 0.0,
    }