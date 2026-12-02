"""어댑터 단위 테스트 — 샘플 입출력 검증 + stub fallback + 엔진 통합."""

import json
import os
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest

FIXTURES = Path(__file__).parent / "fixtures"

_HAS_ENGINE = os.environ.get("CITYFLOW_DATA_DIR") is not None
NOT_VERIFIED_REASON = "CITYFLOW_DATA_DIR 미설정 — 엔진 통합 테스트 NOT_VERIFIED"


@pytest.fixture
def sample_input():
    with open(FIXTURES / "sample_input.json", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture
def sample_output():
    with open(FIXTURES / "sample_output.json", encoding="utf-8") as f:
        return json.load(f)


# --- stub 전용 테스트 (client fixture가 엔진을 강제 비활성화) ---


def test_stub_fallback_when_no_env(client):
    """client fixture → stub 강제 모드"""
    from app.engine import adapter
    assert adapter._using_stub is True


def test_stub_assess_risk_returns_stub_fields(client):
    """stub 모드에서 assess_risk → _stub=True"""
    r = client.post("/api/v1/analysis", json={"complaint_id": "C-0001"})
    assert r.status_code == 201
    body = r.json()
    assert body["_stub"] is True


def test_stub_optimize_returns_stub_fields(client):
    """stub 모드에서 optimize_budget → _stub=True"""
    r = client.post("/api/v1/budget/optimize", json={"budget": 10000000})
    assert r.status_code == 201
    assert r.json()["_stub"] is True


def test_stub_report_evaluation_returns_stub(client):
    """stub 모드에서 개별 평가서 → _stub=True"""
    a = client.post("/api/v1/analysis", json={"complaint_id": "C-0001"})
    aid = a.json()["analysis_id"]
    r = client.get(f"/api/v1/reports/{aid}/evaluation")
    assert r.status_code == 200
    assert r.json()["_stub"] is True


def test_stub_report_comprehensive_returns_stub(client):
    """stub 모드에서 종합 보고서 → _stub=True"""
    a = client.post("/api/v1/analysis", json={"complaint_id": "C-0001"})
    aid = a.json()["analysis_id"]
    p = client.post("/api/v1/budget/optimize", json={"budget": 10000000, "analysis_id": aid})
    pid = p.json()["plan_id"]
    r = client.post(
        "/api/v1/reports/comprehensive",
        json={"plan_id": pid, "analysis_id": aid},
    )
    assert r.status_code == 201
    assert r.json()["_stub"] is True


# --- 샘플 형식 검증 (fixture 데이터, 엔진 불필요) ---


def test_sample_output_assess_risk_shape(sample_output):
    """엔진 sample_output의 assess_risk 출력 형식 검증"""
    risk = sample_output["assess_risk"]
    assert "items" in risk
    assert "metadata" in risk
    for item in risk["items"]:
        assert "cluster_id" in item
        assert "risk_score" in item
        assert "risk_rank" in item
        assert "method" in item
        assert "components" in item


def test_sample_output_estimate_cost_shape(sample_output):
    """엔진 sample_output의 estimate_cost 출력 형식 검증"""
    cost = sample_output["estimate_cost"]
    assert "items" in cost
    assert "cost_params_used" in cost
    for item in cost["items"]:
        assert "cluster_id" in item
        assert "initial_repair_cost" in item
        assert "total_project_cost_won" in item
        init = item["initial_repair_cost"]
        assert "value_won" in init
        assert "basis" in init


def test_sample_output_optimize_shape(sample_output):
    """엔진 sample_output의 optimize_budget 출력 형식 검증"""
    opt = sample_output["optimize_budget"]
    assert opt["status"] == "optimal"
    assert "budget" in opt
    assert "selected" in opt
    assert "held" in opt
    for s in opt["selected"]:
        assert "candidate_id" in s
        assert "cost_won" in s
        assert "benefit_won" in s
        assert "bc_ratio" in s


def test_sample_output_compare_baselines_shape(sample_output):
    """엔진 sample_output의 compare_baselines 출력 형식 검증"""
    cmp = sample_output["compare_baselines"]
    assert "cityflow" in cmp
    assert "baselines" in cmp
    assert "receipt_order" in cmp["baselines"]
    bl = cmp["baselines"]["receipt_order"]
    assert "selected_ids" in bl
    assert "total_cost_won" in bl


def test_sample_input_clusters_have_lat_lon(sample_input):
    """샘플 입력의 clusters에 lat/lon 필드 존재"""
    for c in sample_input["assess_risk_input"]["clusters"]:
        assert "lat" in c
        assert "lon" in c
        assert "id" in c


# --- 단위 테스트 ---


def test_basis_mapping():
    """소문자 basis → 대문자 매핑 (INPUT 포함)"""
    from app.engine.adapter import _map_basis

    assert _map_basis("estimated") == "ESTIMATED"
    assert _map_basis("actual") == "ACTUAL"
    assert _map_basis("input") == "INPUT"
    assert _map_basis("mock") == "MOCK"
    assert _map_basis("unknown") == "UNKNOWN"
    assert _map_basis(None) is None


def test_complaint_to_cluster_lat_lng():
    """location.lat/lng → cluster lat/lon 변환"""
    from app.engine.adapter import _complaint_to_cluster

    complaint = {
        "complaint_id": "C-0001",
        "repair_target_id": "R-0001",
        "location": {"lat": 35.87, "lng": 128.60},
        "received_at": "2025-01-15T09:00:00",
    }
    cluster = _complaint_to_cluster(complaint)
    assert cluster["lat"] == 35.87
    assert cluster["lon"] == 128.60
    assert cluster["id"] == "R-0001"
    assert cluster["earliest_receipt_date"] == "2025-01-15"


def test_complaint_to_cluster_null_coords():
    """좌표 없으면 lat/lon이 None"""
    from app.engine.adapter import _complaint_to_cluster

    complaint = {
        "complaint_id": "C-0002",
        "repair_target_id": "R-0002",
        "location": None,
        "received_at": "2025-02-10T09:00:00",
    }
    cluster = _complaint_to_cluster(complaint)
    assert cluster["lat"] is None
    assert cluster["lon"] is None


def test_complaint_to_cluster_passthrough_fields():
    """엔진 필드가 있으면 그대로 전달"""
    from app.engine.adapter import _complaint_to_cluster

    complaint = {
        "complaint_id": "C-0003",
        "location": {"lat": 35.0, "lng": 128.0},
        "received_at": "2025-01-01T00:00:00",
        "record_count": 8,
        "recur_count": 3,
        "early_recur_count": 1,
    }
    cluster = _complaint_to_cluster(complaint)
    assert cluster["record_count"] == 8
    assert cluster["recur_count"] == 3
    assert cluster["early_recur_count"] == 1


def test_adapter_validation_error_to_422(client):
    """AdapterValidationError → 422 VALIDATION_ERROR"""
    from app.engine.adapter import AdapterValidationError

    with patch(
        "app.routers.budget.engine.optimize_budget",
        side_effect=AdapterValidationError("잘못된 가중치", field="weights"),
    ):
        r = client.post("/api/v1/budget/optimize", json={"budget": 10000000})
    assert r.status_code == 422
    assert r.json()["code"] == "VALIDATION_ERROR"


def test_adapter_engine_error_to_500(client):
    """AdapterEngineError → 500 ENGINE_ERROR"""
    from app.engine.adapter import AdapterEngineError

    with patch(
        "app.routers.budget.engine.optimize_budget",
        side_effect=AdapterEngineError("모델 파일 없음"),
    ):
        r = client.post("/api/v1/budget/optimize", json={"budget": 10000000})
    assert r.status_code == 500
    assert r.json()["code"] == "ENGINE_ERROR"


def test_cluster_id_format_uses_d_prefix(sample_input):
    """군집 ID는 D-YYYYMMDD-NNNN 형식"""
    for c in sample_input["assess_risk_input"]["clusters"]:
        assert c["id"].startswith("D-"), f"군집 ID가 D-로 시작해야 함: {c['id']}"


# --- 엔진 통합 테스트 (CITYFLOW_DATA_DIR 필요, stub 아닌 상태) ---


@pytest.fixture
def engine_adapter():
    """엔진 활성화 상태로 adapter 반환. 엔진 없으면 skip."""
    if not _HAS_ENGINE:
        pytest.skip(NOT_VERIFIED_REASON)
    from app.engine import adapter

    orig = adapter._using_stub
    adapter._using_stub = False
    yield adapter
    adapter._using_stub = orig


@pytest.mark.skipif(not _HAS_ENGINE, reason=NOT_VERIFIED_REASON)
class TestEngineIntegration:
    """실제 엔진 통합 테스트. CITYFLOW_DATA_DIR가 있어야 실행."""

    def test_assess_risk_matches_sample(self, sample_input, sample_output, engine_adapter):
        """assess_risk: 전체 배치 호출 → risk_score가 sample_output과 일치"""
        clusters = sample_input["assess_risk_input"]["clusters"]
        complaints = [
            {
                "repair_target_id": c["id"],
                "location": {"lat": c["lat"], "lng": c["lon"]},
                "received_at": c.get("earliest_receipt_date"),
                **{k: c[k] for k in (
                    "record_count", "recur_count", "early_recur_count",
                    "repair_area_m2",
                ) if k in c},
                **{k: c[k] for k in (
                    "last_completion_date", "crew_cutting_ratio",
                    "nearby_cluster_count", "lane_count", "direction",
                ) if k in c},
            }
            for c in clusters
        ]
        batch_result = engine_adapter.assess_risk_batch(complaints)

        expected = {
            item["cluster_id"]: item["risk_score"]
            for item in sample_output["assess_risk"]["items"]
        }
        sample_method = sample_output["assess_risk"]["items"][0].get("method", "rule")
        for cid, exp_score in expected.items():
            assert cid in batch_result, f"{cid} 누락"
            actual = batch_result[cid]
            assert actual["_stub"] is False
            assert actual["risk_score_source"] == "ESTIMATED"
            assert actual["method"] in ("rule", "model")
            assert "engine_risk_level" in actual
            if actual["method"] == sample_method:
                assert actual["risk_score"] == pytest.approx(exp_score, abs=0.05), (
                    f"{cid}: risk_score 불일치"
                )
            else:
                assert actual["risk_score"] is not None

    def test_estimate_cost_matches_sample(self, sample_input, sample_output, engine_adapter):
        """estimate_cost: total_project_cost_won이 sample_output과 일치"""
        clusters = sample_input["assess_risk_input"]["clusters"]
        cost_params = sample_input["estimate_cost_input"]
        targets = [
            {
                "repair_target_id": c["id"],
                "location": {"lat": c["lat"], "lng": c["lon"]},
                "received_at": c.get("earliest_receipt_date"),
                **{k: c[k] for k in c if k not in ("id", "lat", "lon")},
            }
            for c in clusters
        ]
        result = engine_adapter.estimate_cost(
            targets,
            repave_cost_per_m2_won=cost_params.get("repave_cost_per_m2_won"),
            per_repair_cost_won=cost_params.get("per_repair_cost_won"),
        )
        expected = {
            item["cluster_id"]: item["total_project_cost_won"]
            for item in sample_output["estimate_cost"]["items"]
        }
        for item in result["items"]:
            cid = item["cluster_id"]
            assert item["total_project_cost_won"] == expected[cid], (
                f"{cid}: total_project_cost_won 불일치"
            )

    def test_optimize_budget_selected_ids(self, sample_input, sample_output, engine_adapter):
        """optimize_budget: 엔진 클러스터로 최적화 호출 → selected 존재 + raw result 확인"""
        engine_clusters = engine_adapter.load_engine_clusters()
        if not engine_clusters:
            pytest.skip("엔진 클러스터 파일 없음")
        complaints = engine_adapter.load_engine_complaints() or []
        statuses = {c["complaint_id"]: c.get("status") for c in complaints}
        areas = {c["complaint_id"]: c.get("repair_area_m2") for c in complaints}
        dates = {c["complaint_id"]: c.get("received_at") for c in complaints}
        # per_repair_cost_won 6,600원: 비교단가 55,000원/㎡ × 완료기록 면적 중앙값 0.12㎡/건
        # recurrence_reduction_rate 0.1: 엔진 cost_scenarios.py 기본 가정
        # 출처: engine-3.1/cost-reference.md §완료 면적 분포, cost_scenarios.py
        result = engine_adapter.optimize_budget(
            5_000_000,
            [],
            repave_cost_per_m2_won=55_000,
            per_repair_cost_won=6_600,
            recurrence_reduction_rate=0.1,
            engine_clusters=engine_clusters,
            complaint_statuses=statuses,
            complaint_repair_areas_m2=areas,
            complaint_received_dates=dates,
        )
        assert result["status"] in ("optimal", "feasible"), f"status={result['status']}"
        assert len(result["selected"]) > 0, "selected가 비어있음"
        assert result["_raw_optimize_result"].get("budget") is not None

    def test_compare_baselines_has_receipt_order(self, sample_input, sample_output, engine_adapter):
        """compare_baselines: 엔진 raw optimize_result로 호출 → receipt_order 존재"""
        opt_result = sample_output["optimize_budget"]
        candidates = [
            {
                "id": s["candidate_id"],
                "total_project_cost_won": s["cost_won"],
                "weighted_benefit_won": s["benefit_won"],
                "sector": s.get("sector", "road"),
                "risk_score": 0.5,
                "method": "rule",
            }
            for s in sample_output["optimize_budget"]["selected"]
        ]
        result = engine_adapter.compare_baselines(
            optimize_result=opt_result,
            candidates=candidates,
            baselines=["receipt_order"],
        )
        assert "baselines" in result
        assert "receipt_order" in result["baselines"]
        bl = result["baselines"]["receipt_order"]
        assert "selected_ids" in bl
        assert "total_cost_won" in bl

    def test_generate_report_budget_summary(self, sample_output, engine_adapter):
        """generate_report(budget_summary): 에러 없이 반환"""
        result = engine_adapter.generate_report(
            kind="budget_summary",
            optimize_result=sample_output["optimize_budget"],
        )
        assert result is not None
        assert result.get("_stub") is not True


# --- 엔진 모드 API 전체 플로우 테스트 (CITYFLOW_DATA_DIR 필요) ---


@pytest.fixture
def engine_client():
    """엔진 활성화 상태로 TestClient 반환. 엔진 없으면 skip."""
    if not _HAS_ENGINE:
        pytest.skip(NOT_VERIFIED_REASON)
    from app.engine import adapter
    from app.routers import analysis

    orig_stub = adapter._using_stub
    orig_batch = analysis._batch_done
    adapter._using_stub = False
    adapter._risk_cache.clear()
    analysis._batch_done = False

    from app.main import app
    from fastapi.testclient import TestClient

    yield TestClient(app)

    adapter._using_stub = orig_stub
    adapter._risk_cache.clear()
    analysis._batch_done = orig_batch


@pytest.mark.skipif(not _HAS_ENGINE, reason=NOT_VERIFIED_REASON)
class TestEngineAPIFlow:
    """엔진 모드에서 API 전체 플로우: 분석 → 예산 → 평가서 → 종합. 500 없어야 함."""

    def test_analysis_no_500(self, engine_client):
        """POST /analysis → 500이 아닌 응답"""
        r = engine_client.post("/api/v1/analysis", json={"complaint_id": "C-0001"})
        assert r.status_code != 500, f"분석 500: {r.text}"
        assert r.status_code == 201
        body = r.json()
        assert body["_stub"] is False
        assert body["risk_score_source"] is None or body["risk_score_source"] != "MOCK"

    def test_analysis_risk_level_normalized(self, engine_client):
        """엔진 risk_level이 우리 목록에 없으면 null + engine_risk_level 보존"""
        r = engine_client.post("/api/v1/analysis", json={"complaint_id": "C-0001"})
        assert r.status_code == 201
        body = r.json()
        if body["risk_level"] is not None:
            assert body["risk_level"] in ("LOW", "MEDIUM", "HIGH", "CRITICAL")
        if body.get("engine_risk_level") is not None:
            assert isinstance(body["engine_risk_level"], str)

    def test_optimize_no_500(self, engine_client):
        """POST /budget/optimize → 500이 아닌 응답"""
        r = engine_client.post(
            "/api/v1/budget/optimize", json={"budget": 10000000}
        )
        assert r.status_code != 500, f"예산 최적화 500: {r.text}"
        assert r.status_code == 201
        body = r.json()
        assert "baseline_comparison" in body

    def test_optimize_no_candidates_status(self, engine_client):
        """가짜 민원은 record_count 없어 후보 0개 → no_candidates 상태"""
        r = engine_client.post(
            "/api/v1/budget/optimize", json={"budget": 10000000}
        )
        assert r.status_code == 201
        body = r.json()
        bc = body["baseline_comparison"]
        if not body["selected"]:
            assert bc.get("status") == "no_candidates"
            assert bc.get("no_candidates_reason") is not None

    def test_full_flow_no_500(self, engine_client):
        """분석 → 예산 → 평가서 → 종합 전체 플로우, 500 하나도 없어야 함"""
        r1 = engine_client.post("/api/v1/analysis", json={"complaint_id": "C-0001"})
        assert r1.status_code == 201, f"분석 실패: {r1.status_code} {r1.text}"
        aid = r1.json()["analysis_id"]

        r2 = engine_client.post(
            "/api/v1/budget/optimize",
            json={"budget": 10000000, "analysis_id": aid},
        )
        assert r2.status_code == 201, f"예산 실패: {r2.status_code} {r2.text}"
        pid = r2.json()["plan_id"]

        r3 = engine_client.get(f"/api/v1/reports/{aid}/evaluation")
        assert r3.status_code == 200, f"평가서 실패: {r3.status_code} {r3.text}"

        r4 = engine_client.post(
            "/api/v1/reports/comprehensive",
            json={"plan_id": pid, "analysis_id": aid},
        )
        assert r4.status_code == 201, f"종합 보고서 실패: {r4.status_code} {r4.text}"

    def test_unselected_has_skip_reason(self, engine_client):
        """record_count 없는 가짜 민원은 unselected에 사유와 함께"""
        r = engine_client.post(
            "/api/v1/budget/optimize", json={"budget": 50000000}
        )
        assert r.status_code == 201
        body = r.json()
        for t in body["unselected"]:
            assert t.get("reason") is not None
            if t.get("risk_score") is None:
                assert t.get("risk_score_unknown_reason") is not None


@pytest.mark.skipif(not _HAS_ENGINE, reason=NOT_VERIFIED_REASON)
class TestEngineNoFallback:
    """Python 3.12 + sklearn 1.8 환경: ML 모델·보고서가 fallback을 타지 않아야 함."""

    def test_model_loads_without_fallback(self):
        from app.engine import adapter
        adapter._model_path_cache.clear()
        path = adapter._resolve_model_path()
        assert path is not None, "모델 파일 로드 실패 — rule fallback 사용 중"

    def test_report_no_import_fallback(self, engine_client):
        """보고서 모듈 import는 성공해야 함. API 키 미설정은 허용."""
        r = engine_client.post("/api/v1/analysis", json={"complaint_id": "C-0001"})
        aid = r.json()["analysis_id"]
        r2 = engine_client.get(f"/api/v1/reports/{aid}/evaluation")
        assert r2.status_code == 200
        body = r2.json()
        reason = body.get("fallback_reason")
        if reason is not None:
            assert "import" not in reason.lower() and "Unpack" not in reason, (
                f"보고서 모듈 import 실패: {reason}"
            )

    def test_optimize_uses_model_method(self, engine_client):
        r = engine_client.post("/api/v1/budget/optimize", json={
            "budget": 5_000_000,
            "per_repair_cost_won": 6_600,
            "recurrence_reduction_rate": 0.1,
        })
        body = r.json()
        assert body.get("method_fallback_reason") is None, (
            f"모델 fallback: {body.get('method_fallback_reason')}"
        )
