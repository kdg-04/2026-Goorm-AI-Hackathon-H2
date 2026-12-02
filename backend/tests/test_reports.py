def _create_analysis_and_plan(client, budget=10000000):
    a = client.post("/api/v1/analysis", json={"complaint_id": "C-0001"})
    aid = a.json()["analysis_id"]
    p = client.post("/api/v1/budget/optimize", json={"budget": budget, "analysis_id": aid})
    pid = p.json()["plan_id"]
    return aid, pid


def test_evaluation(client):
    aid, _ = _create_analysis_and_plan(client)
    r = client.get(f"/api/v1/reports/{aid}/evaluation")
    assert r.status_code == 200
    body = r.json()
    assert body["analysis_id"] == aid
    assert "complaint_summary" in body
    assert "risk_assessment" in body
    assert "missing_data" in body
    assert body["data_meta"]["is_simulation"] is True


def test_evaluation_invalid_id(client):
    r = client.get("/api/v1/reports/bad-id/evaluation")
    assert r.status_code == 422


def test_evaluation_not_found(client):
    r = client.get("/api/v1/reports/A-9999/evaluation")
    assert r.status_code == 404
    assert "재분석" in r.json()["detail"]


def test_comprehensive_report(client):
    aid, pid = _create_analysis_and_plan(client)
    r = client.post(
        "/api/v1/reports/comprehensive",
        json={"plan_id": pid, "analysis_id": aid},
    )
    assert r.status_code == 201
    body = r.json()
    assert body["analysis_id"] == aid
    assert body["plan_id"] == pid
    assert "title" in body
    assert "limitations" in body
    assert body["budget_source"] == "MOCK"
    assert body["data_meta"]["is_simulation"] is True


def test_comprehensive_invalid_plan_id(client):
    r = client.post(
        "/api/v1/reports/comprehensive",
        json={"plan_id": "bad", "analysis_id": "A-0001"},
    )
    assert r.status_code == 422


def test_comprehensive_invalid_analysis_id(client):
    r = client.post(
        "/api/v1/reports/comprehensive",
        json={"plan_id": "P-0001", "analysis_id": "bad"},
    )
    assert r.status_code == 422


def test_comprehensive_not_found_analysis(client):
    r = client.post(
        "/api/v1/reports/comprehensive",
        json={"plan_id": "P-0001", "analysis_id": "A-9999"},
    )
    assert r.status_code == 404


def test_comprehensive_not_found_plan(client):
    a = client.post("/api/v1/analysis", json={"complaint_id": "C-0001"})
    aid = a.json()["analysis_id"]
    r = client.post(
        "/api/v1/reports/comprehensive",
        json={"plan_id": "P-9999", "analysis_id": aid},
    )
    assert r.status_code == 404


def test_expired_analysis_evaluation_409(client):
    from app.routers.analysis import expire_analysis

    aid, _ = _create_analysis_and_plan(client)
    expire_analysis(aid, "만료 테스트")

    r = client.get(f"/api/v1/reports/{aid}/evaluation")
    assert r.status_code == 409
    assert r.json()["code"] == "CONFLICT"


def test_expired_analysis_comprehensive_409(client):
    from app.routers.analysis import expire_analysis

    aid, pid = _create_analysis_and_plan(client)
    expire_analysis(aid, "만료 테스트")

    r = client.post(
        "/api/v1/reports/comprehensive",
        json={"plan_id": pid, "analysis_id": aid},
    )
    assert r.status_code == 409
    assert r.json()["code"] == "CONFLICT"


def test_evaluation_stub_fields(client):
    aid, _ = _create_analysis_and_plan(client)
    r = client.get(f"/api/v1/reports/{aid}/evaluation")
    body = r.json()
    assert body["_stub"] is True
    assert body["_stub_note"] is not None


def test_comprehensive_stub_fields(client):
    aid, pid = _create_analysis_and_plan(client)
    r = client.post(
        "/api/v1/reports/comprehensive",
        json={"plan_id": pid, "analysis_id": aid},
    )
    body = r.json()
    assert body["_stub"] is True
    assert body["_stub_note"] is not None
