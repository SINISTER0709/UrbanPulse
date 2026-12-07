import io
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pytest
from PIL import Image, ImageDraw


@pytest.fixture(autouse=True)
def clear_yolo_seen_hashes():
    from app.services.yolo_evidence import SEEN_HASHES
    SEEN_HASHES.clear()
    yield
    SEEN_HASHES.clear()


def make_jpeg_bytes(color=(120, 120, 120), size=(640, 480), seed: int = 42) -> bytes:
    """Generates a realistic camera-grade JPEG (passes Gate 1/2: >=360px, crisp variance, contrast)."""
    rng = np.random.default_rng(seed)
    w, h = size
    base = np.full((h, w, 3), color, dtype=np.int16)
    noise = rng.integers(-45, 46, size=(h, w, 3), dtype=np.int16)
    arr = np.clip(base + noise, 0, 255).astype(np.uint8)
    img = Image.fromarray(arr, mode="RGB")
    draw = ImageDraw.Draw(img)
    draw.polygon(
        [
            (w // 5, (h * 3) // 4),
            ((w * 2) // 5, (h * 3) // 5),
            ((w * 2) // 3, (h * 5) // 8),
            ((w * 4) // 5, (h * 5) // 6),
            (w // 2, (h * 7) // 8),
        ],
        fill=(72, 76, 82),
    )
    draw.line((10, h - 20, w - 15, 25), fill=(210, 210, 200), width=5)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=92)
    return buf.getvalue()


def make_mock_yolo(detections: list[tuple[int, float]]):
    names = {0: "pothole", 1: "litter", 2: "streetlight", 3: "water_leak", 4: "flooding"}
    boxes = [SimpleNamespace(cls=[cid], conf=[conf]) for cid, conf in detections]
    fake_result = SimpleNamespace(names=names, boxes=boxes)
    return SimpleNamespace(predict=lambda *args, **kwargs: [fake_result])


def test_scenario_a_requires_photo_on_submit(client, citizen_token):
    """
    Phase 2 Scenario A: When presence_mode='present', submitting without a captured photo must be rejected (HTTP 400).
    """
    res = client.post(
        "/api/complaints",
        data={
            "description": "Large pothole on live street.",
            "lat": "28.4506",
            "lng": "77.5842",
            "consent": "true",
            "presence_mode": "present",
        },
        headers={"Authorization": f"Bearer {citizen_token}"},
    )
    assert res.status_code == 400, res.text
    assert "photo is required" in res.json()["detail"].lower()


def test_scenario_a_submit_with_captured_photo_succeeds(client, citizen_token):
    """
    Phase 2 Scenario A: When presence_mode='present' with valid image(s) <= 30 MB and consent, returns 201 Created.
    """
    img_bytes = make_jpeg_bytes()
    res = client.post(
        "/api/complaints",
        data={
            "description": "Deep pothole near school crossing.",
            "lat": "28.4506",
            "lng": "77.5842",
            "consent": "true",
            "presence_mode": "present",
        },
        files=[
            ("photos", ("capture_1.jpg", io.BytesIO(img_bytes), "image/jpeg")),
            ("photos", ("capture_2.jpg", io.BytesIO(img_bytes), "image/jpeg")),
        ],
        headers={"Authorization": f"Bearer {citizen_token}"},
    )
    assert res.status_code == 201, res.text
    assert res.json()["report_id"].startswith("rpt_")


def test_scenario_b_submit_without_photo_succeeds(client, citizen_token):
    """
    Phase 2 Scenario B: When presence_mode='absent', image upload remains optional and submission succeeds.
    """
    res = client.post(
        "/api/complaints",
        data={
            "description": "Broken streetlight on Sector 15 lane.",
            "lat": "28.4600",
            "lng": "77.5900",
            "consent": "true",
            "presence_mode": "absent",
        },
        headers={"Authorization": f"Bearer {citizen_token}"},
    )
    assert res.status_code == 201, res.text
    assert res.json()["report_id"].startswith("rpt_")


def test_scenario_a_case1_categories_match_yolo_llm(client):
    """
    Phase 2 Scenario A Step 4 Case 1:
    LLM classifies complaint as road_damage -> YOLO detects pothole -> Visual Match.
    """
    cat_res = client.post(
        "/api/analyze/category",
        json={"text": "Large pothole outside ABC School causing traffic problems."},
    )
    assert cat_res.status_code == 200
    category = cat_res.json()["category"]
    assert category == "road_damage"

    with patch("app.services.yolo_evidence.get_yolo_model", return_value=make_mock_yolo([(0, 0.91)])):
        ev_res = client.post(
            "/api/evidence/analyze",
            data={"reported_category": category, "strict": "true"},
            files={"image": ("capture.jpg", io.BytesIO(make_jpeg_bytes()), "image/jpeg")},
        )
    assert ev_res.status_code == 200
    body = ev_res.json()
    assert body["verdict"] == "Visual Match"
    assert body["detected_category"] == "road_damage"
    assert body["scoring_weight"] == 0.0


def test_scenario_a_case2_categories_mismatch_yolo_llm(client):
    """
    Phase 2 Scenario A Step 4 Case 2:
    LLM classifies road_damage -> YOLO detects litter -> Mismatch returned so UI prompts retake.
    """
    with patch("app.services.yolo_evidence.get_yolo_model", return_value=make_mock_yolo([(1, 0.89)])):
        ev_res = client.post(
            "/api/evidence/analyze",
            data={"reported_category": "road_damage", "strict": "true"},
            files={"image": ("wrong_issue.jpg", io.BytesIO(make_jpeg_bytes()), "image/jpeg")},
        )
    assert ev_res.status_code == 200
    body = ev_res.json()
    assert body["verdict"] == "Mismatch"
    assert body["detected_category"] == "garbage_sanitation"


def test_scenario_a_case3_llm_other_runs_yolo_cleanly(client):
    """
    Phase 2 Scenario A Step 4 Case 3:
    When LLM classifies complaint as 'other', YOLO still executes without failing so UI can accept directly.
    """
    cat_res = client.post(
        "/api/analyze/category",
        json={"text": "Stray cows blocking park bench area."},
    )
    assert cat_res.status_code == 200
    assert cat_res.json()["category"] == "other"

    with patch("app.services.yolo_evidence.get_yolo_model", return_value=make_mock_yolo([])):
        ev_res = client.post(
            "/api/evidence/analyze",
            data={"reported_category": "other", "strict": "true"},
            files={"image": ("other_issue.jpg", io.BytesIO(make_jpeg_bytes()), "image/jpeg")},
        )
    assert ev_res.status_code == 200
    assert ev_res.json()["verdict"] == "Inconclusive"


def test_scenario_a_strict_yolo_failure_raises_503(client):
    """
    Phase 2 Step 4 Safety Check: If YOLO model is unavailable or errors during strict validation,
    NEVER accept/return Visual Match — return HTTP 503 so frontend asks user to retry.
    """
    with patch("app.services.yolo_evidence.get_yolo_model", return_value=None):
        ev_res = client.post(
            "/api/evidence/analyze",
            data={"reported_category": "road_damage", "strict": "true"},
            files={"image": ("capture.jpg", io.BytesIO(make_jpeg_bytes(seed=77)), "image/jpeg")},
        )
    assert ev_res.status_code == 503
    assert "unavailable" in ev_res.json()["detail"].lower()


def test_scenario_a_corrupted_image_rejected_400(client):
    """
    Corrupted bytes disguised as .jpg must be rejected cleanly with HTTP 400 in strict mode.
    """
    ev_res = client.post(
        "/api/evidence/analyze",
        data={"reported_category": "road_damage", "strict": "true"},
        files={"image": ("corrupt.jpg", io.BytesIO(b"not_actually_an_image"), "image/jpeg")},
    )
    assert ev_res.status_code == 400


def test_scenario_a_llm_failure_strict_returns_503(client):
    """
    If require_llm=true and LLM backend fails, /api/analyze/category must fail cleanly with HTTP 503
    rather than silently returning 'other'.
    """
    with patch("app.services.llm_client.shared_llm_client.chat", side_effect=RuntimeError("LLM connection down")):
        res = client.post(
            "/api/analyze/category",
            json={"text": "Unclear issue report", "require_llm": True},
        )
    assert res.status_code == 503


def test_real_yolo_best_pt_inference_end_to_end(client):
    """
    Runs genuine Ultralytics YOLOv8 prediction using weights at models/yolo_best.pt via API endpoint.
    """
    res = client.post(
        "/api/evidence/analyze",
        data={"reported_category": "road_damage", "strict": "true"},
        files={"image": ("real_yolo_smoke.jpg", io.BytesIO(make_jpeg_bytes()), "image/jpeg")},
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["verdict"] in ("Visual Match", "Mismatch", "Inconclusive")
    assert body["scoring_weight"] == 0.0


def test_urgent_review_flag_cleared_on_assign_and_status_updates(client, db_session, admin_token):
    """
    Admin UI Item 1: URGENT REVIEW must appear ONLY while status is open/triaged,
    and must clear when assigned, updated to in_progress, or overridden while active post-triage.
    """
    from app.models.incident import Incident
    from app.models.enums import Day0Category, IncidentStatus, IncidentPriority

    headers = {"Authorization": f"Bearer {admin_token}"}
    inc_assign = Incident(
        id="inc_urgent_assign",
        title="Live short circuit near market",
        summary_text="Electrical short circuit near school crossing",
        category=Day0Category.streetlight_electrical,
        status=IncidentStatus.open,
        priority=IncidentPriority.critical,
        severity="Critical",
        priority_score=75.0,
        score_breakdown={"S": 40.0, "R": 10.0, "T": 0.0, "L": 15.0, "E": 10.0},
        urgent_review_flag=True,
        latitude=28.4506,
        longitude=77.5842,
    )
    inc_progress = Incident(
        id="inc_urgent_progress",
        title="Open transformer spark",
        summary_text="Transformer sparking near transit stop",
        category=Day0Category.streetlight_electrical,
        status=IncidentStatus.triaged,
        priority=IncidentPriority.critical,
        severity="High",
        priority_score=65.0,
        score_breakdown={"S": 30.0, "R": 10.0, "T": 0.0, "L": 15.0, "E": 10.0},
        urgent_review_flag=True,
        latitude=28.4506,
        longitude=77.5842,
    )
    db_session.add_all([inc_assign, inc_progress])
    db_session.commit()

    res_assign = client.post(
        "/api/incidents/inc_urgent_assign/assign",
        json={"department_name": "Electricity Board", "notes": "Crew dispatched"},
        headers=headers,
    )
    assert res_assign.status_code == 200, res_assign.text
    assert res_assign.json()["status"] == "assigned"
    assert res_assign.json()["urgent_review_flag"] is False

    res_status = client.patch(
        "/api/incidents/inc_urgent_progress/status",
        json={"status": "in_progress", "notes": "Work started"},
        headers=headers,
    )
    assert res_status.status_code == 200, res_status.text
    assert res_status.json()["status"] == "in_progress"
    assert res_status.json()["urgent_review_flag"] is False

    # Critical severity override while in_progress must NOT re-arm urgent_review_flag
    res_override = client.patch(
        "/api/incidents/inc_urgent_progress/override",
        json={"severity": "Critical", "reason": "Confirmed high voltage risk"},
        headers=headers,
    )
    assert res_override.status_code == 200, res_override.text
    assert res_override.json()["urgent_review_flag"] is False


def test_dynamic_time_factor_recalculated_on_admin_refresh(client, db_session, admin_token):
    """
    Admin UI Item 2: Dynamic Time open (T) factor must recalculate on incidents refresh
    for active incidents while keeping S, R, L, E intact and leaving resolved incidents frozen.
    """
    from datetime import datetime, timedelta
    from app.models.incident import Incident
    from app.models.enums import Day0Category, IncidentStatus, IncidentPriority

    headers = {"Authorization": f"Bearer {admin_token}"}
    five_days_ago = datetime.utcnow() - timedelta(days=5)

    active_old = Incident(
        id="inc_old_active",
        title="Big Cracks in roads",
        summary_text="Big Cracks in roads infront of Saint John school",
        category=Day0Category.road_damage,
        status=IncidentStatus.in_progress,
        priority=IncidentPriority.high,
        severity="High",
        priority_score=40.0,
        score_breakdown={"S": 30.0, "R": 10.0, "T": 0.0, "L": 0.0, "E": 0.0},
        urgent_review_flag=False,
        latitude=28.4506,
        longitude=77.5842,
        created_at=five_days_ago,
    )
    resolved_old = Incident(
        id="inc_old_resolved",
        title="Fixed pothole",
        summary_text="Old pothole already fixed",
        category=Day0Category.road_damage,
        status=IncidentStatus.resolved,
        priority=IncidentPriority.high,
        severity="High",
        priority_score=40.0,
        score_breakdown={"S": 30.0, "R": 10.0, "T": 0.0, "L": 0.0, "E": 0.0},
        urgent_review_flag=False,
        latitude=28.4506,
        longitude=77.5842,
        created_at=five_days_ago,
    )
    db_session.add_all([active_old, resolved_old])
    db_session.commit()

    list_res = client.get("/api/incidents", headers=headers)
    assert list_res.status_code == 200, list_res.text
    items = {item["id"]: item for item in list_res.json()}

    # 5 days falls in 3-6d tier (raw T = 50 -> weighted 0.15 * 50 = 7.5)
    assert items["inc_old_active"]["score_breakdown"] == {
        "S": 30.0,
        "R": 10.0,
        "T": 7.5,
        "L": 0.0,
        "E": 0.0,
    }
    assert items["inc_old_active"]["priority_score"] == 47.5

    # Resolved incident must keep its original frozen T=0.0 and score=40.0
    assert items["inc_old_resolved"]["score_breakdown"]["T"] == 0.0
    assert items["inc_old_resolved"]["priority_score"] == 40.0

    # Detail endpoint also reflects updated T factor
    detail_res = client.get("/api/incidents/inc_old_active", headers=headers)
    assert detail_res.status_code == 200, detail_res.text
    assert detail_res.json()["score_breakdown"]["T"] == 7.5
    assert detail_res.json()["priority_score"] == 47.5


def test_citizen_complaints_keyword_and_id_search(client, db_session, citizen_user, citizen_token):
    """
    Citizen Track Complaint Item 5: GET /api/complaints?q=... searches across
    report ID, description, and address for the logged-in citizen.
    """
    from app.models.report import Report
    from app.models.enums import ReportStatus, DataSource

    headers = {"Authorization": f"Bearer {citizen_token}"}
    r1 = Report(
        id="rpt_flood001",
        user_id=citizen_user.id,
        description="Severe flood drainage water logging causing foul smell",
        address="Bennett University Gate 2, Greater Noida",
        status=ReportStatus.received_pending_ai.value,
        data_source=DataSource.user_submitted.value,
        consent=True,
        latitude=28.4506,
        longitude=77.5842,
    )
    r2 = Report(
        id="rpt_light002",
        user_id=citizen_user.id,
        description="Broken streetlight pole in darkness",
        address="Pari Chowk Roundabout",
        status=ReportStatus.received_pending_ai.value,
        data_source=DataSource.user_submitted.value,
        consent=True,
        latitude=28.4650,
        longitude=77.5080,
    )
    db_session.add_all([r1, r2])
    db_session.commit()

    res_kw = client.get("/api/complaints", params={"q": "flood"}, headers=headers)
    assert res_kw.status_code == 200, res_kw.text
    ids_kw = [r["id"] for r in res_kw.json()["items"]]
    assert ids_kw == ["rpt_flood001"]

    res_addr = client.get("/api/complaints", params={"q": "pari chowk"}, headers=headers)
    assert res_addr.status_code == 200, res_addr.text
    assert [r["id"] for r in res_addr.json()["items"]] == ["rpt_light002"]

    res_id = client.get("/api/complaints", params={"q": "rpt_flood001"}, headers=headers)
    assert res_id.status_code == 200, res_id.text
    assert [r["id"] for r in res_id.json()["items"]] == ["rpt_flood001"]

    res_empty = client.get("/api/complaints", params={"q": "unmatched_xyz"}, headers=headers)
    assert res_empty.status_code == 200, res_empty.text
    assert res_empty.json()["items"] == []
