from unittest.mock import patch


def test_engine_exception_returns_500_with_code(client):
    """엔진 함수가 예외를 던지면 500 + {"detail","code"} 형식"""
    with patch(
        "app.routers.analysis.engine.assess_risk",
        side_effect=RuntimeError("엔진 연결 실패"),
    ):
        r = client.post("/api/v1/analysis", json={"complaint_id": "C-0001"})
    assert r.status_code == 500
    body = r.json()
    assert "code" in body
    assert body["code"] == "INTERNAL_ERROR"
    assert "detail" in body


def test_budget_engine_exception_returns_500(client):
    with patch(
        "app.routers.budget.engine.optimize_budget",
        side_effect=ValueError("최적화 실패"),
    ):
        r = client.post("/api/v1/budget/optimize", json={"budget": 10000000})
    assert r.status_code == 500
    assert r.json()["code"] == "INTERNAL_ERROR"


def test_evaluation_engine_exception_returns_500(client):
    a = client.post("/api/v1/analysis", json={"complaint_id": "C-0001"})
    aid = a.json()["analysis_id"]
    with patch(
        "app.routers.reports.engine.generate_report",
        side_effect=RuntimeError("평가 생성 실패"),
    ):
        r = client.get(f"/api/v1/reports/{aid}/evaluation")
    assert r.status_code == 500
    assert r.json()["code"] == "INTERNAL_ERROR"


def test_engine_exception_logged(client, caplog):
    """엔진 예외 시 logger.exception으로 서버 로그에 남는지 확인"""
    import logging

    with caplog.at_level(logging.ERROR, logger="app.main"):
        with patch(
            "app.routers.analysis.engine.assess_risk",
            side_effect=RuntimeError("로그 테스트"),
        ):
            r = client.post("/api/v1/analysis", json={"complaint_id": "C-0001"})
    assert r.status_code == 500
    assert any("미처리 예외" in rec.message for rec in caplog.records)
