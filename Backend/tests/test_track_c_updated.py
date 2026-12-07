import io
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch

import cv2
import numpy as np
import pytest
from PIL import Image, ImageDraw

from app.models.evidence import ImageEvidence
from app.models.incident import Incident
from app.models.report import Report


def make_camera_jpeg(width: int = 640, height: int = 480, seed: int = 101, exif_bytes: bytes | None = None) -> bytes:
    rng = np.random.default_rng(seed)
    base = np.full((height, width, 3), (125, 125, 125), dtype=np.int16)
    noise = rng.integers(-45, 46, size=(height, width, 3), dtype=np.int16)
    arr = np.clip(base + noise, 0, 255).astype(np.uint8)
    img = Image.fromarray(arr, mode="RGB")
    draw = ImageDraw.Draw(img)
    draw.polygon(
        [
            (width // 5, (height * 3) // 4),
            ((width * 2) // 5, (height * 3) // 5),
            ((width * 2) // 3, (height * 5) // 8),
            ((width * 4) // 5, (height * 5) // 6),
            (width // 2, (height * 7) // 8),
        ],
        fill=(72, 76, 82),
    )
    draw.line((15, height - 25, width - 20, 30), fill=(220, 215, 205), width=5)
    buf = io.BytesIO()
    if exif_bytes:
        img.save(buf, format="JPEG", quality=92, exif=exif_bytes)
    else:
        img.save(buf, format="JPEG", quality=92)
    return buf.getvalue()


def make_mock_yolo(detections: list[tuple[int, float, list[float] | None]]):
    names = {0: "pothole", 1: "litter", 2: "streetlight", 3: "water_leak", 4: "flooding"}
    boxes = []
    for cid, conf, bbox in detections:
        if bbox is None:
            boxes.append(SimpleNamespace(cls=[cid], conf=[conf]))
        else:
            boxes.append(SimpleNamespace(cls=[cid], conf=[conf], xyxy=[np.array(bbox, dtype=float)]))
    fake_result = SimpleNamespace(names=names, boxes=boxes)
    return SimpleNamespace(predict=lambda *args, **kwargs: [fake_result])


def test_gate2_quality_rejects_blur_dark_and_low_res(client):
    """Gate 2: blurry / dark / low-res photos short-circuit BEFORE YOLO with action='Retry'."""
    low_res = Image.new("RGB", (240, 200), color=(120, 120, 120))
    buf_lr = io.BytesIO()
    low_res.save(buf_lr, format="JPEG")

    with patch("app.services.yolo_evidence.get_yolo_model") as yolo_getter:
        res_lr = client.post(
            "/api/evidence/analyze",
            data={"reported_category": "road_damage", "presence_mode": "present"},
            files={"image": ("tiny.jpg", io.BytesIO(buf_lr.getvalue()), "image/jpeg")},
        )
    yolo_getter.assert_not_called()
    assert res_lr.status_code == 200
    body_lr = res_lr.json()
    assert body_lr["action"] == "Retry"
    assert body_lr["verdict"] == "Inconclusive"
    assert any("low_resolution" in r for r in body_lr["reasons"])
    assert any("blurry_image" in r for r in body_lr["reasons"])

    # Dark image >= 480px
    dark = Image.new("RGB", (640, 480), color=(15, 15, 15))
    buf_dark = io.BytesIO()
    dark.save(buf_dark, format="JPEG")
    res_dark = client.post(
        "/api/evidence/analyze",
        data={"reported_category": "road_damage", "presence_mode": "present"},
        files={"image": ("dark.jpg", io.BytesIO(buf_dark.getvalue()), "image/jpeg")},
    )
    assert res_dark.status_code == 200
    assert res_dark.json()["action"] == "Retry"
    assert any("too_dark" in r for r in res_dark.json()["reasons"])


def test_gate1_authenticity_screen_bezel_printed_border_and_exif_edit(client):
    """Gate 1: Flags screen capture (COCO device), printed rectangular frame, and EXIF edit software."""
    # 1a. Mock COCO screen detector detecting a phone taking >=15% of frame
    mock_screen_box = SimpleNamespace(
        cls=[67], conf=[0.88], xyxy=[np.array([50.0, 40.0, 500.0, 440.0])]
    )
    mock_detector = SimpleNamespace(
        predict=lambda *args, **kwargs: [SimpleNamespace(boxes=[mock_screen_box])]
    )
    with patch("app.services.image_gates.get_screen_detector", return_value=mock_detector), patch(
        "app.services.yolo_evidence.get_yolo_model",
        return_value=make_mock_yolo([(0, 0.90, [100, 100, 350, 300])]),
    ):
        res_scr = client.post(
            "/api/evidence/analyze",
            data={"reported_category": "road_damage", "presence_mode": "present"},
            files={"image": ("screen.jpg", io.BytesIO(make_camera_jpeg(seed=201)), "image/jpeg")},
        )
    assert res_scr.status_code == 200
    body_scr = res_scr.json()
    assert body_scr["action"] == "Flag"
    assert any("screen_capture_detected" in r for r in body_scr["reasons"])
    assert body_scr["gates"]["authenticity"]["passed"] is False

    # 1b. Printed photo / screen bezel rectangular border
    img_printed = Image.new("RGB", (640, 480), color=(235, 235, 235))
    draw = ImageDraw.Draw(img_printed)
    draw.rectangle([90, 60, 550, 420], fill=(90, 95, 100), outline=(20, 20, 20), width=8)
    buf_p = io.BytesIO()
    img_printed.save(buf_p, format="JPEG")
    with patch("app.services.yolo_evidence.get_yolo_model", return_value=make_mock_yolo([])):
        res_pr = client.post(
            "/api/evidence/analyze",
            data={"reported_category": "other", "presence_mode": "present"},
            files={"image": ("printed.jpg", io.BytesIO(buf_p.getvalue()), "image/jpeg")},
        )
    assert res_pr.status_code == 200
    assert res_pr.json()["action"] == "Flag"
    assert "screen_or_printed_frame_detected" in res_pr.json()["reasons"]

    # 1c. EXIF Software edit tag (e.g. Adobe Photoshop)
    exif = Image.Exif()
    exif[0x0131] = "Adobe Photoshop 25.0"
    with patch("app.services.yolo_evidence.get_yolo_model", return_value=make_mock_yolo([(0, 0.90, [100, 100, 350, 300])])):
        res_exif = client.post(
            "/api/evidence/analyze",
            data={"reported_category": "road_damage", "presence_mode": "present"},
            files={"image": ("edited.jpg", io.BytesIO(make_camera_jpeg(seed=202, exif_bytes=exif.tobytes())), "image/jpeg")},
        )
    assert res_exif.status_code == 200
    assert res_exif.json()["action"] == "Flag"
    assert any("edited_image_software" in r for r in res_exif.json()["reasons"])

    # 1d. Indoor non-civic object spoof detection (INDOOR_SPOOF_IDS)
    mock_desk_box = SimpleNamespace(
        cls=[66], conf=[0.42], xyxy=[np.array([20.0, 20.0, 160.0, 110.0])]
    )
    mock_desk_detector = SimpleNamespace(
        predict=lambda *args, **kwargs: [SimpleNamespace(boxes=[mock_desk_box])]
    )
    with patch("app.services.image_gates.get_screen_detector", return_value=mock_desk_detector), patch(
        "app.services.yolo_evidence.get_yolo_model",
        return_value=make_mock_yolo([(0, 0.90, [100, 100, 350, 300])]),
    ):
        res_desk = client.post(
            "/api/evidence/analyze",
            data={"reported_category": "road_damage", "presence_mode": "present"},
            files={"image": ("desk.jpg", io.BytesIO(make_camera_jpeg(seed=209)), "image/jpeg")},
        )
    assert res_desk.status_code == 200
    assert res_desk.json()["action"] == "Flag"
    assert any("indoor_non_civic_object" in r for r in res_desk.json()["reasons"])

    # 1e. Lit phone screen (~8.1% COCO area >= 6%) and dominant close-up person (>= 30% area)
    mock_compact_phone = SimpleNamespace(
        cls=[67], conf=[0.22], xyxy=[np.array([380.0, 110.0, 505.0, 310.0])]  # ~8.1% of 640x480
    )
    mock_compact_detector = SimpleNamespace(
        predict=lambda *args, **kwargs: [SimpleNamespace(boxes=[mock_compact_phone])]
    )
    with patch("app.services.image_gates.get_screen_detector", return_value=mock_compact_detector), patch(
        "app.services.yolo_evidence.get_yolo_model",
        return_value=make_mock_yolo([(0, 0.90, [100, 100, 350, 300])]),
    ):
        res_compact = client.post(
            "/api/evidence/analyze",
            data={"reported_category": "road_damage", "presence_mode": "present"},
            files={"image": ("phone_edge.jpg", io.BytesIO(make_camera_jpeg(seed=211)), "image/jpeg")},
        )
    assert res_compact.status_code == 200
    assert res_compact.json()["action"] == "Flag"
    assert any("screen_capture_detected" in r for r in res_compact.json()["reasons"])

    mock_person_box = SimpleNamespace(
        cls=[0], conf=[0.74], xyxy=[np.array([150.0, 40.0, 470.0, 460.0])]  # ~43.7% of 640x480
    )
    mock_person_detector = SimpleNamespace(
        predict=lambda *args, **kwargs: [SimpleNamespace(boxes=[mock_person_box])]
    )
    with patch("app.services.image_gates.get_screen_detector", return_value=mock_person_detector), patch(
        "app.services.yolo_evidence.get_yolo_model",
        return_value=make_mock_yolo([(0, 0.90, [100, 100, 350, 300])]),
    ):
        res_person = client.post(
            "/api/evidence/analyze",
            data={"reported_category": "road_damage", "presence_mode": "present"},
            files={"image": ("selfie_hold.jpg", io.BytesIO(make_camera_jpeg(seed=212)), "image/jpeg")},
        )
    assert res_person.status_code == 200
    assert res_person.json()["action"] == "Flag"
    assert any("closeup_person_in_frame" in r for r in res_person.json()["reasons"])

    # 1f. Backlit screen rectangle inside dark bezels & zoomed letterbox bezel strips
    phone_img = Image.new("RGB", (640, 480), color=(24, 24, 26))
    pd = ImageDraw.Draw(phone_img)
    pd.rectangle([140, 90, 500, 380], fill=(165, 168, 172))  # bright glowing screen inset inside dark bezel
    pd.ellipse([270, 75, 360, 125], fill=(155, 115, 95))  # gripping fingers breaking top contour
    pd.ellipse([290, 355, 370, 405], fill=(155, 115, 95))  # thumb breaking bottom contour
    buf_phone = io.BytesIO()
    phone_img.save(buf_phone, format="JPEG", quality=92)
    with patch("app.services.image_gates.get_screen_detector", return_value=None), patch(
        "app.services.yolo_evidence.get_yolo_model",
        return_value=make_mock_yolo([(0, 0.90, [180, 160, 420, 310])]),
    ):
        res_bezel = client.post(
            "/api/evidence/analyze",
            data={"reported_category": "road_damage", "presence_mode": "present"},
            files={"image": ("handheld_phone.jpg", io.BytesIO(buf_phone.getvalue()), "image/jpeg")},
        )
    assert res_bezel.status_code == 200
    assert res_bezel.json()["action"] == "Flag"
    assert "backlit_screen_rectangle_detected" in res_bezel.json()["reasons"]

    # 1g. Real spoof_cls.pt classifier runs & sets spoof_prob metric cleanly
    with patch("app.services.image_gates.get_screen_detector", return_value=None), patch(
        "app.services.yolo_evidence.get_yolo_model",
        return_value=make_mock_yolo([(0, 0.90, [100, 100, 350, 300])]),
    ):
        res_spoof = client.post(
            "/api/evidence/analyze",
            data={"reported_category": "road_damage", "presence_mode": "present"},
            files={"image": ("spoof_probe.jpg", io.BytesIO(make_camera_jpeg(seed=213)), "image/jpeg")},
        )
    assert res_spoof.status_code == 200
    assert res_spoof.json()["action"] == "Flag"
    assert res_spoof.json()["gates"]["authenticity"]["metrics"]["spoof_prob"] is not None
    assert any("screen_or_print_spoof_detected" in r for r in res_spoof.json()["reasons"])


def test_gate2b_min_incident_size_triggers_retry(client):
    """Gate 2b: Valid camera photo whose detected pothole bbox < 1% of image area -> action='Retry'."""
    tiny_box = [100.0, 100.0, 130.0, 130.0]  # 900 px / (640*480=307200) = 0.0029 < 0.01
    with patch("app.services.image_gates.get_spoof_classifier", return_value=None), patch(
        "app.services.yolo_evidence.get_yolo_model",
        return_value=make_mock_yolo([(0, 0.92, tiny_box)]),
    ):
        res = client.post(
            "/api/evidence/analyze",
            data={"reported_category": "road_damage", "presence_mode": "present"},
            files={"image": ("far.jpg", io.BytesIO(make_camera_jpeg(seed=203)), "image/jpeg")},
        )
    assert res.status_code == 200
    body = res.json()
    assert body["action"] == "Retry"
    assert "incident_too_small_move_closer" in body["reasons"]
    assert body["scoring_weight"] == 0.0


def test_gate5_integrity_duplicate_hash_and_stale_timestamp(client):
    """Gate 5: Reused duplicate dHash & EXIF DateTimeOriginal > 24h flagged cleanly."""
    img_bytes = make_camera_jpeg(seed=305)
    large_box = [80.0, 80.0, 380.0, 340.0]

    with patch("app.services.image_gates.get_spoof_classifier", return_value=None), patch(
        "app.services.yolo_evidence.get_yolo_model",
        return_value=make_mock_yolo([(0, 0.92, large_box)]),
    ):
        first = client.post(
            "/api/evidence/analyze",
            data={"reported_category": "road_damage"},
            files={"image": ("live1.jpg", io.BytesIO(img_bytes), "image/jpeg")},
        )
        assert first.status_code == 200
        assert first.json()["action"] == "Accept"
        assert first.json()["scoring_weight"] == 0.0
        assert first.json()["image_hash"]

        # Exact same photo sent again on non-live check triggers duplicate_photo_reused
        second = client.post(
            "/api/evidence/analyze",
            data={"reported_category": "road_damage"},
            files={"image": ("live2.jpg", io.BytesIO(img_bytes), "image/jpeg")},
        )
        assert second.status_code == 200
        assert second.json()["action"] == "Flag"
        assert "duplicate_photo_reused" in second.json()["reasons"]
        assert second.json()["scoring_weight"] == 0.0

    # Stale EXIF timestamp (> 24h old vs submitted_at)
    exif_old = Image.Exif()
    old_dt = (datetime.now(timezone.utc) - timedelta(hours=72)).strftime("%Y:%m:%d %H:%M:%S")
    exif_old[0x0132] = old_dt
    now_iso = datetime.now(timezone.utc).isoformat()
    with patch("app.services.image_gates.get_spoof_classifier", return_value=None), patch(
        "app.services.yolo_evidence.get_yolo_model",
        return_value=make_mock_yolo([(0, 0.92, large_box)]),
    ):
        stale = client.post(
            "/api/evidence/analyze",
            data={"reported_category": "road_damage", "presence_mode": "present", "submitted_at": now_iso},
            files={"image": ("old.jpg", io.BytesIO(make_camera_jpeg(seed=306, exif_bytes=exif_old.tobytes())), "image/jpeg")},
        )
    assert stale.status_code == 200
    assert stale.json()["action"] == "Flag"
    assert any("stale_photo_timestamp" in r for r in stale.json()["reasons"])


def test_scenario_b_manual_upload_hashing_detects_duplicate_reused_photo(client, db_session, citizen_token):
    """
    Manual upload (Scenario B, presence_mode='absent'):
    - Computes & stores image_hash in ImageEvidence without enforcing YOLO/Gate1/Gate2 blocking.
    - When a second manual submission uploads a duplicate/near-identical image, detects dHash <= 5
      and marks it duplicate_photo_reused / Flagged - Duplicate Photo.
    """
    headers = {"Authorization": f"Bearer {citizen_token}"}
    # Deliberately low-res 200x200 image (Scenario B does NOT enforce Gate 2 >=480px!)
    small_img = make_camera_jpeg(width=200, height=200, seed=401)

    res1 = client.post(
        "/api/complaints",
        data={
            "description": "Pothole outside Pari Chowk market entrance.",
            "lat": "28.4651",
            "lng": "77.5103",
            "consent": "true",
            "presence_mode": "absent",
        },
        files=[("photos", ("manual1.jpg", io.BytesIO(small_img), "image/jpeg"))],
        headers=headers,
    )
    assert res1.status_code == 201, res1.text
    r1_id = res1.json()["report_id"]
    ev1 = db_session.query(ImageEvidence).filter(ImageEvidence.report_id == r1_id).first()
    assert ev1 is not None
    assert ev1.image_hash is not None
    assert ev1.verification_status == "Manual Upload (Hashed)"

    # Re-upload the same photo manually in a different complaint
    res2 = client.post(
        "/api/complaints",
        data={
            "description": "Another report reusing an old picture.",
            "lat": "28.4810",
            "lng": "77.5054",
            "consent": "true",
            "presence_mode": "absent",
        },
        files=[("photos", ("manual_reused.jpg", io.BytesIO(small_img), "image/jpeg"))],
        headers=headers,
    )
    assert res2.status_code == 201, res2.text
    r2_id = res2.json()["report_id"]
    ev2 = db_session.query(ImageEvidence).filter(ImageEvidence.report_id == r2_id).first()
    r2 = db_session.query(Report).filter(Report.id == r2_id).first()
    inc2 = db_session.query(Incident).filter(Incident.id == r2.incident_id).first()
    assert ev2.verification_status == "duplicate_photo_reused"
    assert inc2.image_verdict == "Flagged - Duplicate Photo"


def test_dual_priority_formula_present_vs_absent_and_dynamic_refresh(client, db_session, citizen_token, admin_token):
    """
    PART 2 + PART 3 (#5):
    - Standard/absent report: Score = 0.40S + 0.20R + 0.15T + 0.15L + 0.10E (no I key)
    - Live present report with verified image: Score = 0.39S + 0.20R + 0.13T + 0.13L + 0.10E + 0.05I
    - Refreshing active incidents uses 0.13T for live-weighted vs 0.15T for standard.
    - Unified L-factor elevates L via GeoJSON POIs & school landmarks even without DB POI rows.
    """
    cit_headers = {"Authorization": f"Bearer {citizen_token}"}
    adm_headers = {"Authorization": f"Bearer {admin_token}"}

    # 1. Absent report near Saint John school (no DB POI row, caught by unified L-factor!)
    res_absent = client.post(
        "/api/complaints",
        data={
            "description": "Large pothole infront of Saint John school causing traffic jam.",
            "lat": "28.5500",
            "lng": "77.3500",
            "consent": "true",
            "presence_mode": "absent",
        },
        headers=cit_headers,
    )
    assert res_absent.status_code == 201
    rep_abs = db_session.query(Report).filter(Report.id == res_absent.json()["report_id"]).first()
    inc_abs = db_session.query(Incident).filter(Incident.id == rep_abs.incident_id).first()
    assert "I" not in inc_abs.score_breakdown
    assert inc_abs.score_breakdown["L"] == 15.0  # 0.15 * 100 from unified school landmark
    assert inc_abs.score_breakdown["S"] in (10.0, 20.0, 30.0, 40.0)

    # 2. Present live-location report near ABC School with Visual Match camera photo -> 5% image weight!
    live_img = make_camera_jpeg(seed=502)
    large_box = [70.0, 70.0, 420.0, 360.0]
    with patch("app.services.image_gates.get_spoof_classifier", return_value=None), patch(
        "app.services.yolo_evidence.get_yolo_model",
        return_value=make_mock_yolo([(0, 0.91, large_box)]),
    ):
        res_present = client.post(
            "/api/complaints",
            data={
                "description": "Large pothole outside ABC School blocking buses.",
                "lat": "28.4506",
                "lng": "77.5842",
                "consent": "true",
                "presence_mode": "present",
            },
            files=[("photos", ("live_capture.jpg", io.BytesIO(live_img), "image/jpeg"))],
            headers=cit_headers,
        )
    assert res_present.status_code == 201
    rep_pres = db_session.query(Report).filter(Report.id == res_present.json()["report_id"]).first()
    inc_pres = db_session.query(Incident).filter(Incident.id == rep_pres.incident_id).first()

    assert rep_pres.presence_mode == "present"
    assert inc_pres.score_breakdown["I"] == 5.0  # 0.05 * 100
    assert inc_pres.score_breakdown["L"] == 13.0  # 0.13 * 100
    assert inc_pres.score_breakdown["S"] == 29.2 or inc_pres.score_breakdown["S"] == round(0.39 * {"Critical": 100, "High": 75, "Medium": 50, "Low": 25}[inc_pres.severity], 1)

    # Age live incident by 5 days and verify refresh_dynamic_time_factors uses 0.13T (= 6.5) not 0.15T (= 7.5)!
    inc_pres.created_at = datetime.utcnow() - timedelta(days=5)
    db_session.commit()

    refreshed = client.get(f"/api/incidents/{inc_pres.id}", headers=adm_headers)
    assert refreshed.status_code == 200
    assert refreshed.json()["score_breakdown"]["T"] == 6.5
    assert refreshed.json()["score_breakdown"]["I"] == 5.0


def test_part3_admin_notes_persist_and_linked_reports_include_address(client, db_session, citizen_token, admin_token):
    """
    PART 3 (#1 & #3):
    - POST /api/incidents/{id}/notes persists AdminReview across reloads.
    - GET /api/incidents/{id} linked_reports contains address and photos for DuplicatesModal.
    """
    cit_headers = {"Authorization": f"Bearer {citizen_token}"}
    adm_headers = {"Authorization": f"Bearer {admin_token}"}

    r_res = client.post(
        "/api/complaints",
        data={
            "description": "Burst water pipe outside Yatharth Hospital.",
            "lat": "28.4655",
            "lng": "77.5150",
            "address": "Omega 1, Near Yatharth Hospital, Greater Noida",
            "consent": "true",
        },
        headers=cit_headers,
    )
    assert r_res.status_code == 201
    rep = db_session.query(Report).filter(Report.id == r_res.json()["report_id"]).first()

    # Post internal admin note
    note_text = "Site inspected; waiting on water pipe shutoff before road patching tomorrow morning"
    note_res = client.post(
        f"/api/incidents/{rep.incident_id}/notes",
        json={"notes": note_text},
        headers=adm_headers,
    )
    assert note_res.status_code == 200, note_res.text

    # Re-fetch incident detail (simulating full page reload / shift handoff)
    detail = client.get(f"/api/incidents/{rep.incident_id}", headers=adm_headers)
    assert detail.status_code == 200
    body = detail.json()
    assert any(rev["decision"] == "admin_note" and rev["notes"] == note_text for rev in body["admin_reviews"])
    assert len(body["linked_reports"]) >= 1
    assert body["linked_reports"][0]["address"] == "Omega 1, Near Yatharth Hospital, Greater Noida"


def test_live_camera_analyze_then_submit_keeps_5pct_image_score(client, db_session, citizen_token, admin_token):
    """
    Bug 1 Fix: Calling POST /api/evidence/analyze (live camera) immediately followed by
    POST /api/complaints (presence_mode='present') with the exact same image bytes must
    NOT self-flag duplicate_photo_reused and MUST award I = 5.0 (5%) in priority_score.
    """
    cit_headers = {"Authorization": f"Bearer {citizen_token}"}
    adm_headers = {"Authorization": f"Bearer {admin_token}"}
    live_bytes = make_camera_jpeg(seed=808)
    large_box = [80.0, 80.0, 420.0, 360.0]

    with patch("app.services.image_gates.get_spoof_classifier", return_value=None), patch(
        "app.services.yolo_evidence.get_yolo_model",
        return_value=make_mock_yolo([(0, 0.91, large_box)]),
    ):
        # Step 1: Pre-submit camera validation
        ev_res = client.post(
            "/api/evidence/analyze",
            data={"reported_category": "road_damage", "strict": "true", "presence_mode": "present"},
            files={"image": ("camera_capture.jpg", io.BytesIO(live_bytes), "image/jpeg")},
        )
        assert ev_res.status_code == 200
        assert ev_res.json()["action"] == "Accept"
        assert ev_res.json()["scoring_weight"] == 0.05

        # Step 2: Actual submission 1 second later using the exact same image bytes
        sub_res = client.post(
            "/api/complaints",
            data={
                "description": "Large pothole outside ABC School blocking buses.",
                "lat": "28.4506",
                "lng": "77.5842",
                "consent": "true",
                "presence_mode": "present",
            },
            files=[("photos", ("camera_capture.jpg", io.BytesIO(live_bytes), "image/jpeg"))],
            headers=cit_headers,
        )
        assert sub_res.status_code == 201

    rep = db_session.query(Report).filter(Report.id == sub_res.json()["report_id"]).first()
    inc_detail = client.get(f"/api/incidents/{rep.incident_id}", headers=adm_headers).json()
    assert inc_detail["image_verdict"] == "Visual Match"
    assert inc_detail["score_breakdown"]["I"] == 5.0
    assert inc_detail["priority_score"] > 50.0


def test_split_duplicate_preserves_nonzero_priority_and_blocks_self_split(client, db_session, citizen_token, admin_token):
    """
    Bug 2 + Bug 3A Fix:
    - Splitting a candidate report via is_duplicate=False must compute non-zero S, R, T, L, E
      and auto-assign department on the new standalone incident, plus update parent R.
    - Reports must be ordered chronologically and self-splitting the sole primary report returns 400.
    """
    cit_headers = {"Authorization": f"Bearer {citizen_token}"}
    adm_headers = {"Authorization": f"Bearer {admin_token}"}

    # 1. Submit 2 complaints in the same spot -> auto-clustered into 1 incident
    r1 = client.post(
        "/api/complaints",
        data={
            "description": "Deep pothole near Bennett University Gate 2.",
            "lat": "28.4501",
            "lng": "77.5858",
            "address": "Bennett University Gate 2",
            "consent": "true",
        },
        headers=cit_headers,
    ).json()["report_id"]

    r2 = client.post(
        "/api/complaints",
        data={
            "description": "Broken pavement crater near hostel gate causing traffic.",
            "lat": "28.4503",
            "lng": "77.5860",
            "address": "Hostel Road",
            "consent": "true",
        },
        headers=cit_headers,
    ).json()["report_id"]

    rep1 = db_session.query(Report).filter(Report.id == r1).first()
    rep2 = db_session.query(Report).filter(Report.id == r2).first()
    parent_id = rep1.incident_id
    assert rep2.incident_id == parent_id

    # Chronological order keeps primary r1 first
    detail_before = client.get(f"/api/incidents/{parent_id}", headers=adm_headers).json()
    assert detail_before["reports"][0]["id"] == r1

    # Split r2 away -> must create new incident with non-zero priority & breakdown
    split_res = client.post(
        f"/api/incidents/{parent_id}/duplicate",
        json={"report_id": r2, "is_duplicate": False, "reason": "Separate road segment"},
        headers=adm_headers,
    )
    assert split_res.status_code == 200, split_res.text

    db_session.expire_all()
    rep2_after = db_session.query(Report).filter(Report.id == r2).first()
    new_inc_id = rep2_after.incident_id
    assert new_inc_id != parent_id

    split_detail = client.get(f"/api/incidents/{new_inc_id}", headers=adm_headers).json()
    assert split_detail["priority_score"] > 0.0
    assert split_detail["score_breakdown"]["S"] > 0.0
    assert split_detail["score_breakdown"]["R"] == 10.0
    assert split_detail["score_breakdown"]["L"] > 0.0
    assert len(split_detail["assignments"]) >= 1

    # Self-splitting the sole remaining primary report r1 must return 400
    self_split = client.post(
        f"/api/incidents/{parent_id}/duplicate",
        json={"report_id": r1, "is_duplicate": False},
        headers=adm_headers,
    )
    assert self_split.status_code == 400


def test_override_category_triggers_duplicate_triage_detection_in_list(client, db_session, citizen_token, admin_token):
    """
    Bug 3B Fix:
    When nearby complaints get classified differently (e.g. 'other' vs 'streetlight_electrical'),
    overriding the 'other' incident's category to 'streetlight_electrical' detects the matching
    active nearby incident (<= 250m) and queues its reports as duplicate_pending_review candidates
    ready for 'Triage duplicates' in the priority queue.
    """
    cit_headers = {"Authorization": f"Bearer {citizen_token}"}
    adm_headers = {"Authorization": f"Bearer {admin_token}"}

    # 1. Existing Streetlight & Electrical incident at Sarvapriya Vihar (force classification)
    res_elec = client.post(
        "/api/complaints",
        data={
            "description": "Streetlight short circuit near August Kranti Marg.",
            "lat": "28.5436",
            "lng": "77.2081",
            "address": "August Kranti Marg, Sarvapriya Vihar",
            "consent": "true",
        },
        headers=cit_headers,
    )
    r_elec_id = res_elec.json()["report_id"]
    rep_elec = db_session.query(Report).filter(Report.id == r_elec_id).first()
    inc_elec_id = rep_elec.incident_id

    # 2. Separate 'other' complaint 80m away in the same area
    res_other = client.post(
        "/api/complaints",
        data={
            "description": "Fallen damaged pole debris blocking footpath near Maharishi Dayanand Marg.",
            "lat": "28.5433",
            "lng": "77.2088",
            "address": "Maharishi Dayanand Marg, Sarvapriya Vihar",
            "consent": "true",
        },
        headers=cit_headers,
    )
    r_other_id = res_other.json()["report_id"]
    rep_other = db_session.query(Report).filter(Report.id == r_other_id).first()
    inc_other_id = rep_other.incident_id
    # Ensure test preconditions if heuristic happened to assign another category
    if rep_other.category != rep_elec.category or inc_other_id != inc_elec_id:
        assert inc_other_id != inc_elec_id
    else:
        pytest.fail("Precondition failed: expected distinct initial incidents before category override")

    # 3. Admin overrides the 'other' incident to 'streetlight_electrical'
    ov_res = client.patch(
        f"/api/incidents/{inc_other_id}/override",
        json={"category": "streetlight_electrical", "reason": "Same electrical hazard zone"},
        headers=adm_headers,
    )
    assert ov_res.status_code == 200, ov_res.text
    ov_body = ov_res.json()
    assert ov_body["id"] == inc_elec_id
    assert ov_body["linked_reports_count"] == 2
    assert any(r["id"] == r_other_id and r["status"] == "duplicate_pending_review" for r in ov_body["reports"])

    # Old redundant incident removed from list; inc_elec_id now has candidate ready for Triage duplicates
    queue_ids = [i["id"] for i in client.get("/api/incidents", headers=adm_headers).json()]
    assert inc_elec_id in queue_ids
    assert inc_other_id not in queue_ids
