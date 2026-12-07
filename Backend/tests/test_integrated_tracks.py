import pytest
from httpx import AsyncClient, ASGITransport
from app.main import app


@pytest.mark.asyncio
async def test_track_a_category_analysis():
    from app.config import settings
    from app.services.llm_client import (
        SYSTEM_PROMPT,
        classify_complaint_text,
        rag_llm_client,
        shared_llm_client,
    )
    from unittest.mock import patch

    assert settings.LLM_MODEL == "urbanpulse-classifier"
    assert settings.LLM_USE_FEW_SHOT is False
    assert settings.RAG_LLM_MODEL == "llama3.2:3b"
    assert shared_llm_client.default_model == "urbanpulse-classifier"
    assert rag_llm_client.default_model == "llama3.2:3b"
    assert "Ignore backstory and focus strictly on the PRIMARY actionable municipal hazard" in SYSTEM_PROMPT

    # Verify zero-shot (system + user only), max_tokens=32, json_mode=True
    captured_calls = []
    def fake_chat(messages, model=None, temperature=0.0, max_tokens=128, json_mode=False):
        captured_calls.append((messages, model, temperature, max_tokens, json_mode))
        return '{"category": "road_damage"}'

    with patch.object(shared_llm_client, "chat", side_effect=fake_chat):
        res_zs = classify_complaint_text("Yesterday evening traffic was terrible then scooter dropped in crater")
    assert res_zs["category"] == "road_damage"
    assert res_zs["fallback_used"] is False
    assert res_zs["model_used"] == "urbanpulse-classifier"
    assert len(captured_calls[0][0]) == 2  # zero-shot: system + user only
    assert captured_calls[0][3] == 32
    assert captured_calls[0][4] is True

    # Malformed non-keyword text falls back safely to 'other' with fallback_used=True
    with patch.object(shared_llm_client, "chat", return_value="not valid json"):
        res_bad = classify_complaint_text("Loud DJ speakers near apartment")
    assert res_bad["category"] == "other"
    assert res_bad["fallback_used"] is True

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        res = await ac.post(
            "/api/analyze/category",
            json={"text": "Large pothole outside ABC School causing traffic problems."},
        )
        assert res.status_code == 200
        data = res.json()
        assert data["category"] in [
            "road_damage",
            "garbage_sanitation",
            "streetlight_electrical",
            "water_supply",
            "drainage_flooding",
            "other",
        ]
        assert "department" in data
        assert "fallback_used" in data

        h = await ac.get("/health")
        assert h.status_code == 200
        assert h.json()["classification_model"] == "urbanpulse-classifier"
        assert h.json()["rag_model"] == "llama3.2:3b"


@pytest.mark.asyncio
async def test_track_b_severity_analysis():
    from app.services.ml_severity import clean_text_fn

    # Verify exact Track B v2 normalization rules
    normalized = clean_text_fn("Broken\u2014‘faÃ§ade’\u2013wall  \u201ctest\u201d ")
    assert normalized == "broken - 'facade' - wall \"test\""

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        res = await ac.post(
            "/api/analyze/severity",
            json={
                "text": "Large pothole outside ABC School causing traffic problems.",
                "submitted_at": "2026-11-21T08:30:00Z",
            },
        )
        assert res.status_code == 200
        data = res.json()
        assert data["severity"] == "High"
        assert 0.0 <= data["model_confidence"] <= 1.0
        assert data["model_version"] == "v2"
        assert set(data["class_probabilities"].keys()) == {"Critical", "High", "Low", "Medium"}
        assert abs(sum(data["class_probabilities"].values()) - 1.0) < 0.01

        # uses_time_features = false -> changing submitted_at (e.g. monsoon night) must not alter output
        res_diff_time = await ac.post(
            "/api/analyze/severity",
            json={
                "text": "Large pothole outside ABC School causing traffic problems.",
                "submitted_at": "2026-07-15T23:45:00Z",
            },
        )
        assert res_diff_time.status_code == 200
        assert res_diff_time.json() == data

        # Check metadata / info & health endpoints expose v2 details
        info_res = await ac.get("/api/analyze/severity/info")
        assert info_res.status_code == 200
        info = info_res.json()
        assert info["model_version"] == "v2"
        assert info["uses_time_features"] is False
        assert info["model_loaded"] is True

        health_res = await ac.get("/api/health")
        assert health_res.status_code == 200
        assert health_res.json()["track_b_severity"]["model_version"] == "v2"


@pytest.mark.asyncio
async def test_track_c_evidence_analysis_no_image():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        res = await ac.post(
            "/api/evidence/analyze",
            data={"reported_category": "road_damage"},
        )
        assert res.status_code == 200
        data = res.json()
        assert data["verdict"] == "Not Provided"
        assert data["scoring_weight"] == 0.0


@pytest.mark.asyncio
async def test_track_f_priority_calculate():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        res = await ac.post(
            "/api/priority/calculate",
            json={"S": 75.0, "R": 50.0, "T": 0.0, "L": 100.0, "E": 0.0},
        )
        assert res.status_code == 200
        data = res.json()
        assert data["priority_score"] == 55.0
        assert data["breakdown"] == {"S": 30.0, "R": 10.0, "T": 0.0, "L": 15.0, "E": 0.0}
        assert data["urgent_review_flag"] is False


@pytest.mark.asyncio
async def test_track_f_analytics_hotspots():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        res = await ac.get("/api/analytics/hotspots?category=road_damage&days=30")
        assert res.status_code == 200
        data = res.json()
        assert "clusters" in data
        assert "trends" in data


@pytest.mark.asyncio
async def test_track_f_incidents_match():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        res = await ac.post(
            "/api/incidents/match",
            json={
                "text": "Large pothole outside ABC School causing traffic problems.",
                "category": "road_damage",
                "lat": 28.4506,
                "lng": 77.5842,
            },
        )
        assert res.status_code == 200
        data = res.json()
        assert "candidates" in data
        assert data["category"] == "road_damage"


@pytest.mark.asyncio
async def test_track_f_action_brief_generation():
    from app.services.rag_service import generate_action_brief
    brief = generate_action_brief(
        incident_id="inc_test_1",
        category="road_damage",
        severity="Critical",
        location_context="school_access",
        summary_text="Deep pothole near school entrance"
    )
    assert "brief" in brief
    assert "sources" in brief
    assert brief["disclaimer"] == "Advisory only, not municipal policy."

