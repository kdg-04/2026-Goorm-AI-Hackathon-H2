from __future__ import annotations

from ml.engine import build_candidates, compare_baselines, optimize_budget


WEIGHTS = {"safety": 0.5, "road": 0.5, "equity": 0.0}


def _cluster(candidate_id: str, complaint_ids: list[str], **extra) -> dict:
    return {
        "id": candidate_id,
        "record_count": 5,
        "recur_count": 2,
        "early_recur_count": 1,
        "repair_area_m2": 77,
        "lat": 35.9,
        "lon": 128.6,
        "complaint_ids": complaint_ids,
        **extra,
    }


def _build(clusters: list[dict], **kwargs) -> dict:
    return build_candidates(
        clusters=clusters, repave_cost_per_m2_won=100, weights=WEIGHTS, **kwargs,
    )


def test_latest_status_changes_scope_and_does_not_charge_historical_cost():
    cluster = _cluster(
        "D-1", ["finished", "pending", "unknown"],
        complaint_statuses={"unknown": "open"},
        actual_repair_cost_won=10_000,
        actual_repair_cost_source_ids=["historical"],
    )
    partial = _build(
        [cluster], complaint_statuses={"finished": "완료", "pending": "in progress"},
        complaint_repair_areas_m2={"finished": 40, "pending": 2, "unknown": 5},
    )
    current = partial["candidates"][0]
    assert current["complaint_ids"] == ["finished", "pending", "unknown"]
    assert current["completion_status"] == "partial"
    assert current["completed_complaint_ids"] == ["finished"]
    assert current["unresolved_complaint_ids"] == ["pending"]
    assert current["unknown_complaint_ids"] == ["unknown"]
    assert current["total_project_cost_won"] == 200
    assert "historical" not in current["source_ids"]
    assert partial["cost_estimation"]["items"][0]["historical_actual_repair_cost"]["value_won"] == 10_000

    completed = _build([cluster], complaint_statuses={key: "COMPLETED" for key in current["complaint_ids"]})
    assert completed["candidates"] == []
    assert completed["completed_candidates"][0]["unresolved_complaint_ids"] == []
    assert completed["completed_candidates"][0]["total_project_cost_won"] == 0
    assert completed["risk_assessment"]["items"][0]["cluster_id"] == "D-1"
    assert cluster["complaint_statuses"] == {"unknown": "open"}

    legacy = _build([{**cluster, "complaint_statuses": None}])["candidates"][0]
    assert legacy["total_project_cost_won"] == 7700
    assert "historical" not in legacy["source_ids"]


def test_missing_pending_area_and_unknown_status_do_not_create_costs():
    clusters = [_cluster("D-1", ["done", "pending"]), _cluster("D-2", ["absent"])]
    snapshot = {"done": "완료", "pending": "미처리", "absent": None}
    data = _build(clusters, complaint_statuses=snapshot, complaint_repair_areas_m2={"done": 10})
    partial, unknown = data["candidates"]
    assert partial["completion_status"] == "partial"
    assert partial["total_project_cost_won"] is None
    assert unknown["completion_status"] == "unknown"
    assert unknown["unknown_complaint_ids"] == ["absent"]
    assert unknown["total_project_cost_won"] is None
    denied = optimize_budget(candidates=data["candidates"], budget_won=1000, weights=WEIGHTS,
                             must_include=["D-2"])
    assert denied["status"] == "unknown"
    assert denied["unresolved_must_include"] == [
        {"candidate_id": "D-2", "reason": "complaint_status_unknown"},
    ]
    fixed = _build(clusters, complaint_statuses=snapshot, per_repair_cost_won=150)["candidates"]
    assert [candidate["total_project_cost_won"] for candidate in fixed] == [150, None]


def test_duplicate_complaint_ids_are_counted_once_in_each_comparison_branch():
    clusters = [_cluster("D-1", ["a", "a", "b"]), _cluster("D-2", ["b", "c", "d"])]
    data = _build(
        clusters, complaint_statuses={"a": "open", "b": "received", "c": "미완료", "d": None},
        complaint_repair_areas_m2={"a": 1, "b": 2, "c": 3},
        recurrence_reduction_rate=0.1,
    )
    candidates = data["candidates"]
    assert [c["total_project_cost_won"] for c in candidates] == [300, 500]
    result = optimize_budget(candidates=candidates, budget_won=800, weights=WEIGHTS, must_include=["D-1"])
    summary = {
        "selected_facility_count": 2,
        "selected_unresolved_complaint_count": 3,
        "selected_unresolved_complaint_ids": ["a", "b", "c"],
        "selected_unknown_complaint_count": 1,
        "selected_unknown_complaint_ids": ["d"],
    }
    assert result["complaint_summary"] == summary
    comparison = result["baseline_comparison"]
    assert comparison == compare_baselines(optimize_result=result, candidates=candidates)
    assert comparison["cityflow"]["complaint_summary"] == summary
    for branch in comparison["baselines"].values():
        assert branch["complaint_summary"] == summary
        assert branch["benefit_complete"] is True


def test_legacy_baseline_known_zero_and_unknown_benefit_are_distinct():
    candidates = [
        {"id": "D-1", "total_project_cost_won": 5, "weighted_benefit_won": 0},
        {"id": "D-2", "total_project_cost_won": 5, "weighted_benefit_won": None},
    ]
    legacy = {"budget": {"input_won": 10, "spent_won": 0}, "selected": [], "held": []}
    comparison = compare_baselines(optimize_result=legacy, candidates=candidates)
    for branch in comparison["baselines"].values():
        assert branch["total_benefit_won"] == 0
        assert branch["benefit_known_count"] == 1
        assert branch["benefit_unknown_count"] == 1
        assert branch["benefit_complete"] is False
        assert branch["benefit_incomplete_reason"]

    result = optimize_budget(candidates=candidates, budget_won=10, weights=WEIGHTS)
    for branch in result["baseline_comparison"]["baselines"].values():
        assert branch["selected_ids"] == ["D-1"]
        assert branch["benefit_complete"] is True


def test_legacy_comparison_counts_only_valid_ids_and_benefit_integers():
    import json

    legacy = {"budget": {"input_won": 10, "spent_won": 10}, "selected": [
        {"candidate_id": None, "benefit_won": float("nan")},
        {"candidate_id": "D-1", "benefit_won": 0, "complaint_ids": ["c1", "c2"],
         "unknown_complaint_ids": None, "completed_complaint_ids": ["c2"]},
        {"candidate_id": "D-2", "benefit_won": True},
    ]}
    result = compare_baselines(optimize_result=legacy, candidates=[])
    json.dumps(result, allow_nan=False)
    cityflow = result["cityflow"]
    assert cityflow["total_benefit_won"] == 0
    assert cityflow["benefit_known_count"] == 1 and cityflow["benefit_unknown_count"] == 2
    assert cityflow["complaint_summary"]["selected_facility_count"] == 2
    assert cityflow["complaint_summary"]["selected_unknown_complaint_ids"] == ["c1"]


def test_alternate_treatments_and_duplicate_groups_keep_mandatory_site_constraint():
    primary = {"id": "D-1", "duplicate_group": "same", "duplicate_relation": "likely_same"}
    duplicate = {"id": "D-2", "duplicate_group": "same", "duplicate_relation": "likely_same"}
    candidates = [
        {**primary, "treatment_id": "first", "total_project_cost_won": 5, "weighted_benefit_won": 5},
        {**primary, "treatment_id": "second", "total_project_cost_won": 6, "weighted_benefit_won": 10},
        {**duplicate, "total_project_cost_won": 4, "weighted_benefit_won": 30},
    ]
    result = optimize_budget(candidates=candidates, budget_won=6, weights=WEIGHTS, must_include=["D-1"])
    assert [(row["candidate_id"], row["treatment_id"]) for row in result["selected"]] == [("D-1", "second")]
    for branch in result["baseline_comparison"]["baselines"].values():
        assert branch["selected_ids"] == ["D-1"]
    incompatible = optimize_budget(candidates=candidates, budget_won=20, weights=WEIGHTS,
                                   must_include=["D-1", "D-2"])
    assert incompatible["status"] == "infeasible"


def test_receipt_order_uses_pending_dates_and_keeps_missing_dates_at_bottom():
    clusters = [
        _cluster("D-0", ["no-date"], earliest_receipt_date="2024-01-01",
                 complaint_received_dates={"no-date": "2024-01-01"}),
        _cluster("D-1", ["done", "later"], earliest_receipt_date="2024-02-01"),
        _cluster("D-2", ["earlier"], earliest_receipt_date="2025-01-01"),
    ]
    data = _build(
        clusters,
        complaint_statuses={"done": "완료", "no-date": "접수", "later": "접수", "earlier": "접수"},
        complaint_repair_areas_m2={"no-date": 1, "later": 1, "earlier": 1},
        complaint_received_dates={"done": "2024-02-01", "later": "2025-03-01", "earlier": "2025-01-01"},
        recurrence_reduction_rate=0.1,
    )
    candidates = data["candidates"]
    missing, later, earlier = candidates
    assert missing["earliest_unresolved_receipt_date"] is None
    assert later["earliest_receipt_date"] == "2024-02-01"
    assert later["earliest_unresolved_receipt_date"] == "2025-03-01"
    assert earlier["earliest_unresolved_receipt_date"] == "2025-01-01"

    def receipt_order(pool: list[dict], budget: int) -> dict:
        result = optimize_budget(candidates=pool, budget_won=budget, weights=WEIGHTS)
        return result["baseline_comparison"]["baselines"]["receipt_order"]

    branch = receipt_order(candidates, 300)
    assert branch["selected_ids"] == ["D-2", "D-1", "D-0"]
    assert any("접수일 미확인" in warning for warning in branch["warnings"])
    assert receipt_order(candidates, 100)["selected_ids"] == ["D-2"]
    assert receipt_order(_build(clusters, recurrence_reduction_rate=0.1)["candidates"], 7700)["selected_ids"] == ["D-0"]
