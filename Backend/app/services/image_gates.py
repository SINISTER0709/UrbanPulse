import io
import logging
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any, Iterable

import cv2
import numpy as np
from PIL import ExifTags, Image
from ultralytics import YOLO

logger = logging.getLogger(__name__)

SPOOF_CLS_PATHS = [
    Path("other_tracks/track_c_updated/weights/spoof_cls.pt"),
    Path("../other_tracks/track_c_updated/weights/spoof_cls.pt"),
    Path("C:/vs/URBANPULSE/other_tracks/track_c_updated/weights/spoof_cls.pt"),
]

# Stock COCO classes for Gate 1 anti-spoofing & non-civic scene filtering
SCREEN_COCO_IDS = {62: "tv", 63: "laptop", 67: "cell phone"}
DESK_COCO_IDS = {64: "mouse", 66: "keyboard"}
INDOOR_SPOOF_IDS = {
    59: "bed",
    64: "mouse",
    65: "remote",
    66: "keyboard",
    68: "microwave",
    69: "oven",
    72: "refrigerator",
    78: "hair drier",
    79: "toothbrush",
}
PERSON_COCO_ID = 0
ALL_GATE1_COCO_IDS = [PERSON_COCO_ID] + list(SCREEN_COCO_IDS.keys()) + list(INDOOR_SPOOF_IDS.keys())
ALL_SPOOF_COCO_IDS = ALL_GATE1_COCO_IDS
EDIT_SOFTWARE_TAGS = ("photoshop", "gimp", "snapseed", "lightroom", "canva", "screenshot")

SCREEN_DETECTOR_PATHS = [
    Path("yolo11m.pt"),
    Path("Backend/yolo11m.pt"),
    Path("../Backend/yolo11m.pt"),
    Path("C:/vs/URBANPULSE/Backend/yolo11m.pt"),
    Path("other_tracks/track_c_updated/weights/yolo11m.pt"),
    Path("../other_tracks/track_c_updated/weights/yolo11m.pt"),
    Path("C:/vs/URBANPULSE/other_tracks/track_c_updated/weights/yolo11m.pt"),
]

FALLBACK_SCREEN_DETECTOR_PATHS = [
    Path("yolo11n.pt"),
    Path("Backend/yolo11n.pt"),
    Path("../Backend/yolo11n.pt"),
    Path("C:/vs/URBANPULSE/Backend/yolo11n.pt"),
]


@lru_cache(maxsize=1)
def get_screen_detector() -> YOLO | None:
    """
    Stock COCO yolo11m (~40 MB) — detects lit phones, indoor furniture, and close-up people.
    Tries local paths first, auto-downloads yolo11m.pt if online, and falls back to local
    yolo11n.pt or None cleanly if offline.
    """
    for path in SCREEN_DETECTOR_PATHS:
        if path.exists():
            try:
                return YOLO(str(path))
            except Exception as exc:
                logger.warning(f"[ImageGates] Failed to load screen detector from {path}: {exc}")

    try:
        return YOLO("yolo11m.pt")
    except Exception as exc:
        logger.warning(f"[ImageGates] yolo11m.pt unavailable offline ({exc}); trying fallback yolo11n.pt")

    for path in FALLBACK_SCREEN_DETECTOR_PATHS:
        if path.exists():
            try:
                return YOLO(str(path))
            except Exception as fb_exc:
                logger.warning(f"[ImageGates] Fallback yolo11n.pt load failed at {path}: {fb_exc}")
    return None


@lru_cache(maxsize=1)
def get_spoof_classifier() -> YOLO | None:
    """Custom ~3 MB real-vs-spoof classifier for 80-100% zoomed-in screens."""
    for path in SPOOF_CLS_PATHS:
        if path.exists():
            try:
                return YOLO(str(path))
            except Exception as exc:
                logger.warning(f"[ImageGates] Failed to load spoof classifier from {path}: {exc}")
    return None


@lru_cache(maxsize=1)
def get_face_detector() -> Any:
    """Built-in OpenCV Haar frontal face detector (if supported by installed cv2 build)."""
    cascade_cls = getattr(cv2, "CascadeClassifier", None)
    haar_dir = getattr(getattr(cv2, "data", None), "haarcascades", None)
    if cascade_cls is None or not haar_dir:
        return None
    xml_path = Path(haar_dir) / "haarcascade_frontalface_default.xml"
    if not xml_path.exists():
        return None
    try:
        return cascade_cls(str(xml_path))
    except Exception as exc:
        logger.warning(f"[ImageGates] Failed to initialize Haar face detector: {exc}")
        return None


def _patch_sharpness(gray: np.ndarray, target_width: int = 640) -> float:
    """75th-percentile Laplacian variance on a 4x4 grid normalized to 640px width."""
    h, w = gray.shape[:2]
    if w > target_width:
        scale = target_width / w
        gray = cv2.resize(gray, (target_width, max(1, int(h * scale))), interpolation=cv2.INTER_AREA)

    gh, gw = gray.shape[:2]
    ph, pw = max(1, gh // 4), max(1, gw // 4)
    variances = []
    for r in range(4):
        for c in range(4):
            patch = gray[r * ph : (r + 1) * ph, c * pw : (c + 1) * pw]
            if patch.size:
                variances.append(float(cv2.Laplacian(patch, cv2.CV_64F).var()))
    return float(np.percentile(variances, 75)) if variances else 0.0


def check_quality_gate(bgr: np.ndarray) -> dict:
    """Gate 2: Detects truly blurry, dark, overexposed, low-res, or low-contrast images."""
    h, w = bgr.shape[:2]
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)

    sharpness = _patch_sharpness(gray)
    brightness = float(gray.mean())
    contrast = float(gray.std())

    issues = []
    if min(h, w) < 360:
        issues.append(f"low_resolution ({w}x{h}, min 360px)")
    if sharpness < 35.0:
        issues.append(f"blurry_image (sharpness={sharpness:.1f})")
    if brightness < 30.0:
        issues.append(f"too_dark (brightness={brightness:.1f})")
    elif brightness > 235.0:
        issues.append(f"overexposed (brightness={brightness:.1f})")
    if contrast < 18.0:
        issues.append(f"low_visibility (contrast={contrast:.1f})")

    return {
        "passed": len(issues) == 0,
        "issues": issues,
        "metrics": {
            "resolution": f"{w}x{h}",
            "sharpness": round(sharpness, 1),
            "brightness": round(brightness, 1),
            "contrast": round(contrast, 1),
        },
    }


def _moire_spike_score(gray: np.ndarray) -> float:
    """2D FFT moiré check on a native-resolution 512x512 center crop."""
    h, w = gray.shape[:2]
    crop_size = 512
    if h >= crop_size and w >= crop_size:
        y0, x0 = (h - crop_size) // 2, (w - crop_size) // 2
        roi = gray[y0 : y0 + crop_size, x0 : x0 + crop_size].astype(np.float32)
    else:
        roi = cv2.resize(gray, (crop_size, crop_size)).astype(np.float32)

    win = np.outer(np.hanning(crop_size), np.hanning(crop_size)).astype(np.float32)
    roi = (roi - roi.mean()) * win

    mag = np.log1p(np.abs(np.fft.fftshift(np.fft.fft2(roi))))
    c = crop_size // 2
    mag[c - 20 : c + 20, c - 20 : c + 20] = 0

    nonzero = mag[mag > 0]
    median = float(np.median(nonzero)) if nonzero.size else 1.0
    peak = float(np.percentile(nonzero, 99.95)) if nonzero.size else 0.0
    return round(peak / max(median, 1e-5), 2)


def _has_backlit_screen_region(bgr: np.ndarray) -> bool:
    """Detects a bright rectangular display inset inside a darker bezel/letterbox border."""
    h, w = bgr.shape[:2]
    scale = 640 / max(h, w)
    small = cv2.resize(bgr, (int(w * scale), int(h * scale))) if scale < 1.0 else bgr
    sh, sw = small.shape[:2]
    img_area = max(sh * sw, 1)

    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)

    _, th_otsu = cv2.threshold(blurred, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    _, th_fixed = cv2.threshold(blurred, 95, 255, cv2.THRESH_BINARY)

    kernel = np.ones((7, 7), np.uint8)
    for mask in (th_otsu, th_fixed):
        closed = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
        contours, _ = cv2.findContours(closed, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        for cnt in sorted(contours, key=cv2.contourArea, reverse=True)[:5]:
            area = cv2.contourArea(cnt)
            area_ratio = area / img_area
            if not (0.10 <= area_ratio <= 0.85):
                continue

            x, y, bw, bh = cv2.boundingRect(cnt)
            inset_sides = sum([
                x > sw * 0.03,
                y > sh * 0.03,
                (x + bw) < sw * 0.97,
                (y + bh) < sh * 0.97,
            ])
            if inset_sides < 3:
                continue

            (_, _), (rw, rh), _ = cv2.minAreaRect(cnt)
            rect_area = rw * rh
            if rect_area <= 0 or (area / rect_area) < 0.80:
                continue

            cnt_mask = np.zeros((sh, sw), dtype=np.uint8)
            cv2.drawContours(cnt_mask, [cnt], -1, 255, -1)
            ring = cv2.dilate(cnt_mask, np.ones((19, 19), np.uint8)) - cnt_mask
            ring_pixels = gray[ring > 0]
            inside_pixels = gray[cnt_mask > 0]
            if ring_pixels.size == 0 or inside_pixels.size == 0:
                continue

            dark_bezel_ratio = float(np.mean(ring_pixels < 65))
            contrast_drop = float(inside_pixels.mean() - ring_pixels.mean())
            if dark_bezel_ratio >= 0.45 and contrast_drop >= 30.0:
                return True
    return False


def _has_letterbox_or_bezel_strip(gray: np.ndarray) -> bool:
    """Flags uniform black letterbox/bezel bands along frame edges (80-95% zoomed screens)."""
    h, w = gray.shape
    strips = [
        gray[: max(1, int(h * 0.08)), :],
        gray[int(h * 0.92) :, :],
        gray[:, : max(1, int(w * 0.08))],
        gray[:, int(w * 0.92) :],
    ]
    dark_uniform = sum(1 for s in strips if s.size and s.mean() < 28.0 and s.std() < 14.0)
    center = gray[int(h * 0.2) : int(h * 0.8), int(w * 0.2) : int(w * 0.8)]
    center_bright = bool(center.size and center.mean() > 75.0)
    return dark_uniform >= 2 and center_bright


def _has_screen_or_photo_bezel(bgr: np.ndarray) -> bool:
    """Detects dark-edged rectangular borders (printed photos or dark/off screens)."""
    h, w = bgr.shape[:2]
    scale = 640 / max(h, w)
    small = cv2.resize(bgr, (int(w * scale), int(h * scale))) if scale < 1.0 else bgr
    sh, sw = small.shape[:2]
    img_area = max(sh * sw, 1)

    gray = cv2.GaussianBlur(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY), (5, 5), 0)
    edges = cv2.Canny(gray, 40, 120)
    edges = cv2.dilate(edges, np.ones((3, 3), np.uint8), iterations=2)
    contours, _ = cv2.findContours(edges, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)

    for cnt in sorted(contours, key=cv2.contourArea, reverse=True)[:10]:
        area_ratio = cv2.contourArea(cnt) / img_area
        if not (0.18 <= area_ratio <= 0.94):
            continue
        peri = cv2.arcLength(cnt, True)
        approx = cv2.approxPolyDP(cnt, 0.025 * peri, True)
        if len(approx) == 4 and cv2.isContourConvex(approx):
            x, y, bw, bh = cv2.boundingRect(approx)
            if x > 4 or y > 4 or (x + bw) < sw - 4 or (y + bh) < sh - 4:
                return True
    return False


def _has_closeup_face(gray: np.ndarray) -> bool:
    """Detects selfies / close-up human faces."""
    cascade = get_face_detector()
    if cascade is None or cascade.empty():
        return False
    h, w = gray.shape[:2]
    scale = 640 / max(h, w)
    small = cv2.resize(gray, (int(w * scale), int(h * scale))) if scale < 1.0 else gray
    sh, sw = small.shape[:2]
    faces = cascade.detectMultiScale(small, scaleFactor=1.15, minNeighbors=5, minSize=(48, 48))
    return any((fw * fh) / max(sh * sw, 1) >= 0.025 for (_, _, fw, fh) in faces)


def _extract_exif(pil_img: Image.Image) -> dict:
    try:
        raw = pil_img.getexif()
    except Exception:
        return {}
    if not raw:
        return {}
    return {ExifTags.TAGS.get(k, str(k)): v for k, v in raw.items()}


def check_authenticity_gate(pil_img: Image.Image, bgr: np.ndarray) -> dict:
    """Gate 1: Flags lit/zoomed screens, printed photos, selfies/faces, and indoor non-civic scenes."""
    flags = []
    h, w = bgr.shape[:2]
    img_area = max(h * w, 1)
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)

    # 1a. Stock COCO yolo11m: screens, indoor furniture, and dominant close-up person
    detector = get_screen_detector()
    if detector is not None:
        try:
            coco_res = detector.predict(
                pil_img, classes=ALL_GATE1_COCO_IDS, conf=0.15, verbose=False
            )[0]
            for b in coco_res.boxes:
                cls_id = int(b.cls[0])
                conf = float(b.conf[0])
                x1, y1, x2, y2 = b.xyxy[0].tolist()
                area_ratio = ((x2 - x1) * (y2 - y1)) / img_area

                if cls_id in SCREEN_COCO_IDS and area_ratio >= 0.06:
                    flags.append(f"screen_capture_detected ({SCREEN_COCO_IDS[cls_id]}, conf={conf:.2f})")
                    break
                if cls_id in INDOOR_SPOOF_IDS and conf >= 0.30:
                    flags.append(f"indoor_non_civic_object ({INDOOR_SPOOF_IDS[cls_id]}, conf={conf:.2f})")
                    break
                if cls_id == PERSON_COCO_ID and conf >= 0.40 and area_ratio >= 0.30:
                    flags.append(f"closeup_person_in_frame (area={area_ratio:.0%})")
                    break
        except Exception as exc:
            logger.warning(f"[ImageGates] Screen detector prediction failed: {exc}")

    # 1b. Lit backlit screen rectangle + letterbox bezel strip checks
    if _has_backlit_screen_region(bgr):
        flags.append("backlit_screen_rectangle_detected")
    if _has_letterbox_or_bezel_strip(gray):
        flags.append("screen_letterbox_bezel_detected")

    # 1c. Moiré pixel-grid check
    moire_score = _moire_spike_score(gray)
    if moire_score >= 2.35:
        flags.append(f"screen_moire_pattern (score={moire_score})")

    # 1d. Printed photo / dark bezel border check
    if _has_screen_or_photo_bezel(bgr):
        flags.append("screen_or_printed_frame_detected")

    # 1e. Close-up face / selfie check
    if _has_closeup_face(gray):
        flags.append("face_or_selfie_detected")

    # 1f. EXIF editing software check
    exif = _extract_exif(pil_img)
    software = str(exif.get("Software", "")).lower()
    if any(tag in software for tag in EDIT_SOFTWARE_TAGS):
        flags.append(f"edited_image_software ({exif.get('Software')})")

    # 1g. Learned real-vs-spoof classifier (weights/spoof_cls.pt)
    spoof_prob = None
    spoof_cls = get_spoof_classifier()
    if spoof_cls is not None:
        try:
            cls_res = spoof_cls.predict(pil_img, imgsz=224, verbose=False)[0]
            spoof_idx = next((k for k, v in cls_res.names.items() if v == "spoof"), None)
            if spoof_idx is not None:
                spoof_prob = round(float(cls_res.probs.data[spoof_idx]), 3)
                if spoof_prob >= 0.65:
                    flags.append(f"screen_or_print_spoof_detected (prob={spoof_prob:.2f})")
        except Exception as exc:
            logger.warning(f"[ImageGates] Spoof classifier prediction failed: {exc}")

    return {
        "passed": len(flags) == 0,
        "flags": flags,
        "metrics": {
            "moire_score": moire_score,
            "spoof_prob": spoof_prob,
            "has_exif": bool(exif),
            "screen_detector_loaded": detector is not None,
        },
    }


def compute_dhash(bgr: np.ndarray, hash_size: int = 8) -> str:
    """Gate 5: 64-bit perceptual difference hash to catch reused/duplicate photos."""
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    resized = cv2.resize(gray, (hash_size + 1, hash_size))
    diff = resized[:, 1:] > resized[:, :-1]
    return f"{int(''.join('1' if v else '0' for v in diff.flatten()), 2):016x}"


def compute_dhash_from_bytes(image_bytes: bytes) -> str | None:
    """Helper to decode image bytes and compute its 64-bit perceptual difference hash."""
    try:
        pil_img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
        bgr = cv2.cvtColor(np.array(pil_img), cv2.COLOR_RGB2BGR)
        return compute_dhash(bgr)
    except Exception as exc:
        logger.warning(f"[ImageGates] Failed to compute perceptual hash: {exc}")
        return None


def hamming_distance(hex_a: str, hex_b: str) -> int:
    return (int(hex_a, 16) ^ int(hex_b, 16)).bit_count()


def find_near_duplicate_hash(img_hash: str, recent_hashes: Iterable[str], max_distance: int = 5) -> str | None:
    for existing in recent_hashes:
        if not existing:
            continue
        try:
            if hamming_distance(img_hash, existing) <= max_distance:
                return existing
        except ValueError:
            continue
    return None


def check_integrity_gate(
    pil_img: Image.Image,
    bgr: np.ndarray,
    submitted_at: str | None = None,
    recent_hashes: Iterable[str] | None = None,
) -> dict:
    """Gate 5: Duplicate perceptual hash + EXIF timestamp freshness check."""
    flags = []
    img_hash = compute_dhash(bgr)

    # Near-duplicate photo check (Hamming distance <= 5 catches re-compressed/cropped duplicates)
    if recent_hashes and find_near_duplicate_hash(img_hash, recent_hashes, max_distance=5) is not None:
        flags.append("duplicate_photo_reused")

    # Timestamp freshness check (flags old gallery photos > 24h older than submission)
    exif = _extract_exif(pil_img)
    dt_raw = exif.get("DateTimeOriginal") or exif.get("DateTime")
    if dt_raw and submitted_at:
        try:
            photo_dt = datetime.strptime(str(dt_raw), "%Y:%m:%d %H:%M:%S").replace(tzinfo=timezone.utc)
            sub_dt = datetime.fromisoformat(submitted_at.replace("Z", "+00:00"))
            if sub_dt.tzinfo is None:
                sub_dt = sub_dt.replace(tzinfo=timezone.utc)
            age_hours = abs((sub_dt - photo_dt).total_seconds()) / 3600.0
            if age_hours > 24.0:
                flags.append(f"stale_photo_timestamp ({age_hours:.1f}h old)")
        except ValueError:
            pass

    return {"passed": len(flags) == 0, "flags": flags, "image_hash": img_hash}
