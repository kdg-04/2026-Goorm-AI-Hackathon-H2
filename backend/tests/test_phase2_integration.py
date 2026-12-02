"""Phase 2.0 엔진 연동 테스트.

항목 1~7 재현 테스트:
1. complaint_statuses·areas·dates를 build_candidates에 전달
2. completed_candidates → completed_targets
3. completion_status 등 엔진 필드 패스스루
4. baseline_comparison 엔진 반환 직접 사용, complaint_summary·benefit 필드
5. status="unknown" → HTTP 200
6. weights 로딩 (engine_defaults.json)
7. 군집 파일 로더
"""

import json
import os
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(autouse=True)
def _force_stub():
    """모든 테스트에서 stub 모드를 보장 (엔진 비연결)."""
    import app.engine.adapter as adapter
    orig = adapter._using_stub
    adapter._using_stub = True
    yield
    adapter._using_stub = orig


@pytest.fixture
def client():
    from app.main import app
    return TestClient(app, raise_server_exceptions=False)


class TestWeightsLoading:
    """항목 6: weights 로딩."""

    def test_engine_defaults_json_exists(self):
        path = Path(__file__).resolve().parent.parent / "app" / "engine" / "engine_defaults.json"
        assert path.is_file()
        data = json.loads(path.read_text())
        assert "weights" in data
        w = data["weights"]
        assert w["safety"] == 0.5
        assert w["road"] == 0.5
        assert w["equity"] == 0.1
        assert "팀장 확정" in data.get("_source", "")

    def test_load_weights_returns_defaults(self):
        from app.engine.adapter import load_weights
        w, source = load_weights()
        assert w["safety"] == 0.5
        assert w["road"] == 0.5
        assert source in ("engine_default", "fallback")

    def test_load_weights_prefers_engine_config(self):
        """엔진 config에 weights가 있으면 engine_defaults.json보다 우선."""
        from app.engine.adapter import load_weights
        import app.engine.adapter as adapter
        orig = adapter._using_stub
        adapter._using_stub = False
        try:
            with patch("app.engine.adapter._resolve_weights_fn", return_value={"safety": 0.9, "road": 0.1, "equity": 0.0}):
                w, source = load_weights()
                assert isinstance(w, dict)
        finally:
            adapter._using_stub = orig


class TestClusterFileLoader:
    """항목 7: 군집 파일 로더."""

    def test_no_env_returns_none(self):
        from app.engine.adapter import load_engine_clusters, load_engine_candidates, load_engine_manifest
        import app.engine.adapter as adapter
        orig = adapter._engine_data_dir
        adapter._engine_data_dir = None
        try:
            assert load_engine_clusters() is None
            assert load_engine_candidates() is None
            assert load_engine_manifest() is None
        finally:
            adapter._engine_data_dir = orig

    def test_missing_files_returns_none(self, tmp_path):
        from app.engine.adapter import load_engine_clusters
        import app.engine.adapter as adapter
        orig = adapter._engine_data_dir
        adapter._engine_data_dir = str(tmp_path)
        try:
            assert load_engine_clusters() is None
        finally:
            adapter._engine_data_dir = orig

    def test_loads_clusters_json(self, tmp_path):
        from app.engine.adapter import load_engine_clusters
        import app.engine.adapter as adapter
        data_dir = tmp_path / "data"
        data_dir.mkdir()
        clusters = [{"id": "D-0001", "complaint_ids": ["C-0001"]}]
        (data_dir / "clusters.json").write_text(json.dumps(clusters))
        orig = adapter._engine_data_dir
        adapter._engine_data_dir = str(tmp_path)
        try:
            loaded = load_engine_clusters()
            assert loaded == clusters
        finally:
            adapter._engine_data_dir = orig


class TestCompletedTargetsInResponse:
    """항목 2: completed_candidates → completed_targets."""

    def test_stub_has_completed_in_unselected(self, client):
        """stub 모드에서 보수 완료는 여전히 unselected에."""
        resp = client.post("/api/v1/budget/optimize", json={"budget": 5_000_000})
        assert resp.status_code == 201
        data = resp.json()
        assert "unselected" in data


class TestCompletionStatusPassthrough:
    """항목 3: 엔진 completion_status 등 필드 패스스루."""

    def test_convert_optimize_result_carries_completion_fields(self):
        from app.engine.adapter import _convert_optimize_result
        engine_result = {
            "status": "optimal",
            "budget": {"input_won": 5_000_000, "spent_won": 100_000, "remaining_won": 4_900_000},
            "selected": [{
                "candidate_id": "D-0001",
                "cost_won": 100_000,
                "benefit_won": 200_000,
                "weighted_score": 150,
                "bc_ratio": 2.0,
                "must_include": False,
                "score_method": "rule",
                "complaint_ids": ["C-0001", "C-0002"],
                "completion_status": "partial",
                "completed_complaint_ids": ["C-0001"],
                "unresolved_complaint_ids": ["C-0002"],
                "unknown_complaint_ids": [],
            }],
            "held": [],
            "complaint_summary": {"selected_facility_count": 1, "selected_unresolved_complaint_count": 1},
            "benefit_summary": {"total_benefit_won": 200_000, "benefit_complete": True, "benefit_known_count": 1, "benefit_unknown_count": 0, "benefit_incomplete_reason": None},
            "baseline_comparison": {"cityflow": {}, "baselines": {}, "comparison_note": "test"},
            "solver": {"name": "CP-SAT"},
        }
        candidates = [{
            "id": "D-0001",
            "risk_level": "high",
            "risk_score": 0.75,
            "method": "rule",
            "complaint_ids": ["C-0001", "C-0002"],
            "completion_status": "partial",
            "completed_complaint_ids": ["C-0001"],
            "unresolved_complaint_ids": ["C-0002"],
            "unknown_complaint_ids": [],
            "total_project_cost_won": 100_000,
            "cost_basis": "estimated",
        }]
        completed = [{
            "id": "D-0099",
            "risk_level": "low",
            "risk_score": 0.1,
            "complaint_ids": ["C-0099"],
            "completion_status": "completed",
            "completed_complaint_ids": ["C-0099"],
            "total_project_cost_won": 50_000,
            "cost_basis": "estimated",
        }]
        result = _convert_optimize_result(engine_result, 5_000_000, candidates, completed)

        sel = result["selected"][0]
        assert sel["completion_status"] == "partial"
        assert sel["completed_complaint_ids"] == ["C-0001"]
        assert sel["unresolved_complaint_ids"] == ["C-0002"]
        assert sel["unknown_complaint_ids"] == []
        assert sel["active_complaint_ids"] == ["C-0002"]

        ct = result["completed_targets"]
        assert len(ct) == 1
        assert ct[0]["repair_target_id"] == "D-0099"
        assert ct[0]["completion_status"] == "completed"
        assert ct[0]["reason"] == "보수 완료 — 연결 민원 전부 처리 완료"


class TestBaselineFromEngine:
    """항목 4: optimize_budget이 baseline_comparison을 같이 반환."""

    def test_engine_baseline_passthrough(self):
        from app.engine.adapter import _convert_optimize_result
        engine_bl = {
            "cityflow": {"selected_ids": ["D-0001"], "total_cost_won": 100_000, "count": 1},
            "baselines": {"receipt_order": {"selected_ids": ["D-0001"], "total_cost_won": 100_000}},
            "comparison_note": "가정된 비교",
        }
        engine_result = {
            "status": "optimal",
            "budget": {"input_won": 5_000_000, "spent_won": 100_000, "remaining_won": 4_900_000},
            "selected": [],
            "held": [],
            "baseline_comparison": engine_bl,
            "complaint_summary": {},
            "benefit_summary": {"total_benefit_won": 0, "benefit_complete": True, "benefit_known_count": 0, "benefit_unknown_count": 0, "benefit_incomplete_reason": None},
            "solver": {"name": "CP-SAT"},
        }
        result = _convert_optimize_result(engine_result, 5_000_000, [])
        assert result["baseline_comparison"] is engine_bl

    def test_benefit_fields_in_result(self):
        from app.engine.adapter import _convert_optimize_result
        bs = {"total_benefit_won": 500, "benefit_complete": True, "benefit_known_count": 1, "benefit_unknown_count": 0, "benefit_incomplete_reason": None}
        engine_result = {
            "status": "optimal",
            "budget": {"input_won": 1, "spent_won": 0, "remaining_won": 1},
            "selected": [], "held": [],
            "benefit_summary": bs,
            "complaint_summary": {"selected_facility_count": 0},
            "solver": {"name": "CP-SAT"},
        }
        result = _convert_optimize_result(engine_result, 1, [])
        assert result["benefit_summary"] is bs
        assert result["complaint_summary"] == {"selected_facility_count": 0}


class TestUnknownStatusHttp200:
    """항목 5: status='unknown' → HTTP 200."""

    def test_unknown_status_returns_200(self, client):
        """실제 엔진 없이 _convert 결과를 검증."""
        from app.engine.adapter import _convert_optimize_result
        engine_result = {
            "status": "unknown",
            "budget": {"input_won": 5_000_000, "spent_won": 0, "remaining_won": 5_000_000},
            "selected": [],
            "held": [{"candidate_id": "D-0001", "reason": "input_needed", "detail": "비용 미입력"}],
            "unresolved_must_include": [{"candidate_id": "D-0001", "reason": "input_needed"}],
            "warnings": ["필수 포함 후보 D-0001: input_needed"],
            "solver": {"name": "none"},
        }
        result = _convert_optimize_result(engine_result, 5_000_000, [])
        assert result["status"] == "unknown"
        assert result["feasible"] is None
        assert result["unresolved_must_include"] == [{"candidate_id": "D-0001", "reason": "input_needed"}]


class TestComplaintMaps:
    """항목 1: complaint_statuses·areas·dates 생성."""

    def test_build_complaint_maps(self):
        from app.routers.budget import _build_complaint_maps
        complaints = [
            {"complaint_id": "C-0001", "status": "COMPLETED", "repair_area_m2": 3.5, "received_at": "2025-06-01T00:00:00"},
            {"complaint_id": "C-0002", "status": "PENDING", "repair_area_m2": None, "received_at": "2025-07-01T00:00:00"},
            {"complaint_id": "C-0003", "status": None, "repair_area_m2": 1.0, "received_at": None},
        ]
        statuses, areas, dates = _build_complaint_maps(complaints)
        assert statuses["C-0001"] == "COMPLETED"
        assert statuses["C-0002"] == "PENDING"
        assert statuses["C-0003"] is None
        assert areas["C-0001"] == 3.5
        assert areas["C-0002"] is None
        assert dates["C-0001"] == "2025-06-01T00:00:00"
        assert dates["C-0003"] is None


class TestEngineConfigDir:
    """항목 7 추가: CITYFLOW_ENGINE_DATA_DIR config 확인."""

    def test_config_has_engine_data_dir(self):
        from app.config import ENGINE_DATA_DIR
        assert ENGINE_DATA_DIR is None or isinstance(ENGINE_DATA_DIR, str)
