"""Phase 4.3 cost provenance, recurrence and same-scope comparison checks."""

from __future__ import annotations

import json
from pathlib import Path

from ml.engine import build_candidates, generate_report, optimize_budget


REFERENCE = Path(__file__).resolve().parents[1] / "data" / "repair_area_reference.json"


def evaluate(config_path: str | None = None) -> dict:
    checks = []
    mandatory_fails = set()

    def record(name: str, passed: bool, mandatory: str) -> None:
        checks.append({"name": name, "passed": passed, "points": 2 if passed else 0})
        if not passed:
            mandatory_fails.add(mandatory)

    area_reference = json.loads(REFERENCE.read_text(encoding="utf-8"))
    sample = area_reference["common_sample"]
    median = area_reference["proxy_area_m2_per_completed_record"]["p50"]
    record("완료 기록 면적 출처, 관측 기준일, 표본과 대표값 확인",
           sample["sample_count"] == 7187 and median == sample["p50_m2"] == 0.12
           and area_reference["completion_cutoff_inclusive"] == "2025-12-31"
           and area_reference["scenario_proxy_basis"] == "ESTIMATED"
           and area_reference["applicability"]["scenario_only"]
           and not area_reference["applicability"]["crew_inference_allowed"],
           "unverified_cost_as_actual")

    clusters = [
        {"id": "D-001", "complaint_ids": ["C-1", "C-2", "C-2", "C-3"], "record_count": 12,
         "recur_count": 4, "early_recur_count": 1, "repair_area_m2": 50.0},
        {"id": "D-002", "complaint_ids": ["C-4"], "record_count": 8,
         "recur_count": 2, "early_recur_count": 1, "repair_area_m2": 0.02},
    ]
    input_scope = {
        "clusters": clusters,
        "complaint_statuses": {"C-1": "COMPLETED", "C-2": "PENDING", "C-3": "IN_PROGRESS", "C-4": "PENDING"},
        "complaint_repair_areas_m2": {"C-1": 50.0, "C-2": None, "C-3": None, "C-4": 0.02},
        "config_path": config_path,
    }
    fixed = build_candidates(**input_scope, repave_cost_per_m2_won=55000, per_repair_cost_won=6600)
    prices = [row["initial_repair_cost"] for row in fixed["cost_estimation"]["items"]]
    record("정액 한 건과 확인된 면적의 우선순위 및 완료 범위 제외",
           [price["value_won"] for price in prices] == [6600, 1100]
           and [price["basis"] for price in prices] == ["input", "input"]
           and prices[0]["repair_work_count"] == 1
           and fixed["candidates"][0]["unresolved_complaint_ids"] == ["C-2", "C-3"],
           "cost_benefit_error")

    estimated = build_candidates(
        **input_scope, repave_cost_per_m2_won=55000,
        area_proxy_m2_per_completed_record=median,
        area_proxy_completion_cutoff=area_reference["completion_cutoff_inclusive"],
        unit_cost_source_ids=[area_reference["reference_id"]],
        prediction_date=area_reference["public_catalog_modified_on"],
    )
    proxy = estimated["cost_estimation"]["items"][0]["initial_repair_cost"]
    record("완료기록 면적 대푯값 추정 및 출처 보존",
           proxy["value_won"] == 6600 and proxy["basis"] == "estimated"
           and proxy["area_m2"] == 0.12 and area_reference["reference_id"] in proxy["source_ids"],
           "unverified_cost_as_actual")

    unpriced = build_candidates(**input_scope)
    record("단가·재발 효과 미입력 시 현재 비용과 편익 미확인",
           all(row["total_project_cost_won"] is None for row in unpriced["candidates"])
           and all(row["weighted_benefit_won"] is None for row in fixed["candidates"]),
           "cost_benefit_error")

    result = optimize_budget(candidates=fixed["candidates"], budget_won=7700,
                             must_include=["D-001"], assumptions={
                                 "recurrence_reduction_rate": 0.1,
                                 "recurrence_cost_per_repair_won": 6600,
                             })
    comparison = result["baseline_comparison"]
    methods = [comparison["cityflow"], *comparison["baselines"].values()]
    record("동일한 비용·편익·예산·필수 조치와 고유 민원 집계",
           len(methods) == 4 and all(set(row["selected_ids"]) == {"D-001", "D-002"}
               and row["total_cost_won"] == 7700
               and row["complaint_summary"]["selected_unresolved_complaint_count"] == 3
               and row["total_benefit_won"] == methods[0]["total_benefit_won"] for row in methods),
           "safety_measure_missing")

    output = generate_report(kind="budget_summary", optimize_result=result, comparison=comparison, format="dict")
    summary = output["content"]["summary"]
    record("보고서 예산, 집행액 및 실제 적용 근거 보존",
           summary["budget_input_won"] == 7700 and summary["budget_spent_won"] == 7700
           and summary["budget_remaining_won"] == 0
           and all("input" in item.get("basis_tags", []) for item in result["selected"]),
           "report_fabrication")

    return {"score": sum(check["points"] for check in checks), "max_score": 12,
            "checks": checks, "mandatory_fails": sorted(mandatory_fails), "not_verified": []}
