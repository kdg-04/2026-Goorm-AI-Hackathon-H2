"""정제본 로더 + 군집 메타데이터 테스트."""

import os
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"
CLEANED_PATH = str(FIXTURES / "cleaned_sample.json")
REAL_CLEANED = os.environ.get("CITYFLOW_COMPLAINTS_PATH")
_HAS_REAL_CLEANED = REAL_CLEANED is not None and Path(REAL_CLEANED).is_file()


@pytest.fixture
def cleaned_complaints(monkeypatch):
    monkeypatch.setenv("CITYFLOW_COMPLAINTS_PATH", CLEANED_PATH)
    import app.config
    monkeypatch.setattr(app.config, "COMPLAINTS_PATH", CLEANED_PATH)
    from app.services import mock_data
    mock_data._complaints = None
    mock_data._using_cleaned = False
    yield mock_data
    mock_data._complaints = None
    mock_data._using_cleaned = False


@pytest.fixture
def cleaned_client(monkeypatch):
    monkeypatch.setenv("CITYFLOW_COMPLAINTS_PATH", CLEANED_PATH)
    import app.config
    monkeypatch.setattr(app.config, "COMPLAINTS_PATH", CLEANED_PATH)
    from app.services import mock_data
    from app.engine import adapter
    from app.routers import analysis
    mock_data._complaints = None
    mock_data._using_cleaned = False
    orig_stub = adapter._using_stub
    orig_batch = analysis._batch_done
    adapter._using_stub = True
    adapter._risk_cache.clear()
    analysis._batch_done = False
    if not hasattr(adapter, "_stub") or adapter._stub is None:
        from app.engine import stub as _stub_mod
        adapter._stub = _stub_mod
    from app.main import app
    from fastapi.testclient import TestClient
    yield TestClient(app)
    adapter._using_stub = orig_stub
    analysis._batch_done = orig_batch
    mock_data._complaints = None
    mock_data._using_cleaned = False


class TestCleanedLoader:
    def test_loads_5_complaints(self, cleaned_complaints):
        assert len(cleaned_complaints.get_all_complaints()) == 5

    def test_is_using_cleaned(self, cleaned_complaints):
        assert cleaned_complaints.is_using_cleaned() is True

    def test_date_only_received_at_preserved(self, cleaned_complaints):
        c = cleaned_complaints.get_complaint_by_id("C-0001")
        assert c["received_at"] == "2025-01-02"
        assert "T" not in c["received_at"]

    def test_location_object_preserved(self, cleaned_complaints):
        """location 객체가 그대로 전달됨 (lat/lng 포함)"""
        c = cleaned_complaints.get_complaint_by_id("C-0001")
        assert c["location"] is not None
        assert c["location"]["lat"] == 35.878659
        assert c["location"]["lng"] == 128.546735

    def test_null_location_preserved(self, cleaned_complaints):
        """C-0117: location=null, location_missing_reason 보존"""
        c = cleaned_complaints.get_complaint_by_id("C-0117")
        assert c["location"] is None
        assert c["location_missing_reason"] == "좌표 미확인"

    def test_null_area_preserved(self, cleaned_complaints):
        c = cleaned_complaints.get_complaint_by_id("C-0320")
        assert c.get("repair_area_m2") is None
        assert c.get("area_zero_reason") == "NOT_STARTED"

    def test_passthrough_fields(self, cleaned_complaints):
        """정제본 필드가 그대로 전달됨"""
        c = cleaned_complaints.get_complaint_by_id("C-0001")
        assert c["status_source"] == "ACTUAL"
        assert c["repair_area_m2_source"] == "ACTUAL"
        assert c["worker_group"] == "소파조"
        assert c["completed_at_raw"] == "2025-01-02"
        assert c["location_source"] == "ACTUAL"
        assert c["data_source"] == "ACTUAL"

    def test_dashboard_summary(self, cleaned_complaints):
        summary = cleaned_complaints.get_dashboard_summary()
        assert summary["total"] == 5
        assert summary["completed"] == 3
        assert summary["pending"] == 1
        assert summary["in_progress"] == 1


class TestCleanedAPI:
    def test_analysis_not_simulation(self, cleaned_client):
        r = cleaned_client.post("/api/v1/analysis", json={"complaint_id": "C-0001"})
        assert r.status_code == 201
        body = r.json()
        assert body["data_meta"]["is_simulation"] is False

    def test_complaint_list_data_source_actual(self, cleaned_client):
        r = cleaned_client.get("/api/v1/complaints")
        assert r.status_code == 200
        assert r.json()["meta"]["total"] == 5
        assert r.json()["data_meta"]["data_source"] == "ACTUAL"
        assert r.json()["data_meta"]["is_simulation"] is False

    def test_complaint_detail_passthrough(self, cleaned_client):
        r = cleaned_client.get("/api/v1/complaints/C-0001")
        assert r.status_code == 200
        body = r.json()
        assert body["worker_group"] == "소파조"
        assert body["status_source"] == "ACTUAL"
        assert body["data_meta"]["is_simulation"] is False

    def test_geojson_has_coords(self, cleaned_client):
        r = cleaned_client.get("/api/v1/complaints?format=geojson")
        assert r.status_code == 200
        features = r.json()["features"]
        assert len(features) == 4  # C-0117 has null location
        ids = [f["properties"]["complaint_id"] for f in features]
        assert "C-0117" not in ids
        assert "C-0001" in ids

    def test_budget_data_meta(self, cleaned_client):
        r = cleaned_client.post("/api/v1/budget/optimize", json={"budget": 10000000})
        assert r.status_code == 201
        body = r.json()
        assert body["data_meta"]["data_source"] == "ACTUAL"
        assert body["data_meta"]["is_simulation"] is False

    def test_dashboard_data_meta(self, cleaned_client):
        r = cleaned_client.get("/api/v1/dashboard/summary")
        assert r.status_code == 200
        body = r.json()
        assert body["data_meta"]["data_source"] == "ACTUAL"
        assert body["data_meta"]["is_simulation"] is False
        assert body["total"] == 5

    def test_budget_unselected_reason_cluster_wait(self, cleaned_client):
        """정제본에 좌표 있고 군집 필드 없으면 '군집 데이터 대기' 사유."""
        r = cleaned_client.post("/api/v1/budget/optimize", json={"budget": 10000000})
        assert r.status_code == 201
        body = r.json()
        for item in body["unselected"]:
            assert "좌표 없음" not in (item.get("reason") or "")
            assert "좌표 없음" not in (item.get("cost_unknown_reason") or "")


class TestDataVersionExpiry:
    def test_version_change_expires_analysis(self, cleaned_client, monkeypatch):
        from app.services import mock_data
        monkeypatch.setattr(mock_data, "_cluster_metadata", {"data_version": "v1.0"})
        r = cleaned_client.post("/api/v1/analysis", json={"complaint_id": "C-0001"})
        assert r.status_code == 201
        aid = r.json()["analysis_id"]
        assert r.json()["data_version"] == "v1.0"
        monkeypatch.setattr(mock_data, "_cluster_metadata", {"data_version": "v2.0"})
        r2 = cleaned_client.get(f"/api/v1/analysis/{aid}")
        assert r2.status_code == 409
        assert "버전 변경" in r2.json()["detail"]


class TestNormalizeLevelMapping:
    def test_moderate_maps_to_medium(self):
        from app.engine.adapter import _normalize_risk_level
        result = _normalize_risk_level("moderate")
        assert result["risk_level"] == "MEDIUM"
        assert result["engine_risk_level"] == "moderate"

    def test_critical_lowercase(self):
        from app.engine.adapter import _normalize_risk_level
        result = _normalize_risk_level("critical")
        assert result["risk_level"] == "CRITICAL"

    def test_insufficient_data(self):
        from app.engine.adapter import _normalize_risk_level
        result = _normalize_risk_level("insufficient_data")
        assert result["risk_level"] is None
        assert "insufficient_data" in result["risk_level_unknown_reason"]


@pytest.mark.skipif(not _HAS_REAL_CLEANED, reason="CITYFLOW_COMPLAINTS_PATH 미설정")
class TestRealCleaned:
    """진짜 정제본(potholes_2025.json)으로 검증. CITYFLOW_COMPLAINTS_PATH 필요."""

    @pytest.fixture(autouse=True)
    def setup_real(self, monkeypatch):
        import app.config
        monkeypatch.setattr(app.config, "COMPLAINTS_PATH", REAL_CLEANED)
        from app.services import mock_data
        mock_data._complaints = None
        mock_data._using_cleaned = False
        yield
        mock_data._complaints = None
        mock_data._using_cleaned = False

    def test_total_7594(self):
        from app.services import mock_data
        assert len(mock_data.get_all_complaints()) == 7594

    def test_pending_301(self):
        from app.services import mock_data
        summary = mock_data.get_dashboard_summary()
        assert summary["pending"] == 301

    def test_first_has_coords(self):
        from app.services import mock_data
        c = mock_data.get_complaint_by_id("C-0001")
        assert c is not None
        assert c["location"] is not None
        assert c["location"]["lat"] is not None

    def test_geojson_7594(self, monkeypatch):
        from app.engine import adapter
        from app.routers import analysis
        from app.services import mock_data
        orig_stub = adapter._using_stub
        adapter._using_stub = True
        adapter._risk_cache.clear()
        analysis._batch_done = False
        if not hasattr(adapter, "_stub") or adapter._stub is None:
            from app.engine import stub as _stub_mod
            adapter._stub = _stub_mod
        from app.main import app
        from fastapi.testclient import TestClient
        client = TestClient(app)
        r = client.get("/api/v1/complaints?format=geojson")
        assert r.status_code == 200
        features = r.json()["features"]
        assert len(features) == 7594
        adapter._using_stub = orig_stub
        mock_data._complaints = None
        mock_data._using_cleaned = False
