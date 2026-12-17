import logging
import math
import os
import tempfile
import time
from pathlib import Path
from typing import Any

import cv2
import numpy as np

logger = logging.getLogger("urbanpulse.frame_extractor")

LABEL_TO_CATEGORY = {
    "pothole": "road_damage",
    "litter": "garbage_sanitation",
    "streetlight": "streetlight_electrical",
    "water_leak": "water_supply",
    "flooding": "drainage_flooding",
}

MATCH_THRESH = {
    "pothole": 0.30,
    "litter": 0.35,
    "streetlight": 0.35,
    "water_leak": 0.25,
    "flooding": 0.40,
}
MIN_CONF = min(MATCH_THRESH.values())


def patch_sharpness(gray: np.ndarray, target_width: int = 640) -> float:
    """75th-percentile Laplacian variance on a 4x4 grid so smooth sky/asphalt doesn't look blurry."""
    h, w = gray.shape[:2]
    if w > target_width:
        gray = cv2.resize(
            gray, (target_width, max(1, int(h * target_width / w))), interpolation=cv2.INTER_AREA
        )
    gh, gw = gray.shape[:2]
    ph, pw = max(1, gh // 4), max(1, gw // 4)
    vals = [
        float(cv2.Laplacian(gray[r * ph : (r + 1) * ph, c * pw : (c + 1) * pw], cv2.CV_64F).var())
        for r in range(4)
        for c in range(4)
    ]
    return float(np.percentile(vals, 75)) if vals else 0.0


def compute_dhash(bgr: np.ndarray, hash_size: int = 8) -> str:
    """64-bit perceptual hash used to avoid picking near-identical consecutive frames."""
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    resized = cv2.resize(gray, (hash_size + 1, hash_size))
    diff = resized[:, 1:] > resized[:, :-1]
    return f"{int(''.join('1' if v else '0' for v in diff.flatten()), 2):016x}"


def hamming_distance(hex_a: str, hex_b: str) -> int:
    return (int(hex_a, 16) ^ int(hex_b, 16)).bit_count()


def resize_for_gemini(bgr: np.ndarray, max_side: int = 768) -> np.ndarray:
    """Caps longest side at 768px to keep Gemini API tiling and token cost minimal."""
    h, w = bgr.shape[:2]
    if max(h, w) <= max_side:
        return bgr
    scale = max_side / max(h, w)
    return cv2.resize(
        bgr, (max(1, int(w * scale)), max(1, int(h * scale))), interpolation=cv2.INTER_AREA
    )


def encode_jpeg(bgr: np.ndarray, quality: int = 82) -> bytes:
    ok, buf = cv2.imencode(".jpg", bgr, [int(cv2.IMWRITE_JPEG_QUALITY), quality])
    if not ok:
        raise RuntimeError("JPEG encoding failed.")
    return buf.tobytes()


def _safe_fps(raw_fps: float) -> float:
    if raw_fps and math.isfinite(raw_fps) and 1.0 <= raw_fps <= 120.0:
        return float(raw_fps)
    return 30.0


def _read_candidates_sequential(
    cap: cv2.VideoCapture,
    fps: float,
    max_duration_sec: float,
    bucket_sec: float,
    min_sharpness: float,
) -> tuple[list[dict[str, Any]], int, float]:
    """Sequential fallback for browser MediaRecorder streams lacking reliable frame-count headers."""
    buckets: dict[int, dict[str, Any]] = {}
    fallback_buckets: dict[int, dict[str, Any]] = {}
    f_idx = 0
    last_t = 0.0
    max_frames_cap = int(max_duration_sec * fps * 2) + 30

    while f_idx < max_frames_cap:
        ok, bgr = cap.read()
        if not ok or bgr is None:
            break

        pos_msec = cap.get(cv2.CAP_PROP_POS_MSEC)
        t_sec = (pos_msec / 1000.0) if (pos_msec and math.isfinite(pos_msec) and pos_msec >= 0) else (f_idx / fps)
        if t_sec > max_duration_sec:
            break
        last_t = max(last_t, t_sec)

        # Sample roughly every ~4 frames (~150-200ms) for efficiency
        if f_idx % max(1, int(round(fps * bucket_sec / 3))) == 0 or f_idx == 0:
            gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
            sharp = patch_sharpness(gray)
            bright = float(gray.mean())
            b_idx = int(t_sec / bucket_sec)
            cand = {
                "frame_index": f_idx,
                "timestamp_sec": round(t_sec, 2),
                "sharpness": round(sharp, 1),
                "brightness": round(bright, 1),
                "bgr": bgr,
            }
            if 20.0 <= bright <= 245.0:
                prev_fb = fallback_buckets.get(b_idx)
                if prev_fb is None or sharp > prev_fb["sharpness"]:
                    fallback_buckets[b_idx] = cand
                if sharp >= min_sharpness:
                    prev = buckets.get(b_idx)
                    if prev is None or sharp > prev["sharpness"]:
                        buckets[b_idx] = cand
        f_idx += 1

    chosen = [buckets[k] for k in sorted(buckets)]
    if not chosen and fallback_buckets:
        chosen = [fallback_buckets[k] for k in sorted(fallback_buckets)]
    return chosen, len(fallback_buckets) or (int(last_t / bucket_sec) + 1), max(last_t, f_idx / fps)


def sample_sharp_candidates(
    video_path: str | Path,
    max_duration_sec: float = 10.0,
    bucket_sec: float = 0.5,
    checks_per_bucket: int = 3,
    min_sharpness: float = 25.0,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Reads up to `max_duration_sec` and keeps the sharpest frame in every 0.5s bucket."""
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise ValueError(f"Could not open video: {video_path}")

    try:
        fps = _safe_fps(cap.get(cv2.CAP_PROP_FPS))
        raw_count = cap.get(cv2.CAP_PROP_FRAME_COUNT)
        total_frames = int(raw_count) if (raw_count and math.isfinite(raw_count) and 0 < raw_count < 100000) else 0

        if total_frames > 0:
            raw_duration = total_frames / fps
            effective_duration = min(raw_duration, max_duration_sec)
            max_frame_idx = int(effective_duration * fps)
            bucket_frames = max(1, int(round(fps * bucket_sec)))
            step = max(1, bucket_frames // checks_per_bucket)

            candidates: list[dict[str, Any]] = []
            fallback_candidates: list[dict[str, Any]] = []
            bucket_idx = 0
            while True:
                start_f = bucket_idx * bucket_frames
                if start_f >= max_frame_idx:
                    break
                end_f = min(start_f + bucket_frames, max_frame_idx)

                best_in_bucket = None
                for f_idx in range(start_f, end_f, step):
                    cap.set(cv2.CAP_PROP_POS_FRAMES, f_idx)
                    ok, bgr = cap.read()
                    if not ok or bgr is None:
                        continue

                    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
                    sharp = patch_sharpness(gray)
                    bright = float(gray.mean())
                    if bright < 20.0 or bright > 245.0:
                        continue

                    if best_in_bucket is None or sharp > best_in_bucket["sharpness"]:
                        best_in_bucket = {
                            "frame_index": f_idx,
                            "timestamp_sec": round(f_idx / fps, 2),
                            "sharpness": round(sharp, 1),
                            "brightness": round(bright, 1),
                            "bgr": bgr,
                        }

                if best_in_bucket is not None:
                    fallback_candidates.append(best_in_bucket)
                    if best_in_bucket["sharpness"] >= min_sharpness:
                        candidates.append(best_in_bucket)
                bucket_idx += 1

            # If random seek yielded nothing (common for some container codecs), rewind and scan sequentially
            if not fallback_candidates:
                cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                seq_cands, seq_buckets, seq_dur = _read_candidates_sequential(
                    cap, fps, max_duration_sec, bucket_sec, min_sharpness
                )
                candidates = seq_cands
                bucket_idx = seq_buckets
                raw_duration = seq_dur
                effective_duration = min(raw_duration, max_duration_sec)
            elif not candidates:
                candidates = fallback_candidates
        else:
            candidates, bucket_idx, raw_duration = _read_candidates_sequential(
                cap, fps, max_duration_sec, bucket_sec, min_sharpness
            )
            effective_duration = min(raw_duration, max_duration_sec)
    finally:
        cap.release()

    meta = {
        "fps": round(fps, 2),
        "video_duration_sec": round(raw_duration, 2),
        "analyzed_duration_sec": round(effective_duration, 2),
        "buckets_sampled": bucket_idx,
        "sharp_candidates": len(candidates),
    }
    return candidates, meta


def _parse_boxes(res: Any, img_area: int) -> tuple[list[dict[str, Any]], float]:
    dets = []
    max_box_ratio = 0.0
    for b in getattr(res, "boxes", []) or []:
        lbl = res.names[int(b.cls[0])]
        conf = float(b.conf[0])
        if conf >= MATCH_THRESH.get(lbl, 0.35) and lbl in LABEL_TO_CATEGORY:
            x1, y1, x2, y2 = b.xyxy[0].tolist()
            max_box_ratio = max(max_box_ratio, ((x2 - x1) * (y2 - y1)) / max(1, img_area))
            dets.append({
                "problem_type": lbl,
                "mapped_category": LABEL_TO_CATEGORY[lbl],
                "confidence": round(conf, 3),
                "bbox": [round(v, 1) for v in (x1, y1, x2, y2)],
            })
    dets.sort(key=lambda d: d["confidence"], reverse=True)
    return dets, max_box_ratio


def extract_six_frames_for_gemini(
    video_path: str | Path,
    target_frames: int = 6,
    max_duration_sec: float = 10.0,
    min_time_gap_sec: float = 1.2,
    min_hash_distance: int = 8,
    batch_size: int = 8,
    use_yolo: bool = True,
) -> dict[str, Any]:
    """
    Ports the Frame_extraction notebook's sharpness + YOLO + diversity sampling logic
    to extract up to 6 clean 768px JPEG frames in memory for Gemini multimodal analysis.
    """
    t0 = time.perf_counter()

    candidates, meta = sample_sharp_candidates(
        video_path=video_path, max_duration_sec=max_duration_sec
    )
    if not candidates:
        return {
            "status": "no_usable_frames",
            "video_meta": meta,
            "frames": [],
            "representative_jpeg_bytes": None,
            "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
        }

    for cand in candidates:
        cand["dhash"] = compute_dhash(cand["bgr"])
        cand["detections"] = []

    scored_with_dets: list[dict[str, Any]] = []
    if use_yolo:
        try:
            from app.services.yolo_evidence import get_yolo_model

            civic_model = get_yolo_model()
            if civic_model is not None:
                rgb_list = [cv2.cvtColor(c["bgr"], cv2.COLOR_BGR2RGB) for c in candidates]
                scan_results = []
                for i in range(0, len(rgb_list), batch_size):
                    chunk = rgb_list[i : i + batch_size]
                    scan_results.extend(
                        civic_model.predict(
                            chunk, imgsz=640, conf=MIN_CONF, iou=0.5, augment=False, verbose=False
                        )
                    )
                for cand, res in zip(candidates, scan_results):
                    h, w = cand["bgr"].shape[:2]
                    dets, max_box_ratio = _parse_boxes(res, h * w)
                    cand["detections"] = dets
                    if dets:
                        top_conf = dets[0]["confidence"]
                        sharp_norm = min(cand["sharpness"] / 200.0, 1.0)
                        size_bonus = min(max_box_ratio / 0.15, 1.0)
                        cand["rank_score"] = round(
                            0.75 * top_conf + 0.15 * sharp_norm + 0.10 * size_bonus, 4
                        )
                        scored_with_dets.append(cand)
        except Exception as exc:
            logger.debug(f"[FrameExtractor] YOLO scoring skipped, using sharp evenly-spaced fallback: {exc}")

    selected: list[dict[str, Any]] = []
    if scored_with_dets:
        scored_with_dets.sort(key=lambda c: c["rank_score"], reverse=True)
        for cand in scored_with_dets:
            if len(selected) >= target_frames:
                break
            too_close = any(abs(cand["timestamp_sec"] - s["timestamp_sec"]) < min_time_gap_sec for s in selected)
            too_similar = any(hamming_distance(cand["dhash"], s["dhash"]) < min_hash_distance for s in selected)
            if not too_close and not too_similar:
                selected.append(cand)

        if len(selected) < target_frames:
            chosen_ids = {s["frame_index"] for s in selected}
            for cand in scored_with_dets:
                if len(selected) >= target_frames:
                    break
                if cand["frame_index"] not in chosen_ids:
                    if not any(hamming_distance(cand["dhash"], s["dhash"]) < 4 for s in selected):
                        selected.append(cand)
                        chosen_ids.add(cand["frame_index"])

    # Fill up to `target_frames` (6) with evenly-spaced sharpest candidates when needed
    if len(selected) < min(target_frames, len(candidates)):
        chosen_ids = {s["frame_index"] for s in selected}
        idxs = np.linspace(0, len(candidates) - 1, num=min(target_frames, len(candidates)), dtype=int)
        for idx in dict.fromkeys(idxs):
            if len(selected) >= target_frames:
                break
            cand = candidates[idx]
            if cand["frame_index"] not in chosen_ids:
                selected.append(cand)
                chosen_ids.add(cand["frame_index"])
        # Last pass if duplicate timestamps overlapped linspaced indices
        for cand in candidates:
            if len(selected) >= target_frames:
                break
            if cand["frame_index"] not in chosen_ids:
                selected.append(cand)
                chosen_ids.add(cand["frame_index"])

    selected.sort(key=lambda c: c["timestamp_sec"])

    frames_out: list[dict[str, Any]] = []
    best_preview_bytes: bytes | None = None
    best_preview_rank = -1.0

    for rank, cand in enumerate(selected, start=1):
        clean_768 = resize_for_gemini(cand["bgr"], max_side=768)
        jpg_bytes = encode_jpeg(clean_768, quality=82)
        dets = cand.get("detections") or []
        top_det = dets[0] if dets else None
        score_for_rep = float(cand.get("rank_score", cand["sharpness"] / 1000.0))
        if best_preview_bytes is None or score_for_rep > best_preview_rank:
            best_preview_bytes = jpg_bytes
            best_preview_rank = score_for_rep

        frames_out.append({
            "rank": rank,
            "frame_index": cand["frame_index"],
            "timestamp_sec": cand["timestamp_sec"],
            "sharpness": cand["sharpness"],
            "payload_kb": round(len(jpg_bytes) / 1024.0, 1),
            "jpeg_bytes": jpg_bytes,
            "problem_type": top_det["problem_type"] if top_det else "none_detected",
            "confidence": top_det["confidence"] if top_det else 0.0,
        })

    return {
        "status": "detections_found" if scored_with_dets else "no_yolo_detections_fallback",
        "video_meta": meta,
        "frames": frames_out,
        "representative_jpeg_bytes": best_preview_bytes,
        "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
    }


def extract_frames_from_video_bytes(
    video_bytes: bytes,
    suffix: str = ".webm",
    target_frames: int = 6,
    max_duration_sec: float = 10.0,
    use_yolo: bool = True,
) -> dict[str, Any]:
    """
    Writes raw uploaded video bytes to a temporary file, extracts up to 6 sampled frames,
    and removes the temporary video file cleanly afterwards.
    """
    if not video_bytes:
        raise ValueError("Uploaded video file is empty.")

    safe_suffix = suffix if (suffix and suffix.startswith(".")) else ".webm"
    tmp_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=safe_suffix) as tmp:
            tmp.write(video_bytes)
            tmp_path = tmp.name

        return extract_six_frames_for_gemini(
            video_path=tmp_path,
            target_frames=target_frames,
            max_duration_sec=max_duration_sec,
            use_yolo=use_yolo,
        )
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError as cleanup_err:
                logger.warning(f"[FrameExtractor] Temporary video cleanup warning: {cleanup_err}")
