"""
Track C Updated Image Gates re-export module for direct `app.image_gates` imports.
Authoritative implementation lives in `app.services.image_gates`.
"""
from app.services.image_gates import (  # noqa: F401
    ALL_GATE1_COCO_IDS,
    ALL_SPOOF_COCO_IDS,
    DESK_COCO_IDS,
    EDIT_SOFTWARE_TAGS,
    INDOOR_SPOOF_IDS,
    PERSON_COCO_ID,
    SCREEN_COCO_IDS,
    SPOOF_CLS_PATHS,
    check_authenticity_gate,
    check_integrity_gate,
    check_quality_gate,
    compute_dhash,
    compute_dhash_from_bytes,
    find_near_duplicate_hash,
    get_face_detector,
    get_screen_detector,
    get_spoof_classifier,
    hamming_distance,
)
