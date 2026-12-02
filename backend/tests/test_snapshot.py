def test_analysis_snapshot_preserved_after_data_change(client):
    """분석 생성 후 원본 데이터가 바뀌어도 분석 결과는 그대로 조회됨"""
    from app.services import mock_data

    create = client.post("/api/v1/analysis", json={"complaint_id": "C-0001"})
    aid = create.json()["analysis_id"]
    original = create.json()

    mock_data.update_complaint_status("C-0001", "IN_PROGRESS")

    r = client.get(f"/api/v1/analysis/{aid}")
    assert r.status_code == 200
    body = r.json()
    assert body["risk_score"] == original["risk_score"]
    assert body["risk_level"] == original["risk_level"]
    assert body["data_snapshot_time"] == original["data_snapshot_time"]


def test_analysis_has_rule_version_and_snapshot(client):
    r = client.post("/api/v1/analysis", json={"complaint_id": "C-0001"})
    body = r.json()
    assert "rule_version" in body
    assert "data_snapshot_time" in body
    assert body["data_meta"]["snapshot_time"] is not None


def test_budget_has_rule_version_and_snapshot(client):
    r = client.post("/api/v1/budget/optimize", json={"budget": 10000000})
    body = r.json()
    assert "rule_version" in body
    assert "data_snapshot_time" in body
    assert body["data_meta"]["snapshot_time"] is not None


def test_evaluation_has_rule_version_and_snapshot(client):
    a = client.post("/api/v1/analysis", json={"complaint_id": "C-0001"})
    aid = a.json()["analysis_id"]
    r = client.get(f"/api/v1/reports/{aid}/evaluation")
    body = r.json()
    assert "rule_version" in body
    assert "data_snapshot_time" in body


def test_comprehensive_has_rule_version_and_snapshot(client):
    a = client.post("/api/v1/analysis", json={"complaint_id": "C-0001"})
    aid = a.json()["analysis_id"]
    p = client.post("/api/v1/budget/optimize", json={"budget": 10000000, "analysis_id": aid})
    pid = p.json()["plan_id"]
    r = client.post(
        "/api/v1/reports/comprehensive",
        json={"plan_id": pid, "analysis_id": aid},
    )
    body = r.json()
    assert "rule_version" in body
    assert "data_snapshot_time" in body
