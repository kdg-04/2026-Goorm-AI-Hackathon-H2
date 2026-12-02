from __future__ import annotations

import pytest

from ml.engine import compare_baselines, optimize_budget
from ml.engine.cost_scenarios import run_cost_scenarios
from ml.engine.types import ValidationError


_WEIGHTS = {"safety": 0, "road": 1, "equity": 0}


def _inputs() -> dict:
    return {
        "clusters": [
            {"id": "D-A", "complaint_ids": ["A1", "A2"], "recur_count": 2, "early_recur_count": 2,
             "record_count": 3, "repair_area_m2": 10, "actual_repair_cost_won": 99_999},
            {"id": "D-B", "complaint_ids": ["B1"], "recur_count": 0, "early_recur_count": 0,
             "record_count": 2, "repair_area_m2": 2},
        ],
        "complaints": [
            {"complaint_id": "A1", "status": "COMPLETED", "repair_area_m2": 8},
            {"complaint_id": "A2", "status": "PENDING", "repair_area_m2": 2, "received_at": "2025-02-01"},
            {"complaint_id": "B1", "status": "IN_PROGRESS", "repair_area_m2": None, "received_at": "2025-01-01"},
        ],
        "budgets_won": [130_000],
    }


def test_observed_area_and_historic_paid_amount_do_not_establish_a_work_price():
    result = run_cost_scenarios(**_inputs())
    assert result["cohort"]["candidate_count"] == 2
    assert result["cohort"]["remaining_area_known_count"] == 1
    for key in ("actual", "official_estimated", "input"):
        scenario = result["scenarios"][key]
        assert scenario["applicability"]["cost_unknown_count"] == 2
        assert scenario["budgets"][0]["status"] == "no_candidates"
        assert scenario["budgets"][0]["plans"] == {}
    mock = result["scenarios"]["mock"]
    assert mock["simulation"] is True
    assert mock["applicability"]["cost_positive_count"] == 2
    assert mock["budgets"][0]["plans"]["cityflow"]["monetary_benefit_won"] is None
    assert mock["budgets"][0]["plans"]["receipt_order"]["selected_ids"] == ["D-B"]
    assert mock["pricing_sensitivity"]["heterogeneous_by_unresolved_count"]["simulation"] is True


def test_sourced_current_records_and_verified_work_are_required_and_kept_distinct():
    source = {"complaint_ids": ["A2"], "source_ids": ["site-sheet"], "repair_area_m2": 2,
              "method": "lc401_small_asphalt_placement", "uses_paver": False, "layer_count": 1,
              "course": "surface", "thickness_cm": 5}
    input_price = {"unit": "per_repair", "unit_cost_won": 30_000, "source_ids": ["officer-price"],
                   "method": "lc401_small_asphalt_placement", "min_area_m2": 1, "max_area_m2": 3}
    pending = run_cost_scenarios(
        **_inputs(), work_evidence={"D-A": source}, input_cost=input_price,
        current_cost_records={"D-A": {"record_kind": "confirmed_quote", "complaint_ids": ["A1", "A2"],
                                     "source_ids": ["quote"], "remaining_cost_won": 10_000}},
    )["scenarios"]
    assert pending["actual"]["applicability"]["cost_known_count"] == 0
    assert pending["official_estimated"]["applicability"]["reason_counts"]["official_full_cost_components_missing"] == 1
    assert pending["input"]["budgets"][0]["plans"]["cityflow"]["spent_won"] == 30_000

    completed = run_cost_scenarios(
        **_inputs(), work_evidence={"D-A": {**source, "remaining_components_complete": True,
                                          "remaining_components_cost_won": 11_000,
                                          "remaining_components_source_ids": ["parts"]}},
        current_cost_records={"D-A": {"record_kind": "confirmed_quote", "complaint_ids": ["A2"],
                                     "source_ids": ["quote"], "remaining_cost_won": 50_000}},
    )["scenarios"]
    assert completed["actual"]["budgets"][0]["plans"]["cityflow"]["spent_won"] == 50_000
    assert completed["official_estimated"]["budgets"][0]["plans"]["cityflow"]["spent_won"] == 26_772
    assert completed["official_estimated"]["applicability"]["source_ids"] == [
        "CODIL-2026-H1-LC401.00750", "parts", "site-sheet",
    ]
    with pytest.raises(ValidationError):
        run_cost_scenarios(**_inputs(), input_cost={**input_price, "max_area_m2": None})


def test_priority_mode_preserves_money_null_and_same_baseline_eligibility():
    candidates = [
        {"id": "A", "total_project_cost_won": 20, "weighted_benefit_won": None, "risk_score": 0.9},
        {"id": "B", "total_project_cost_won": 20, "weighted_benefit_won": 100, "risk_score": 0.3},
        {"id": "C", "total_project_cost_won": 20, "weighted_benefit_won": None, "risk_score": None},
    ]
    default = optimize_budget(candidates=candidates, budget_won=20, weights=_WEIGHTS)
    assert default["selected"][0]["candidate_id"] == "B"
    result = optimize_budget(
        candidates=candidates, budget_won=20, weights=_WEIGHTS, selection_objective="risk_priority",
    )
    assert result["selected"][0]["candidate_id"] == "A"
    assert result["selected"][0]["risk_priority_points"] == 0.9
    assert result["selected"][0]["weighted_score"] is None
    assert result["selected"][0]["benefit_won"] is None
    assert result["baseline_comparison"]["cityflow"]["total_benefit_won"] is None
    assert result["baseline_comparison"] == compare_baselines(optimize_result=result, candidates=candidates)
    assert all("C" not in branch["selected_ids"] for branch in result["baseline_comparison"]["baselines"].values())
    assert any(row["candidate_id"] == "C" and row["reason"] == "risk_priority_unknown" for row in result["held"])


@pytest.mark.parametrize(("missing_field", "expected_reason"), (
    ("total_project_cost_won", "input_needed"),
    ("risk_score", "risk_priority_unknown"),
))
def test_missing_required_priority_input_blocks_the_plan_and_baselines(
    missing_field: str, expected_reason: str,
) -> None:
    required = {"id": "D-REQUIRED", "total_project_cost_won": 80, "risk_score": 0.7,
                "weighted_benefit_won": None, missing_field: None}
    optional = {"id": "D-OPTIONAL", "total_project_cost_won": 20, "risk_score": 0.9,
                "weighted_benefit_won": None}
    result = optimize_budget(candidates=[required, optional], budget_won=100,
                             must_include=[required["id"]], selection_objective="risk_priority")

    assert result["status"] == "unknown"
    assert result["selected"] == []
    assert result["budget"]["spent_won"] == 0
    assert [(row["candidate_id"], row["reason"]) for row in result["unresolved_must_include"]] == [
        (required["id"], expected_reason),
    ]
    comparison = compare_baselines(optimize_result=result, candidates=[required, optional])
    assert comparison["status"] == "unknown"
    assert not comparison["cityflow"] and not comparison["baselines"]


def test_fixed_input_rate_accepts_verified_size_interval_without_exact_area():
    scope = {"complaint_ids": ["B1"], "method": "patch", "source_ids": ["survey"],
             "repair_area_min_m2": 1, "repair_area_max_m2": 2}
    rate = {"unit": "per_repair", "unit_cost_won": 40_000, "source_ids": ["officer"],
            "method": "patch", "min_area_m2": 0.5, "max_area_m2": 3}
    stats = run_cost_scenarios(**_inputs(), work_evidence={"D-B": scope}, input_cost=rate,
                               must_include=["D-B"])
    assert stats["scenarios"]["input"]["budgets"][0]["plans"]["cityflow"]["spent_won"] == 40_000
    for rejected in ({**rate, "max_area_m2": 1.5}, {**rate, "unit": "per_m2"}):
        stats = run_cost_scenarios(**_inputs(), work_evidence={"D-B": scope}, input_cost=rejected)
        assert stats["scenarios"]["input"]["applicability"]["cost_known_count"] == 0
