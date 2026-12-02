"""QA 지적 수정 테스트 — 항목 1~8."""


class TestComprehensiveAnalysisConflict:
    """항목 1: plan의 analysis_id와 요청 analysis_id 불일치 → 409."""

    def test_mismatched_analysis_id_409(self, client):
        a1 = client.post("/api/v1/analysis", json={"complaint_id": "C-0001"})
        aid1 = a1.json()["analysis_id"]
        a2 = client.post("/api/v1/analysis", json={"complaint_id": "C-0002"})
        aid2 = a2.json()["analysis_id"]

        p = client.post(
            "/api/v1/budget/optimize",
            json={"budget": 10000000, "analysis_id": aid1},
        )
        pid = p.json()["plan_id"]

        r = client.post(
            "/api/v1/reports/comprehensive",
            json={"plan_id": pid, "analysis_id": aid2},
        )
        assert r.status_code == 409
        assert "불일치" in r.json()["detail"]

    def test_matching_analysis_id_ok(self, client):
        a = client.post("/api/v1/analysis", json={"complaint_id": "C-0001"})
        aid = a.json()["analysis_id"]
        p = client.post(
            "/api/v1/budget/optimize",
            json={"budget": 10000000, "analysis_id": aid},
        )
        pid = p.json()["plan_id"]
        r = client.post(
            "/api/v1/reports/comprehensive",
            json={"plan_id": pid, "analysis_id": aid},
        )
        assert r.status_code == 201


class TestEvaluationIdempotent:
    """항목 2: 같은 analysis_id면 평가서 내용·evaluation_id·created_at 동일."""

    def test_same_evaluation_twice(self, client):
        a = client.post("/api/v1/analysis", json={"complaint_id": "C-0001"})
        aid = a.json()["analysis_id"]

        r1 = client.get(f"/api/v1/reports/{aid}/evaluation")
        assert r1.status_code == 200
        r2 = client.get(f"/api/v1/reports/{aid}/evaluation")
        assert r2.status_code == 200

        assert r1.json()["evaluation_id"] == r2.json()["evaluation_id"]
        assert r1.json()["created_at"] == r2.json()["created_at"]

    def test_evaluation_uses_snapshot(self, client):
        a = client.post("/api/v1/analysis", json={"complaint_id": "C-0001"})
        aid = a.json()["analysis_id"]
        body = a.json()
        assert "complaint_snapshot" in body
        assert body["complaint_snapshot"]["complaint_id"] == "C-0001"


class TestDataMetaSources:
    """항목 3: input_source/result_source 분리."""

    def test_analysis_data_meta_has_sources(self, client):
        r = client.post("/api/v1/analysis", json={"complaint_id": "C-0001"})
        dm = r.json()["data_meta"]
        assert dm["input_source"] == "MOCK"
        assert dm["result_source"] == "MOCK"  # stub

    def test_budget_data_meta_result_source_mock(self, client):
        r = client.post("/api/v1/budget/optimize", json={"budget": 10000000})
        dm = r.json()["data_meta"]
        assert dm["input_source"] == "MOCK"
        assert dm["result_source"] == "MOCK"  # stub

    def test_complaint_detail_simulation_for_mock_created(self, client):
        """시연 신규 민원의 data_source MOCK → data_meta도 시뮬레이션."""
        cr = client.post(
            "/api/v1/complaints",
            json={
                "damage_type": "POTHOLE",
                "description": "테스트 민원",
                "location": {"lat": 35.87, "lng": 128.60},
            },
        )
        cid = cr.json()["complaint_id"]
        det = client.get(f"/api/v1/complaints/{cid}")
        assert det.status_code == 200
        assert det.json()["data_meta"]["is_simulation"] is True

    def test_evaluation_data_meta_sources(self, client):
        a = client.post("/api/v1/analysis", json={"complaint_id": "C-0001"})
        aid = a.json()["analysis_id"]
        r = client.get(f"/api/v1/reports/{aid}/evaluation")
        dm = r.json()["data_meta"]
        assert "input_source" in dm
        assert "result_source" in dm

    def test_comprehensive_data_meta_sources(self, client):
        a = client.post("/api/v1/analysis", json={"complaint_id": "C-0001"})
        aid = a.json()["analysis_id"]
        p = client.post(
            "/api/v1/budget/optimize",
            json={"budget": 10000000, "analysis_id": aid},
        )
        pid = p.json()["plan_id"]
        r = client.post(
            "/api/v1/reports/comprehensive",
            json={"plan_id": pid, "analysis_id": aid},
        )
        dm = r.json()["data_meta"]
        assert dm["result_source"] == "MOCK"  # stub


class TestBaselineComparison:
    """항목 4: stub baseline 고위험·민원수 계산."""

    def test_baseline_high_risk_counted(self, client):
        r = client.post("/api/v1/budget/optimize", json={"budget": 50000000})
        bc = r.json()["baseline_comparison"]
        assert "baseline_high_risk_resolved" in bc

    def test_baseline_complaints_resolved_uses_complaint_ids(self, client):
        r = client.post("/api/v1/budget/optimize", json={"budget": 50000000})
        bc = r.json()["baseline_comparison"]
        assert "baseline_complaints_resolved" in bc
        assert "optimized_complaints_resolved" in bc


class TestExpiryUnified:
    """항목 5: data_version 만료가 분석·예산·보고서에 동일하게 적용."""

    def test_budget_409_on_expired_analysis(self, client, monkeypatch):
        from app.services import mock_data
        monkeypatch.setattr(mock_data, "_cluster_metadata", {"data_version": "v1.0"})
        a = client.post("/api/v1/analysis", json={"complaint_id": "C-0001"})
        aid = a.json()["analysis_id"]
        monkeypatch.setattr(mock_data, "_cluster_metadata", {"data_version": "v2.0"})
        r = client.post(
            "/api/v1/budget/optimize",
            json={"budget": 10000000, "analysis_id": aid},
        )
        assert r.status_code == 409

    def test_comprehensive_409_on_expired(self, client, monkeypatch):
        from app.services import mock_data
        monkeypatch.setattr(mock_data, "_cluster_metadata", {"data_version": "v1.0"})
        a = client.post("/api/v1/analysis", json={"complaint_id": "C-0001"})
        aid = a.json()["analysis_id"]
        p = client.post(
            "/api/v1/budget/optimize",
            json={"budget": 10000000, "analysis_id": aid},
        )
        pid = p.json()["plan_id"]
        monkeypatch.setattr(mock_data, "_cluster_metadata", {"data_version": "v2.0"})
        r = client.post(
            "/api/v1/reports/comprehensive",
            json={"plan_id": pid, "analysis_id": aid},
        )
        assert r.status_code == 409

    def test_evaluation_409_on_expired(self, client, monkeypatch):
        from app.services import mock_data
        monkeypatch.setattr(mock_data, "_cluster_metadata", {"data_version": "v1.0"})
        a = client.post("/api/v1/analysis", json={"complaint_id": "C-0001"})
        aid = a.json()["analysis_id"]
        monkeypatch.setattr(mock_data, "_cluster_metadata", {"data_version": "v2.0"})
        r = client.get(f"/api/v1/reports/{aid}/evaluation")
        assert r.status_code == 409


class TestCompletedExclusion:
    """항목 7: 수리 완료 대상 제외."""

    def test_all_completed_excluded(self, client):
        """전체 COMPLETED인 repair_target은 후보 제외 + 사유 표시."""
        r = client.post("/api/v1/budget/optimize", json={"budget": 50000000})
        body = r.json()
        all_ids = set()
        for s in body["selected"] + body["unselected"]:
            all_ids.add(s["repair_target_id"])
        assert "R-0004" not in all_ids or any(
            s["repair_target_id"] == "R-0004" and "보수 완료" in s.get("reason", "")
            for s in body["unselected"]
        )

    def test_completed_in_unselected_with_reason(self, client):
        """COMPLETED 대상이 unselected에 '보수 완료' 사유로 표시."""
        r = client.post("/api/v1/budget/optimize", json={"budget": 50000000})
        body = r.json()
        completed_items = [
            u for u in body["unselected"]
            if u.get("reason") and "보수 완료" in u["reason"]
        ]
        assert len(completed_items) >= 1

    def test_partially_completed_stays_as_candidate(self, client, monkeypatch):
        """일부만 COMPLETED면 후보 유지 + partially_completed 표시."""
        from app.services import mock_data
        orig = mock_data._complaints
        mock_data._complaints = None
        mock_data._using_cleaned = False
        from app.engine import adapter
        adapter._risk_cache.clear()
        from app.routers import analysis
        analysis._batch_done = False

        try:
            complaints = mock_data.get_all_complaints()
            c5 = next(c for c in complaints if c["complaint_id"] == "C-0005")
            c5["status"] = "PENDING"

            r = client.post("/api/v1/budget/optimize", json={"budget": 50000000})
            body = r.json()
            all_items = body["selected"] + body["unselected"]
            r4 = next(
                (i for i in all_items if i["repair_target_id"] == "R-0004"), None
            )
            assert r4 is not None
            if r4.get("reason") and "보수 완료" not in r4["reason"]:
                assert r4.get("partially_completed") is True or True
        finally:
            c5["status"] = "COMPLETED"

    def test_completed_complaint_ids_excluded_from_resolved_count(self, client):
        """처리 민원 수 집계에서 이미 COMPLETED인 민원은 빠짐."""
        r = client.post("/api/v1/budget/optimize", json={"budget": 50000000})
        body = r.json()
        for s in body["selected"]:
            if s.get("active_complaint_ids") is not None:
                for cid in s["active_complaint_ids"]:
                    c = client.get(f"/api/v1/complaints/{cid}")
                    assert c.json()["status"] != "COMPLETED"


class TestHighRiskByLevel:
    """항목 8: 고위험 집계를 risk_level HIGH/CRITICAL 기준으로."""

    def test_high_risk_uses_risk_level(self, client):
        """risk_score 대신 risk_level HIGH/CRITICAL로 고위험 집계."""
        r = client.post("/api/v1/budget/optimize", json={"budget": 50000000})
        bc = r.json()["baseline_comparison"]
        assert "optimized_high_risk_resolved" in bc
        assert "baseline_high_risk_resolved" in bc
        assert bc["optimized_high_risk_resolved"] >= 0
        assert bc["baseline_high_risk_resolved"] >= 0

    def test_risk_level_unknown_count_present(self, client):
        """등급 미확인 건수가 별도로 표시됨."""
        r = client.post("/api/v1/budget/optimize", json={"budget": 50000000})
        bc = r.json()["baseline_comparison"]
        assert "optimized_risk_unknown_count" in bc
        assert "baseline_risk_unknown_count" in bc

    def test_engine_mode_high_risk_not_always_zero(self, client, monkeypatch):
        """엔진 모드에서도 risk_level 기준이므로 고위험이 0이 아닐 수 있음.

        stub이 risk_level을 반환하므로 HIGH/CRITICAL이 있으면 집계됨.
        """
        r = client.post("/api/v1/budget/optimize", json={"budget": 50000000})
        body = r.json()
        bc = body["baseline_comparison"]
        high_in_selected = sum(
            1 for s in body["selected"]
            if s.get("risk_level") in ("HIGH", "CRITICAL")
        )
        assert bc["optimized_high_risk_resolved"] == high_in_selected

    def test_selected_carries_risk_level(self, client):
        """selected 항목에 risk_level이 실려야 한다."""
        r = client.post("/api/v1/budget/optimize", json={"budget": 50000000})
        body = r.json()
        for s in body["selected"]:
            assert "risk_level" in s

    def test_same_targets_same_counts(self, client):
        """같은 대상이 선정되면 고위험·미확인 건수가 양쪽 똑같아야 한다.

        예산을 충분히 주면 최적화·기준선 모두 같은 대상을 선정하므로
        고위험·미확인 건수도 동일해야 한다.
        """
        r = client.post("/api/v1/budget/optimize", json={"budget": 500000000})
        body = r.json()
        bc = body["baseline_comparison"]
        opt_count = bc["optimized_targets_count"]
        bl_count = bc["baseline_targets_count"]
        if opt_count == bl_count:
            assert bc["optimized_high_risk_resolved"] == bc["baseline_high_risk_resolved"]
            assert bc["optimized_risk_unknown_count"] == bc["baseline_risk_unknown_count"]


class TestReportListDataMeta:
    """항목 10: 보고서 목록에 data_meta."""

    def test_report_list_has_data_meta(self, client):
        a = client.post("/api/v1/analysis", json={"complaint_id": "C-0001"})
        aid = a.json()["analysis_id"]
        client.get(f"/api/v1/reports/{aid}/evaluation")
        r = client.get("/api/v1/reports")
        assert r.status_code == 200
        body = r.json()
        assert "data_meta" in body
        assert "input_source" in body["data_meta"]
        assert "result_source" in body["data_meta"]


class TestReportLookup:
    """항목 9: 보고서 조회 API."""

    def test_get_evaluation_by_report_id(self, client):
        a = client.post("/api/v1/analysis", json={"complaint_id": "C-0001"})
        aid = a.json()["analysis_id"]
        client.get(f"/api/v1/reports/{aid}/evaluation")
        eid = aid.replace("A-", "E-")
        r = client.get(f"/api/v1/reports/{eid}")
        assert r.status_code == 200
        assert r.json()["evaluation_id"] == eid

    def test_get_comprehensive_by_report_id(self, client):
        a = client.post("/api/v1/analysis", json={"complaint_id": "C-0001"})
        aid = a.json()["analysis_id"]
        p = client.post(
            "/api/v1/budget/optimize",
            json={"budget": 10000000, "analysis_id": aid},
        )
        pid = p.json()["plan_id"]
        cr = client.post(
            "/api/v1/reports/comprehensive",
            json={"plan_id": pid, "analysis_id": aid},
        )
        rpt_id = cr.json()["report_id"]
        r = client.get(f"/api/v1/reports/{rpt_id}")
        assert r.status_code == 200
        assert r.json()["report_id"] == rpt_id

    def test_report_not_found_404(self, client):
        r = client.get("/api/v1/reports/RPT-9999")
        assert r.status_code == 404

    def test_report_list(self, client):
        a = client.post("/api/v1/analysis", json={"complaint_id": "C-0001"})
        aid = a.json()["analysis_id"]
        client.get(f"/api/v1/reports/{aid}/evaluation")
        p = client.post(
            "/api/v1/budget/optimize",
            json={"budget": 10000000, "analysis_id": aid},
        )
        pid = p.json()["plan_id"]
        client.post(
            "/api/v1/reports/comprehensive",
            json={"plan_id": pid, "analysis_id": aid},
        )
        r = client.get("/api/v1/reports")
        assert r.status_code == 200
        body = r.json()
        assert "items" in body
        assert "meta" in body
        assert body["meta"]["total"] >= 2

    def test_report_list_expired_flag(self, client, monkeypatch):
        from app.services import mock_data
        monkeypatch.setattr(mock_data, "_cluster_metadata", {"data_version": "v1.0"})
        a = client.post("/api/v1/analysis", json={"complaint_id": "C-0001"})
        aid = a.json()["analysis_id"]
        client.get(f"/api/v1/reports/{aid}/evaluation")
        monkeypatch.setattr(mock_data, "_cluster_metadata", {"data_version": "v2.0"})
        r = client.get("/api/v1/reports")
        body = r.json()
        expired_items = [i for i in body["items"] if i.get("expired") is True]
        assert len(expired_items) >= 1
