import pytest


def test_optimize_basic(client):
    r = client.post("/api/v1/budget/optimize", json={"budget": 10000000})
    assert r.status_code == 201
    body = r.json()
    assert body["plan_id"].startswith("P-")
    assert body["budget"] == 10000000
    assert body["total_cost"] <= body["budget"]
    assert body["remaining_budget"] == body["budget"] - body["total_cost"]
    assert "selected" in body
    assert "unselected" in body
    assert "baseline_comparison" in body
    assert body["data_meta"]["is_simulation"] is True


def test_optimize_negative_budget(client):
    r = client.post("/api/v1/budget/optimize", json={"budget": -1})
    assert r.status_code == 422


def test_optimize_zero_budget(client):
    r = client.post("/api/v1/budget/optimize", json={"budget": 0})
    assert r.status_code == 422


def test_optimize_over_max_budget(client):
    r = client.post("/api/v1/budget/optimize", json={"budget": 200000000000})
    assert r.status_code == 422


def test_optimize_safety_mandatory_exceeds(client):
    r = client.post("/api/v1/budget/optimize", json={"budget": 100})
    assert r.status_code == 201
    body = r.json()
    assert body["feasible"] is False
    assert body["infeasible_reason"] is not None


def test_optimize_null_cost_not_zero(client):
    r = client.post("/api/v1/budget/optimize", json={"budget": 50000000})
    assert r.status_code == 201
    body = r.json()
    for target in body["unselected"]:
        if target["estimated_cost"] is None:
            assert target["cost_unknown_reason"] is not None


def test_optimize_with_analysis_id(client):
    analysis = client.post("/api/v1/analysis", json={"complaint_id": "C-0001"})
    aid = analysis.json()["analysis_id"]

    r = client.post("/api/v1/budget/optimize", json={"budget": 10000000, "analysis_id": aid})
    assert r.status_code == 201
    assert r.json()["analysis_id"] == aid


def test_optimize_invalid_analysis_id(client):
    r = client.post("/api/v1/budget/optimize", json={"budget": 10000000, "analysis_id": "bad"})
    assert r.status_code == 422


def test_optimize_not_found_analysis(client):
    r = client.post("/api/v1/budget/optimize", json={"budget": 10000000, "analysis_id": "A-9999"})
    assert r.status_code == 404


def test_baseline_comparison_included(client):
    r = client.post("/api/v1/budget/optimize", json={"budget": 10000000})
    body = r.json()
    bc = body["baseline_comparison"]
    assert "optimized_targets_count" in bc
    assert "baseline_targets_count" in bc
    assert "baseline_assumption" in bc
    assert "baseline_source" in bc


def test_expired_analysis_budget_409(client):
    from app.routers.analysis import expire_analysis

    a = client.post("/api/v1/analysis", json={"complaint_id": "C-0001"})
    aid = a.json()["analysis_id"]
    expire_analysis(aid, "만료 테스트")

    r = client.post(
        "/api/v1/budget/optimize",
        json={"budget": 10000000, "analysis_id": aid},
    )
    assert r.status_code == 409
    assert r.json()["code"] == "CONFLICT"


def test_null_risk_score_in_unselected(client):
    """C-0006은 risk_score=null — unselected에 사유와 함께 나와야 함"""
    r = client.post("/api/v1/budget/optimize", json={"budget": 50000000})
    body = r.json()
    all_targets = body["selected"] + body["unselected"]
    r0005 = [t for t in all_targets if t["repair_target_id"] == "R-0005"]
    assert len(r0005) == 1
    target = r0005[0]
    assert target["risk_score"] is None
    assert target["risk_score_unknown_reason"] is not None
    assert "현장 확인" in target["risk_score_unknown_reason"]
    assert target in body["unselected"]


def test_budget_stub_fields(client):
    r = client.post("/api/v1/budget/optimize", json={"budget": 10000000})
    body = r.json()
    assert body["_stub"] is True
    assert body["_stub_note"] is not None


def test_critical_null_cost_feasible_null(client):
    """CRITICAL 대상의 cost가 null이면 feasible=null, 사유에 비용 미상 건수 표시"""
    from app.services import mock_data

    mock_data._load_complaints().append({
        "complaint_id": "C-0099",
        "repair_target_id": "R-0099",
        "damage_type": "POTHOLE",
        "description": "CRITICAL + 비용 미상 테스트용",
        "location": None,
        "location_missing_reason": "테스트",
        "reporter": "테스트",
        "status": "PENDING",
        "risk_level": "CRITICAL",
        "risk_level_source": "MOCK",
        "risk_score": 99.0,
        "risk_score_source": "MOCK",
        "cost": None,
        "cost_source": None,
        "cost_unknown_reason": "비용 미확인 테스트",
        "received_at": "2025-03-20T00:00:00",
        "updated_at": "2025-03-20T00:00:00",
        "data_source": "MOCK",
        "related_complaint_ids": [],
        "accident_history_nearby": None,
        "vulnerable_facilities_nearby": None,
    })

    r = client.post("/api/v1/budget/optimize", json={"budget": 100000000})
    body = r.json()
    assert body["feasible"] is None
    assert "비용 미상" in body["infeasible_reason"]
    assert "1건" in body["infeasible_reason"]


def test_repave_cost_fills_null_cost(client):
    """stub에서 repave_cost_per_m2_won을 보내도 비용 계산은 엔진 담당 — null 유지"""
    r = client.post(
        "/api/v1/budget/optimize",
        json={"budget": 50000000, "repave_cost_per_m2_won": 50000},
    )
    assert r.status_code == 201
    body = r.json()
    all_targets = body["selected"] + body["unselected"]
    r0005 = [t for t in all_targets if t["repair_target_id"] == "R-0005"]
    assert len(r0005) == 1
    target = r0005[0]
    assert target["estimated_cost"] is None
    assert target["cost_unknown_reason"] is not None


def test_repave_cost_not_sent_keeps_null(client):
    """repave_cost_per_m2_won을 안 보내면 null cost는 null 유지"""
    r = client.post("/api/v1/budget/optimize", json={"budget": 50000000})
    body = r.json()
    all_targets = body["selected"] + body["unselected"]
    r0005 = [t for t in all_targets if t["repair_target_id"] == "R-0005"]
    target = r0005[0]
    assert target["estimated_cost"] is None
    assert target["cost_unknown_reason"] is not None


def test_baseline_uses_received_at_order(client):
    """baseline은 접수순(received_at 오름차순)으로 선정한다"""
    r = client.post("/api/v1/budget/optimize", json={"budget": 50000000})
    body = r.json()
    bc = body["baseline_comparison"]
    assert "접수순" in bc["baseline_assumption"]


def test_repave_cost_zero_rejected(client):
    """repave_cost_per_m2_won=0은 422"""
    r = client.post(
        "/api/v1/budget/optimize",
        json={"budget": 50000000, "repave_cost_per_m2_won": 0},
    )
    assert r.status_code == 422


def test_per_repair_cost_field_accepted(client):
    """per_repair_cost_won 필드 수용"""
    r = client.post(
        "/api/v1/budget/optimize",
        json={"budget": 50000000, "per_repair_cost_won": 300000},
    )
    assert r.status_code == 201
