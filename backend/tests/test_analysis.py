def test_create_analysis(client):
    r = client.post("/api/v1/analysis", json={"complaint_id": "C-0001"})
    assert r.status_code == 201
    body = r.json()
    assert body["analysis_id"].startswith("A-")
    assert body["complaint_id"] == "C-0001"
    assert 0 <= body["risk_score"] <= 100
    assert body["risk_score_source"] == "MOCK"
    assert body["risk_level_source"] == "MOCK"
    assert body["expired"] is False
    assert body["data_meta"]["is_simulation"] is True


def test_get_analysis(client):
    create = client.post("/api/v1/analysis", json={"complaint_id": "C-0001"})
    aid = create.json()["analysis_id"]

    r = client.get(f"/api/v1/analysis/{aid}")
    assert r.status_code == 200
    assert r.json()["analysis_id"] == aid


def test_analysis_not_found_complaint(client):
    r = client.post("/api/v1/analysis", json={"complaint_id": "C-9999"})
    assert r.status_code == 404


def test_analysis_invalid_complaint_id(client):
    r = client.post("/api/v1/analysis", json={"complaint_id": "invalid"})
    assert r.status_code == 422


def test_analysis_invalid_analysis_id(client):
    r = client.get("/api/v1/analysis/bad-id")
    assert r.status_code == 422


def test_analysis_not_found(client):
    r = client.get("/api/v1/analysis/A-9999")
    assert r.status_code == 404
    assert "재분석" in r.json()["detail"]


def test_expired_analysis_returns_409(client):
    from app.routers.analysis import expire_analysis

    create = client.post("/api/v1/analysis", json={"complaint_id": "C-0001"})
    aid = create.json()["analysis_id"]
    expire_analysis(aid, "데이터 변경으로 만료")

    r = client.get(f"/api/v1/analysis/{aid}")
    assert r.status_code == 409
    body = r.json()
    assert "만료" in body["detail"]
    assert body["code"] == "CONFLICT"


def test_analysis_stub_fields(client):
    r = client.post("/api/v1/analysis", json={"complaint_id": "C-0001"})
    body = r.json()
    assert body["_stub"] is True
    assert body["_stub_note"] is not None


def test_analysis_error_has_code_field(client):
    r = client.get("/api/v1/analysis/bad-id")
    body = r.json()
    assert "code" in body
    assert body["code"] == "VALIDATION_ERROR"

    r2 = client.get("/api/v1/analysis/A-9999")
    body2 = r2.json()
    assert body2["code"] == "NOT_FOUND"
