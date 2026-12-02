from __future__ import annotations

import pytest

from ml.engine import build_candidates, compare_baselines, estimate_cost, optimize_budget
from ml.engine.cost_scenarios import run_phase43_cost_scenarios
from ml.engine.types import DEFAULT_BASELINES, ValidationError


def _cluster(candidate_id: str, complaint_ids: list[str], **extra) -> dict:
    return {
        "id": candidate_id, "lat": 35.87, "lon": 128.60, "repair_area_m2": 77,
        "record_count": 5, "recur_count": 2, "early_recur_count": 1,
        "complaint_ids": complaint_ids, **extra,
    }


def _build(clusters: list[dict], **kwargs) -> dict:
    return build_candidates(
        clusters=clusters, prediction_date="2025-12-31",
        complaint_statuses={"done": "completed", "a": "pending", "b": "in_progress"},
        complaint_repair_areas_m2={"done": 12, "a": 0.02, "b": None}, **kwargs,
    )


def _cost_by_id(result: dict) -> dict:
    return {row["cluster_id"]: row["initial_repair_cost"] for row in result["cost_estimation"]["items"]}


def _reference() -> dict:
    return {
        "reference_id": "REF-AREA", "sample_count": 7187,
        "completion_cutoff_inclusive": "2025-12-31", "public_catalog_registered_on": "2026-08-31",
        "unit_basis": "PROJECT_ASSUMED_M2",
    }


def test_unknown_default_and_historical_actual_distinct_from_cost():
    result = _build([
        _cluster("D-A", ["a"], actual_repair_cost_won=20_000, actual_repair_cost_source_ids=["PAID"]),
        _cluster("D-DONE", ["done"]), _cluster("D-UNCERTAIN", ["unknown"]),
    ])
    active, unknown = result["candidates"]
    cost, *_ = result["cost_estimation"]["items"]
    assert active["total_project_cost_won"] is None and active["cost_basis"] == "unknown"
    assert active["weighted_benefit_won"] is None
    assert cost["annual_recurrence_cost"]["value_won"] is None
    assert cost["historical_actual_repair_cost"]["value_won"] == 20_000
    assert "PAID" not in active["source_ids"]
    assert result["completed_candidates"][0]["total_project_cost_won"] == 0
    assert unknown["total_project_cost_won"] is None


def test_assumed_flat_uses_one_work_per_pending_facility_and_retains_recorded_area():
    result = _build([
        _cluster("D-MEASURED", ["a", "done", "unknown"]),
        _cluster("D-INCOMPLETE", ["a", "a", "b", "done"]),
        _cluster("D-DONE", ["done"]), _cluster("D-UNKNOWN", ["unknown"]),
    ], per_repair_cost_won=6600, repave_cost_per_m2_won=55_000)
    costs = _cost_by_id(result)
    assert costs["D-MEASURED"]["value_won"] == 1100
    assert costs["D-MEASURED"]["basis"] == "input"
    assert costs["D-MEASURED"]["estimation_method"] == "measured_area_rate"
    flat = costs["D-INCOMPLETE"]
    assert flat["basis"] == "input" and flat["value_won"] == 6600
    assert flat["repair_work_count"] == 1 and flat["estimation_method"] == "flat_repair_assumption"
    assert "가정" in flat["note"]
    assert costs["D-DONE"]["value_won"] == 0
    assert costs["D-UNKNOWN"]["value_won"] is None
    strict = _build([_cluster("D-INCOMPLETE", ["a", "b"])],
                    per_repair_cost_won=6600, allow_assumed_flat_repair=False)
    assert strict["candidates"][0]["total_project_cost_won"] is None


def test_verified_job_count_applies_once_and_requires_exact_pending_scope():
    exact_evidence = {"work_count": 3, "complaint_ids": ["a"], "source_ids": ["WORK-PLAN"]}
    result = _build([
        _cluster("D-A", ["a", "done"], repair_work_evidence=exact_evidence),
        _cluster("D-B", ["b"], repair_work_evidence=exact_evidence),
        _cluster("D-C", ["b"], repair_work_evidence={**exact_evidence, "complaint_ids": ["b"], "work_count": True}),
    ], per_repair_cost_won=6600, repave_cost_per_m2_won=55_000,
        unit_cost_source_ids=["INPUT-UNIT"], allow_assumed_flat_repair=False)
    verified, wrong_scope, invalid_count = result["candidates"]
    assert verified["total_project_cost_won"] == 19_800
    assert verified["cost_estimation_method"] == "flat_repair_work"
    assert verified["cost_repair_work_count"] == 3
    assert verified["source_ids"] == ["INPUT-UNIT", "WORK-PLAN"]
    assert wrong_scope["total_project_cost_won"] is None
    assert invalid_count["total_project_cost_won"] is None


def test_completed_record_proxy_preserves_measured_area_and_partial_subtotal():
    result = build_candidates(
        clusters=[_cluster("D-EXACT", ["a"]), _cluster("D-PARTIAL", ["b", "c", "d"])],
        prediction_date="2025-12-31",
        complaint_statuses=dict.fromkeys("abcd", "pending"),
        complaint_repair_areas_m2={"a": 0.02, "b": 0.09, "c": 0.09},
        repave_cost_per_m2_won=55_000, repave_rate_basis="estimated", unit_cost_source_ids=["COST-02"],
        area_proxy_m2_per_completed_record=0.12, area_proxy_source_ids=["REF-AREA"],
        area_proxy_completion_cutoff="2025-12-31", area_proxy_reference=_reference(),
    )
    exact, proxy = result["candidates"]
    assert exact["cost_area_m2"] == 0.02 and exact["total_project_cost_won"] == 1100
    assert exact["cost_area_reference"] is None and exact["source_ids"] == ["COST-02"]
    assert proxy["cost_area_m2"] == 0.18 and proxy["total_project_cost_won"] == 9900
    assert proxy["cost_estimation_method"] == "completed_record_area_proxy"
    assert proxy["cost_basis"] == "estimated"
    assert proxy["source_ids"] == ["COST-02", "REF-AREA"]
    assert proxy["cost_area_reference"]["sample_count"] == 7187
    assert proxy["cost_area_reference"]["retrospective_scenario_only"] is True
    assert proxy["weighted_benefit_won"] is None


@pytest.mark.parametrize("overrides", [
    {"prediction_date": "2025-11-30"}, {"area_proxy_source_ids": []},
    {"area_proxy_m2_per_completed_record": float("nan")}, {"repave_cost_per_m2_won": None},
])
def test_area_proxy_rejects_incompatible_evidence(overrides):
    defaults = {
        "prediction_date": "2025-12-31", "area_proxy_completion_cutoff": "2025-12-31",
        "area_proxy_m2_per_completed_record": 0.12, "area_proxy_source_ids": ["REF-AREA"],
        "repave_cost_per_m2_won": 55_000,
    }
    with pytest.raises(ValidationError):
        estimate_cost(clusters=[], **{**defaults, **overrides})


def test_existing_backend_json_assumptions_opt_in_monetary_benefit_without_changing_price():
    candidates = _build([
        _cluster("D-YES", ["a"]), _cluster("D-ZERO", ["b"], recur_count=0),
    ], per_repair_cost_won=6600, repave_cost_per_m2_won=55_000)["candidates"]
    default = optimize_budget(candidates=candidates, budget_won=10_000)
    assert default["status"] == "no_candidates"
    assert {row["reason"] for row in default["held"]} == {"benefit_unknown"}
    plan = optimize_budget(
        candidates=candidates, budget_won=10_000,
        assumptions={
            "recurrence_reduction_rate": 0.1, "recurrence_cost_per_repair_won": 6600,
            "analysis_years": 1, "discount_rate": 0,
        },
    )
    selected, = plan["selected"]
    assert selected["cost_won"] == 1100
    assert selected["benefit_won"] == 1320 and selected["bc_ratio"] == 1.2
    assert selected["benefit_detail"]["components"]["annual_recurrence_cost_won"] == 13_200
    assert plan["assumptions_used"]["recurrence_frequency_basis"] == "observed_count_annualized_scenario"
    assert candidates[0]["weighted_benefit_won"] is None
    assert {row["reason"] for row in plan["held"]} == {"benefit_unknown"}
    assert compare_baselines(optimize_result=plan, candidates=candidates) == plan["baseline_comparison"]
    custom = compare_baselines(optimize_result=plan, candidates=candidates, baselines=["receipt_order"])
    assert custom["baselines"] == {"receipt_order": plan["baseline_comparison"]["baselines"]["receipt_order"]}
    risk = optimize_budget(candidates=candidates, budget_won=10_000, assumptions={"selection_objective": "risk_priority"})
    assert risk["selection_objective"] == "risk_priority"
    assert len(risk["selected"]) == 2 and all(row["benefit_won"] is None for row in risk["selected"])
    with pytest.raises(ValidationError, match="함께 입력"):
        optimize_budget(candidates=candidates, budget_won=10_000, assumptions={"recurrence_reduction_rate": 0.1})


def test_phase43_scenarios_use_four_methods_and_do_not_price_unknown_cost():
    rows = _build([_cluster("D-MEASURED", ["a"]), _cluster("D-PROXY", ["b"])])["candidates"]
    assert all(row["total_project_cost_won"] is None for row in rows)
    trial = run_phase43_cost_scenarios(
        clusters=[_cluster("D-MEASURED", ["a"]), _cluster("D-PROXY", ["b"])],
        complaints=[
            {"complaint_id": "a", "status": "pending", "repair_area_m2": 0.02},
            {"complaint_id": "b", "status": "pending", "repair_area_m2": None},
        ],
        area_reference={
            **_reference(), "proxy_area_m2_per_completed_record": {"p25": 0.06, "p50": 0.12, "p90": 1},
            "common_sample": {"sample_count": 7187},
        },
        prediction_date="2025-12-31", budgets_won=[10_000],
    )
    assert trial["area_reference"]["sample_count"] == 7187
    assert trial["scenarios"]["unknown"]["applicability"]["cost_known_total_won"] is None
    for scenario in trial["scenarios"].values():
        budget, = scenario["budgets"]
        assert set(budget["plans"]) == {"cityflow", *DEFAULT_BASELINES}
        for plan in budget["plans"].values():
            assert plan["monetary_benefit_won"] is None
            assert plan["spent_won"] + plan["remaining_won"] == 10_000
