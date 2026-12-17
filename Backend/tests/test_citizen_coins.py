from app.core.security import create_access_token, hash_password
from app.models.enums import DataSource, Day0Category, IncidentPriority, IncidentStatus, ReportStatus, UserRole
from app.models.incident import Incident, IncidentReport, generate_incident_id
from app.models.report import Report, generate_report_id
from app.models.user import User


def _find_incident_for_report(db_session, report_id: str) -> Incident:
    rep = db_session.query(Report).filter(Report.id == report_id).first()
    if rep and rep.incident_id:
        inc = db_session.query(Incident).filter(Incident.id == rep.incident_id).first()
        if inc:
            return inc
    link = db_session.query(IncidentReport).filter(IncidentReport.report_id == report_id).first()
    assert link is not None, f"Expected incident link for report {report_id}"
    inc = db_session.query(Incident).filter(Incident.id == link.incident_id).first()
    assert inc is not None
    return inc


def test_citizen_coins_zero_on_submit_then_credited_once_on_assign(
    client, db_session, citizen_user, citizen_token, admin_token, department_token
):
    # Unauthenticated and Department access are rejected by RBAC
    assert client.get("/api/citizen/coins").status_code == 401
    assert (
        client.get(
            "/api/citizen/coins",
            headers={"Authorization": f"Bearer {department_token}"},
        ).status_code
        == 403
    )

    # (a) Submit a citizen complaint -> initial coin balance must remain 0
    sub_res = client.post(
        "/api/complaints",
        data={
            "description": "Large pothole near the central market bus stop.",
            "lat": "28.4506",
            "lng": "77.5842",
            "consent": "true",
            "presence_mode": "absent",
        },
        headers={"Authorization": f"Bearer {citizen_token}"},
    )
    assert sub_res.status_code == 201, sub_res.text
    report_id = sub_res.json()["report_id"]

    coins_before = client.get(
        "/api/citizen/coins",
        headers={"Authorization": f"Bearer {citizen_token}"},
    )
    assert coins_before.status_code == 200, coins_before.text
    payload_before = coins_before.json()
    assert payload_before["total_points"] == 0
    assert payload_before["rupee_value"] == 0.0
    assert payload_before["min_redeem_points"] == 100
    assert payload_before["min_redeem_rupees"] == 20
    assert payload_before["points_per_report"] == 20
    assert payload_before["conversion_rate"] == "5 points = ₹1"
    assert payload_before["can_redeem"] is False
    assert payload_before["transactions"] == []

    # (b) Admin assigns the incident to a department -> +20 points credited
    inc = _find_incident_for_report(db_session, report_id)
    assign_res = client.post(
        f"/api/incidents/{inc.id}/assign",
        json={"department_name": "Public Works", "notes": "Dispatch repair crew"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert assign_res.status_code == 200, assign_res.text

    coins_after = client.get(
        "/api/citizen/coins",
        headers={"Authorization": f"Bearer {citizen_token}"},
    )
    assert coins_after.status_code == 200, coins_after.text
    payload_after = coins_after.json()
    assert payload_after["total_points"] == 20
    assert payload_after["rupee_value"] == 4.0
    assert payload_after["can_redeem"] is False
    assert len(payload_after["transactions"]) == 1
    tx = payload_after["transactions"][0]
    assert tx["report_id"] == report_id
    assert tx["incident_id"] == inc.id
    assert tx["points"] == 20
    assert tx["department_name"] == "Public Works"

    # (c) Reassigning the same incident to another department MUST NOT double-credit
    reassign_res = client.post(
        f"/api/incidents/{inc.id}/assign",
        json={"department_name": "General Administration", "notes": "Re-routed"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert reassign_res.status_code == 200, reassign_res.text

    coins_reassigned = client.get(
        "/api/coins/me",
        headers={"Authorization": f"Bearer {citizen_token}"},
    )
    assert coins_reassigned.status_code == 200, coins_reassigned.text
    payload_reassigned = coins_reassigned.json()
    assert payload_reassigned["total_points"] == 20
    assert payload_reassigned["rupee_value"] == 4.0
    assert len(payload_reassigned["transactions"]) == 1


def test_citizen_coins_multi_report_synthetic_exclusion_and_redeem_threshold(
    client, db_session, citizen_user, citizen_token, admin_token
):
    second_citizen = User(
        id="citizen-uuid-0002",
        email="citizen2@urbanpulse.local",
        hashed_password=hash_password("citizen_pass_456"),
        full_name="John Citizen",
        role=UserRole.Citizen,
        is_active=True,
    )
    db_session.add(second_citizen)
    db_session.commit()
    second_token = create_access_token(
        data={
            "sub": second_citizen.id,
            "email": second_citizen.email,
            "role": second_citizen.role.value,
        }
    )

    # Create an incident with 5 user_submitted reports for citizen_user,
    # 1 user_submitted report for second_citizen, and 1 synthetic report owned by citizen_user (excluded).
    inc = Incident(
        id="inc_coin_multi_01",
        title="Multi-report road cave-in",
        category=Day0Category.road_damage.value,
        severity="High",
        priority=IncidentPriority.high.value,
        priority_score=72.0,
        status=IncidentStatus.open.value,
        summary_text="Multi-report road cave-in",
        latitude=28.45,
        longitude=77.58,
    )
    db_session.add(inc)
    db_session.flush()

    for idx in range(5):
        rep = Report(
            id=generate_report_id(),
            user_id=citizen_user.id,
            description=f"Citizen report #{idx + 1}",
            category=Day0Category.road_damage.value,
            latitude=28.45,
            longitude=77.58,
            status=ReportStatus.triaged.value,
            data_source=DataSource.user_submitted.value,
            incident_id=inc.id,
        )
        db_session.add(rep)
        db_session.flush()
        db_session.add(IncidentReport(incident_id=inc.id, report_id=rep.id))

    rep_second = Report(
        id=generate_report_id(),
        user_id=second_citizen.id,
        description="Second citizen corroborating report",
        category=Day0Category.road_damage.value,
        latitude=28.45,
        longitude=77.58,
        status=ReportStatus.triaged.value,
        data_source=DataSource.user_submitted.value,
        incident_id=inc.id,
    )
    db_session.add(rep_second)
    db_session.flush()
    db_session.add(IncidentReport(incident_id=inc.id, report_id=rep_second.id))

    rep_synthetic = Report(
        id=generate_report_id(),
        user_id=citizen_user.id,
        description="Synthetic seeded report must never earn coins",
        category=Day0Category.road_damage.value,
        latitude=28.45,
        longitude=77.58,
        status=ReportStatus.triaged.value,
        data_source=DataSource.sensor.value,
        incident_id=inc.id,
    )
    db_session.add(rep_synthetic)
    db_session.flush()
    db_session.add(IncidentReport(incident_id=inc.id, report_id=rep_synthetic.id))
    db_session.commit()

    assign_res = client.post(
        f"/api/incidents/{inc.id}/assign",
        json={"department_name": "Public Works"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert assign_res.status_code == 200, assign_res.text

    # citizen_user earned 5 * 20 = 100 pts = ₹20 (synthetic excluded) -> can_redeem=True
    c1 = client.get("/api/citizen/coins", headers={"Authorization": f"Bearer {citizen_token}"}).json()
    assert c1["total_points"] == 100
    assert c1["rupee_value"] == 20.0
    assert c1["can_redeem"] is True
    assert len(c1["transactions"]) == 5

    # second_citizen earned 1 * 20 = 20 pts = ₹4
    c2 = client.get("/api/citizen/coins", headers={"Authorization": f"Bearer {second_token}"}).json()
    assert c2["total_points"] == 20
    assert c2["rupee_value"] == 4.0
    assert c2["can_redeem"] is False
    assert len(c2["transactions"]) == 1


def test_status_transition_to_assigned_or_resolved_awards_coins_once(client, db_session, citizen_user, citizen_token, admin_token):
    inc = Incident(
        id=generate_incident_id(),
        title="Garbage dump blocking street",
        summary_text="Large garbage pile near hostel gate",
        category=Day0Category.garbage_sanitation,
        status=IncidentStatus.open,
        priority=IncidentPriority.high,
        severity="High",
        priority_score=70.0,
        latitude=28.45,
        longitude=77.58,
        data_source="user_submitted",
    )
    rep = Report(
        id=generate_report_id(),
        user_id=citizen_user.id,
        description="Large garbage pile near hostel gate",
        category=Day0Category.garbage_sanitation.value,
        latitude=28.45,
        longitude=77.58,
        status=ReportStatus.triaged.value,
        data_source=DataSource.user_submitted.value,
        incident_id=inc.id,
    )
    db_session.add(inc)
    db_session.add(rep)
    db_session.flush()
    db_session.add(IncidentReport(incident_id=inc.id, report_id=rep.id))
    db_session.commit()

    # Transitioning back to 'open' awards 0 coins
    res_open = client.patch(
        f"/api/incidents/{inc.id}/status",
        json={"status": "open", "notes": "Re-opened"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert res_open.status_code == 200
    assert client.get("/api/citizen/coins", headers={"Authorization": f"Bearer {citizen_token}"}).json()["total_points"] == 0

    # Admin updating status to 'assigned' via StatusModal awards +20 coins once
    res_assigned = client.patch(
        f"/api/incidents/{inc.id}/status",
        json={"status": "assigned", "notes": "Dispatched team"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert res_assigned.status_code == 200
    coins = client.get("/api/citizen/coins", headers={"Authorization": f"Bearer {citizen_token}"}).json()
    assert coins["total_points"] == 20
    assert len(coins["transactions"]) == 1

    # Further status transition to 'resolved' + /assign must NOT double-credit
    assert client.patch(
        f"/api/incidents/{inc.id}/status",
        json={"status": "resolved", "notes": "Cleaned up"},
        headers={"Authorization": f"Bearer {admin_token}"},
    ).status_code == 200
    assert client.post(
        f"/api/incidents/{inc.id}/assign",
        json={"department_name": "Solid Waste Management"},
        headers={"Authorization": f"Bearer {admin_token}"},
    ).status_code == 200

    coins_after = client.get("/api/citizen/coins", headers={"Authorization": f"Bearer {citizen_token}"}).json()
    assert coins_after["total_points"] == 20
    assert len(coins_after["transactions"]) == 1
