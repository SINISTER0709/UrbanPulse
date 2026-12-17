import io
import os
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

import cv2
import numpy as np
import pytest

from app.config import settings
from app.models.action_brief import ActionBrief
from app.models.ai import AIPrediction
from app.models.evidence import ImageEvidence
from app.models.incident import Incident
from app.models.report import Report
from app.services.frame_extractor import extract_frames_from_video_bytes
from app.services.gemini_video import analyze_video_frames_with_gemini


def _build_synthetic_mp4_bytes(duration_sec: float = 4.0, fps: int = 12, width: int = 480, height: int = 360) -> bytes:
    """Create a real textured multi-frame .mp4 video clip in memory with changing patterns so 6 distinct sharp frames are extracted."""
    total_frames = int(duration_sec * fps)
    rng = np.random.default_rng(123)
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".mp4")
    tmp_path = tmp.name
    tmp.close()

    try:
        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
        writer = cv2.VideoWriter(tmp_path, fourcc, float(fps), (width, height))
        assert writer.isOpened(), "OpenCV VideoWriter failed to initialize mp4v codec"
        for idx in range(total_frames):
            base = np.full((height, width, 3), 115, dtype=np.int16)
            noise = rng.integers(-40, 41, size=(height, width, 3), dtype=np.int16)
            frame = np.clip(base + noise, 0, 255).astype(np.uint8)
            # Draw moving/distinct high-contrast road hazard shapes across time
            x_shift = (idx * 8) % (width - 120)
            cv2.rectangle(frame, (x_shift + 20, 80), (x_shift + 110, 210), (35, 35, 40), -1)
            cv2.line(frame, (0, (idx * 11) % height), (width, height - ((idx * 7) % height)), (235, 220, 180), 4)
            cv2.circle(frame, (width // 2, 180), 30 + (idx % 25), (20, 140, 220), 3)
            writer.write(frame)
        writer.release()
        with open(tmp_path, "rb") as f:
            return f.read()
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)


def test_frame_extractor_extracts_up_to_six_frames_and_cleans_temp():
    video_bytes = _build_synthetic_mp4_bytes(duration_sec=4.0, fps=12)
    extraction = extract_frames_from_video_bytes(
        video_bytes,
        suffix=".mp4",
        target_frames=6,
        max_duration_sec=10.0,
        use_yolo=False,
    )
    assert len(extraction["frames"]) == 6
    assert extraction["representative_jpeg_bytes"] is not None
    for idx, frame in enumerate(extraction["frames"], start=1):
        assert frame["rank"] == idx
        assert len(frame["jpeg_bytes"]) > 500


def test_gemini_video_service_sends_six_frames_and_parses_structured_json(monkeypatch):
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-fake-key-never-logged")
    monkeypatch.setattr(settings, "GEMINI_MODEL", "gemini-3.5-flash-lite")

    captured = {}

    class FakeModels:
        def generate_content(self, *, model, contents, config):
            captured["model"] = model
            captured["contents"] = contents
            captured["config"] = config
            return SimpleNamespace(
                parsed=SimpleNamespace(
                    category="road_damage",
                    severity="High",
                    confidence=0.94,
                    generated_description="Deep asphalt pothole across two lanes causing vehicles to swerve.",
                    reasoning="Dominant deep road cavity visible across all sampled frames.",
                )
            )

    class FakeClient:
        def __init__(self, api_key):
            captured["api_key_set"] = bool(api_key)
            self.models = FakeModels()

    dummy_frames = [{"rank": i + 1, "timestamp_sec": float(i), "jpeg_bytes": b"\xff\xd8\xff\xd9"} for i in range(6)]
    with patch("app.services.gemini_video.genai.Client", FakeClient):
        result = analyze_video_frames_with_gemini(dummy_frames)

    assert captured["api_key_set"] is True
    assert captured["model"] == "gemini-3.5-flash-lite"
    # 6 image Parts + 1 prompt string
    assert len(captured["contents"]) == 7
    assert captured["config"].response_mime_type == "application/json"
    assert result["category"] == "road_damage"
    assert result["severity"] == "High"
    assert result["confidence"] == 0.94
    assert "Deep asphalt pothole" in result["generated_description"]


def test_gemini_video_service_falls_back_on_503_to_flash_models(monkeypatch):
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-fake-key-never-logged")
    monkeypatch.setattr(settings, "GEMINI_MODEL", "gemini-4-hydrogen")

    attempted: list[str] = []

    class FakeModels:
        def generate_content(self, *, model, contents, config):
            attempted.append(model)
            if model in ("gemini-4-hydrogen", "gemini-3.5-flash-lite"):
                err = RuntimeError("503 UNAVAILABLE. {'error': {'code': 503, 'status': 'UNAVAILABLE'}}")
                err.code = 503
                raise err
            return SimpleNamespace(
                parsed=SimpleNamespace(
                    category="garbage_sanitation",
                    severity="High",
                    confidence=0.91,
                    generated_description="Large uncollected waste pile blocking roadside.",
                    reasoning="Dominant garbage pile visible across frames.",
                )
            )

    class FakeClient:
        def __init__(self, api_key):
            self.models = FakeModels()

    dummy_frames = [{"rank": i + 1, "timestamp_sec": float(i), "jpeg_bytes": b"\xff\xd8\xff\xd9"} for i in range(6)]
    with patch("app.services.gemini_video.genai.Client", FakeClient):
        result = analyze_video_frames_with_gemini(dummy_frames)

    assert attempted == ["gemini-4-hydrogen", "gemini-3.5-flash-lite", "gemini-3.5-flash"]
    assert result["model_name"] == "gemini-3.5-flash"
    assert result["category"] == "garbage_sanitation"


def test_gemini_video_service_does_not_fallback_on_401_auth_error(monkeypatch):
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "bad-key")
    monkeypatch.setattr(settings, "GEMINI_MODEL", "gemini-4-hydrogen")

    attempted: list[str] = []

    class FakeModels:
        def generate_content(self, *, model, contents, config):
            attempted.append(model)
            err = RuntimeError("401 UNAUTHENTICATED: API key invalid")
            err.code = 401
            raise err

    class FakeClient:
        def __init__(self, api_key):
            self.models = FakeModels()

    dummy_frames = [{"rank": 1, "timestamp_sec": 0.0, "jpeg_bytes": b"\xff\xd8\xff\xd9"}]
    with patch("app.services.gemini_video.genai.Client", FakeClient):
        with pytest.raises(RuntimeError, match="401"):
            analyze_video_frames_with_gemini(dummy_frames)

    assert attempted == ["gemini-4-hydrogen"]


def test_video_complaint_valid_classification_track_f_and_coins(client, db_session, citizen_token, admin_token):
    video_bytes = _build_synthetic_mp4_bytes(duration_sec=4.0, fps=12)

    # Unauthenticated and non-consented requests must fail cleanly
    assert (
        client.post(
            "/api/complaints/video",
            data={"lat": "28.4506", "lng": "77.5842", "consent": "true"},
            files={"video": ("clip.mp4", io.BytesIO(video_bytes), "video/mp4")},
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/complaints/video",
            data={"lat": "28.4506", "lng": "77.5842", "consent": "false"},
            files={"video": ("clip.mp4", io.BytesIO(video_bytes), "video/mp4")},
            headers={"Authorization": f"Bearer {citizen_token}"},
        ).status_code
        == 400
    )

    mock_analysis = {
        "category": "drainage_flooding",
        "severity": "Critical",
        "confidence": 0.93,
        "generated_description": "Severe sewage and stormwater flooding blocking the main residential intersection.",
        "reasoning": "Standing dirty floodwater submerging lane dominates over minor roadside litter (highest operational urgency).",
        "model_name": "gemini-3.5-flash-lite",
    }

    with patch("app.services.gemini_video.analyze_video_frames_with_gemini", return_value=mock_analysis):
        res = client.post(
            "/api/complaints/video",
            data={"lat": "28.4506", "lng": "77.5842", "consent": "true", "address": "Sector 14 Main Road"},
            files={"video": ("civic_clip.mp4", io.BytesIO(video_bytes), "video/mp4")},
            headers={"Authorization": f"Bearer {citizen_token}"},
        )

    assert res.status_code == 201, res.text
    body = res.json()
    assert body["category"] == "drainage_flooding"
    assert body["severity"] == "Critical"
    assert body["frames_analyzed"] == 6
    assert body["generated_description"] == mock_analysis["generated_description"]

    report_id = body["report_id"]
    incident_id = body["incident_id"]
    assert report_id.startswith("rpt_")
    assert incident_id.startswith("inc_")

    rep = db_session.query(Report).filter(Report.id == report_id).first()
    assert rep is not None
    assert rep.description == mock_analysis["generated_description"]
    assert rep.category.value == "drainage_flooding"
    assert rep.data_source == "user_submitted"

    inc = db_session.query(Incident).filter(Incident.id == incident_id).first()
    assert inc is not None
    # Track A/B must NOT overwrite Gemini's category/severity; Critical sets urgent_review_flag
    assert inc.category.value == "drainage_flooding"
    assert inc.severity == "Critical"
    assert inc.urgent_review_flag is True
    assert inc.priority_score > 0

    pred = db_session.query(AIPrediction).filter(AIPrediction.report_id == report_id).first()
    assert pred is not None
    assert pred.data_source == "gemini_video_multimodal"
    assert pred.raw_response["predicted_severity"] == "Critical"
    assert pred.raw_response["model_name"] == "gemini-3.5-flash-lite"

    ev = db_session.query(ImageEvidence).filter(ImageEvidence.report_id == report_id).first()
    assert ev is not None
    assert ev.verification_status == "Visual Match"

    ev_rows = db_session.query(ImageEvidence).filter(ImageEvidence.report_id == report_id).all()
    video_ev = next((r for r in ev_rows if r.data_source == "live_video_clip"), None)
    assert video_ev is not None
    assert video_ev.file_name.endswith(".mp4")
    assert video_ev.mime_type == "video/mp4"
    assert os.path.exists(video_ev.file_path)
    assert body.get("video_url") == f"/uploads/{video_ev.file_name}"

    # Admin incident endpoint exposes separated videos (full clip) and photos (keyframe only), and /uploads streams video
    inc_detail = client.get(f"/api/incidents/{incident_id}", headers={"Authorization": f"Bearer {admin_token}"})
    assert inc_detail.status_code == 200, inc_detail.text
    inc_json = inc_detail.json()
    assert body["video_url"] in inc_json["videos"]
    assert all(p.endswith(".jpg") for p in inc_json["photos"])
    assert body["video_url"] not in inc_json["photos"]
    assert inc_json["linked_reports"][0]["videos"] == [body["video_url"]]

    stream_res = client.get(body["video_url"])
    assert stream_res.status_code == 200
    assert stream_res.content == video_bytes

    brief = db_session.query(ActionBrief).filter(ActionBrief.incident_id == incident_id).first()
    assert brief is not None

    # Coin system must still award +20 points when Admin assigns the video-reported incident
    assign_res = client.post(
        f"/api/incidents/{incident_id}/assign",
        json={"department_name": "Stormwater Drainage Department"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert assign_res.status_code == 200, assign_res.text
    coins_res = client.get("/api/citizen/coins", headers={"Authorization": f"Bearer {citizen_token}"}).json()
    assert coins_res["total_points"] == 20
    assert coins_res["rupee_value"] == 4.0


def test_video_complaint_multi_issue_never_returns_other_and_other_rejects_without_db_write(
    client, db_session, citizen_token
):
    video_bytes = _build_synthetic_mp4_bytes(duration_sec=4.0, fps=12)

    # Multi-issue tie-breaker: Gemini resolves potholes + waterlogging + litter to single highest-weight core category
    multi_issue_analysis = {
        "category": "streetlight_electrical",
        "severity": "Critical",
        "confidence": 0.91,
        "generated_description": "Snapped live electrical cable sparking beside roadside litter and puddles.",
        "reasoning": "Electrical shock hazard carries highest urgency weight over nearby litter and water.",
        "model_name": "gemini-3.5-flash-lite",
    }
    with patch("app.services.gemini_video.analyze_video_frames_with_gemini", return_value=multi_issue_analysis):
        multi_res = client.post(
            "/api/complaints/video",
            data={"lat": "28.4600", "lng": "77.5900", "consent": "true"},
            files={"video": ("multi.mp4", io.BytesIO(video_bytes), "video/mp4")},
            headers={"Authorization": f"Bearer {citizen_token}"},
        )
    assert multi_res.status_code == 201
    assert multi_res.json()["category"] == "streetlight_electrical"
    assert multi_res.json()["category"] != "other"

    before_reports = db_session.query(Report).count()
    before_incidents = db_session.query(Incident).count()
    before_preds = db_session.query(AIPrediction).count()

    # Non-civic / unclear video classified as 'other' must NOT write DB records and must ask citizen to re-record
    other_analysis = {
        "category": "other",
        "severity": "Low",
        "confidence": 0.72,
        "generated_description": "Indoor table surface with no visible municipal infrastructure hazard.",
        "reasoning": "No road damage, garbage, electrical hazard, water leak, or flooding visible.",
        "model_name": "gemini-3.5-flash-lite",
    }
    with patch("app.services.gemini_video.analyze_video_frames_with_gemini", return_value=other_analysis):
        rej_res = client.post(
            "/api/complaints/video",
            data={"lat": "28.4600", "lng": "77.5900", "consent": "true"},
            files={"video": ("irrelevant.mp4", io.BytesIO(video_bytes), "video/mp4")},
            headers={"Authorization": f"Bearer {citizen_token}"},
        )

    assert rej_res.status_code == 200
    rej_body = rej_res.json()
    assert rej_body["status"] == "rerecord_required"
    assert rej_body["category"] == "other"
    assert rej_body["report_id"] is None
    assert "re-record" in rej_body["message"].lower()

    assert db_session.query(Report).count() == before_reports
    assert db_session.query(Incident).count() == before_incidents
    assert db_session.query(AIPrediction).count() == before_preds
