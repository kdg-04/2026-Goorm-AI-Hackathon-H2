from __future__ import annotations

import argparse
from hashlib import file_digest
import json
from pathlib import Path
from collections.abc import Callable
from typing import Any
from unittest.mock import patch

from ml.engine import (
    __version__, build_candidates, generate_report, run_cost_scenarios, run_phase43_cost_scenarios,
)
from ml.engine import risk as risk_module
from ml.engine.config import get_default_weights


def sha(path: Path) -> str:
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def read(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def render_template(**inputs: Any) -> str:
    with (
        patch("socket.getaddrinfo", side_effect=RuntimeError("Network disabled during BE1 smoke")) as resolve,
        patch("socket.socket.connect", side_effect=RuntimeError("Network disabled during BE1 smoke")) as connect,
    ):
        report = generate_report(**inputs)
    require(not resolve.called and not connect.called, "Default report attempted network access")
    require(report["template_mode"] is True and report["ai_generated"] is False
            and report["generation"]["mode"] == "TEMPLATE", "Default report did not use template mode")
    return report["content"]


def snapshot(path: Path, value: dict, generate: bool) -> None:
    if generate:
        path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    else:
        require(read(path) == value, f"Regenerated data differs from package: {path.name}")


def aggregate_scenarios(evaluated: dict) -> dict:
    applicability_keys = (
        "cost_known_count", "cost_unknown_count", "cost_zero_count", "cost_positive_count",
        "reason_counts", "source_ids", "cost_basis_counts", "cost_known_total_won",
        "cost_known_min_won", "cost_known_max_won",
    )
    assumption_keys = (
        "repave_cost_per_m2_won", "repave_rate_basis", "unit_cost_source_ids",
        "area_proxy_m2_per_completed_record", "area_proxy_completion_cutoff", "per_repair_cost_won",
    )
    budget_keys = ("budget_won", "status", "eligible_candidate_count", "ineligible_reason_counts")
    plan_keys = (
        "selected_facilities", "selected_unresolved_complaints", "selected_high_risk_facilities",
        "high_risk_facilities_in_cohort", "high_risk_coverage", "spent_won", "remaining_won",
        "budget_utilization", "selected_risk_priority_points", "monetary_benefit_won",
        "benefit_known_count", "benefit_unknown_count",
    )

    def fields(data: dict, names: tuple[str, ...]) -> dict:
        return {key: data[key] for key in names if key in data}

    return {
        "cohort": fields(evaluated["cohort"], (
            "candidate_count", "partial_count", "unresolved_complaint_count", "remaining_area_known_count",
            "status_unknown_candidate_count", "prediction_date", "risk_method",
            "completed_candidate_count", "high_risk_facilities",
        )),
        "objective": evaluated["objective"],
        "area_reference": fields(evaluated["area_reference"], (
            "reference_id", "sample_count", "completion_cutoff_inclusive", "public_catalog_registered_on",
            "public_catalog_modified_on", "unit_basis", "retrospective_scenario_only", "usage",
        )),
        "scenarios": {
            mode: {
                **fields(scenario, ("basis", "simulation", "description")),
                "assumptions": fields(scenario["assumptions"], assumption_keys),
                "applicability": fields(scenario["applicability"], applicability_keys),
                "budgets": [
                    {**fields(budget, budget_keys),
                     "plans": {method: fields(plan, plan_keys) for method, plan in budget["plans"].items()}}
                    for budget in scenario["budgets"]
                ],
            }
            for mode, scenario in evaluated["scenarios"].items()
        },
    }


def render_phase43_examples(
    evaluated: dict,
    area_reference: dict,
    saved_cost_items: dict,
    report_basics: dict,
    source: dict,
    assessment: Callable[[str, dict, dict], str],
) -> dict[str, str]:
    reports = {}
    aggregate = aggregate_scenarios(evaluated)
    sources = [
        source,
        {"id": area_reference["reference_id"], "title": "대구 포트홀 완료 기록 면적 분포",
         "basis": "actual", "url": area_reference["source"]["public_dataset_url"],
         "note": "2025년 완료 대장 기록 기준 · 대리 면적 시나리오용"},
        {"id": "COST-02", "title": "비교용 기존 면적 단가", "basis": "estimated",
         "note": "공법과 현장별 적용 단가의 별도 확인 필요"},
    ]
    cases = (
        ("estimated", "completed_record_area_p50", "completed_record_area_proxy", "완료 민원 기록 기준 대리 면적"),
        ("input", "flat_repair_assumption", "flat_repair_assumption", "가정한 작업 건수 × 담당자 입력 단가"),
    )
    for basis, mode, method, method_label in cases:
        first_budget = evaluated["scenarios"][mode]["budgets"][0]
        result = first_budget["result_snapshot"]
        require(result["status"] in ("optimal", "feasible"), f"No plan in {mode}")
        selected = next((row for row in result["selected"] if row.get("cost_estimation_method") == method), None)
        require(selected is not None, f"No selected candidate with provenance method {method}")
        require(basis in {tag.lower() for tag in selected["basis_tags"]}, f"Incorrect {mode} cost basis")
        comparison = result["baseline_comparison"]
        require(set(comparison["baselines"]) == {"receipt_order", "count_order", "risk_order"},
                f"Missing comparisons in {mode}")
        require(result["budget"]["spent_won"] == sum(s["cost_won"] for s in result["selected"])
                <= first_budget["budget_won"], f"Budget mismatch in {mode}")

        facility = selected["candidate_id"]
        cost_item = saved_cost_items[facility]
        current = {
            "value_won": selected["cost_won"], "basis": basis,
            "area_m2": selected.get("cost_area_m2"), "area_basis": selected.get("cost_area_basis"),
            "area_reference": selected.get("cost_area_reference"),
            "estimation_method": selected["cost_estimation_method"],
            "repair_work_count": selected.get("cost_repair_work_count"),
            "source_ids": selected.get("source_ids", []), "note": selected.get("cost_note"),
        }
        recurrence = (selected.get("benefit_detail") or {}).get("components", {})
        annual = cost_item.get("annual_recurrence_cost") or {}
        if recurrence.get("recurrence_frequency_basis") == "observed_count_annualized_scenario":
            annual = {
                "value_won": recurrence["annual_recurrence_cost_won"], "basis": "estimated",
                "note": "관측 재발 건수가 매년 반복된다는 가정에 별도 재보수 단가 적용",
            }
        costs = {"items": [{
            **cost_item, "initial_repair_cost": current, "annual_recurrence_cost": annual,
            "warnings": selected.get("warnings", []),
        }]}
        saved = {
            **result, **report_basics, "sources": sources,
            "result_id": f"DEMO-{basis.upper()}", "scenario_mode": basis,
            "complaint_overview": {
                "facility_count": evaluated["cohort"]["candidate_count"],
                "unresolved_complaint_count": evaluated["cohort"]["unresolved_complaint_count"],
            },
            "warnings": [
                *result["warnings"], "비용 및 예산 비교용입니다. 현장 확인과 집행 승인 자료가 필요합니다.",
            ],
        }
        budget_html = render_template(
            optimize_result=saved, comparison=comparison, cost_estimation=costs,
            cost_scenarios={"scenarios": {mode: aggregate["scenarios"][mode]}},
        )
        assessment_html = assessment(facility, costs, saved)
        for report in (budget_html, assessment_html):
            require(basis.upper() in report and method_label in report
                    and f"{current['value_won']:,}원" in report, f"Report lost the stored {mode} cost provenance")
        reports[f"budget_{basis}.html"] = budget_html
        reports[f"assessment_{basis}.html"] = assessment_html
    return reports


def main(generate: bool) -> None:
    root = Path(__file__).resolve().parent
    require(Path(risk_module.__file__).resolve().is_relative_to(root), "Loaded an external engine")
    require(not (root / "data-raw").exists() and not (root / ".git").exists(), "Raw data or Git retained")
    manifest = read(root / "manifest.json")
    require(manifest["engine_version"] == __version__, "Package engine version mismatch")
    for name, expected in manifest.get("files", {}).items():
        path = (root / name).resolve()
        require(path.is_relative_to(root) and sha(path) == expected, f"Package hash mismatch: {name}")
    model = root / manifest["model"]["path"]
    require(sha(model) == manifest["model"]["sha256"], "Champion hash mismatch")
    rows = read(root / "data/be2_complaints.json")
    clusters = read(root / "data/clusters.json")
    by_id = {row["complaint_id"]: row for row in rows}
    require(len(by_id) == len(rows) == manifest["data"]["complaint_count"], "Duplicate or missing BE2 IDs")
    require(sorted(cid for cluster in clusters for cid in cluster["complaint_ids"]) == sorted(by_id),
            "Cluster/BE2 IDs differ")
    cutoff = manifest["data"]["snapshot_through"]
    built = build_candidates(
        clusters=clusters, model_path=str(model), prediction_date=cutoff,
        complaint_statuses={key: row["status"] for key, row in by_id.items()},
        complaint_repair_areas_m2={key: row["repair_area_m2"] for key, row in by_id.items()},
        complaint_received_dates={key: row["received_at"] for key, row in by_id.items()},
    )
    candidates = built["candidates"]
    weights = get_default_weights()
    require(built["metadata"]["weights_used"] == weights, "Package default weights mismatch")
    require(built["risk_assessment"]["metadata"]["method"] == "model", "Champion inference did not run")
    unresolved = {cid for cid, row in by_id.items() if row["status"] in ("PENDING", "IN_PROGRESS")}
    require({cid for candidate in candidates for cid in candidate["unresolved_complaint_ids"]} == unresolved,
            "Candidate statuses differ from BE2")
    require(not any(c["completion_status"] == "completed" for c in candidates), "Completed candidate retained")
    require(all(c["total_project_cost_won"] is None for c in candidates), "Unverified production cost assigned")
    snapshot(root / "data/candidates.json", {
        "data_version": manifest["data"]["be2_data_version"], "data_as_of": cutoff,
        "assumptions": {"basis": "unknown", "weights": weights},
        "candidates": candidates,
    }, generate)

    budget = 5_000_000
    evaluated = run_cost_scenarios(clusters=clusters, complaints=rows, budgets_won=[budget],
                                   model_path=str(model), prediction_date=cutoff, include_result_snapshots=True)
    all_modes = evaluated["scenarios"]
    for mode in ("actual", "official_estimated", "input"):
        require(all_modes[mode]["budgets"][0]["status"] == "no_candidates",
                f"Unverified production cost became actionable in {mode}")
    scenario = all_modes["mock"]["pricing_sensitivity"]["heterogeneous_by_unresolved_count"]["budgets"][0]
    result = scenario["result_snapshot"]
    comparison = result["baseline_comparison"]
    require(result["weights_used"] == weights, "Optimizer did not use the central defaults")
    require(result["status"] == "optimal" and bool(result["selected"]), "No plan in the specified mock scenario")
    require(result["budget"]["spent_won"] == sum(s["cost_won"] for s in result["selected"]) <= budget,
            "Budget mismatch")
    require(set(comparison["baselines"]) == {"receipt_order", "count_order", "risk_order"}, "Missing comparisons")
    lookup = {c["id"]: c for c in candidates}
    for stats in (comparison["cityflow"], *comparison["baselines"].values()):
        ids = set(stats["selected_ids"])
        complaint_ids = {cid for facility in ids for cid in lookup[facility]["unresolved_complaint_ids"]}
        summary = stats["complaint_summary"]
        require(summary["selected_facility_count"] == len(ids), "Facility count mismatch")
        require(complaint_ids <= unresolved and set(summary["selected_unresolved_complaint_ids"]) == complaint_ids,
                "Complaint identity mismatch")
        require(stats["total_cost_won"] <= budget and stats["total_benefit_won"] is None,
                "Baseline budget or monetary benefit mismatch")

    source = {"id": "BE2-2025", "title": "대구공공시설관리공단 포트홀 발생 정보 · BE2 정제",
              "url": manifest["data"]["source"], "basis": "actual"}
    reference = {"id": "MOCK-ONE-REPAIR", "title": "시연용 가상 비용",
                 "basis": "mock", "note": "미처리 민원 1/2/3건 이상에 5만/10만/20만 원을 가상 배정"}
    report_basics = {"data_as_of": {"포트홀": cutoff}, "data_version": manifest["data"]["be2_data_version"]}
    saved = {
        **result, **report_basics, "result_id": "DEMO-5M",
        "complaint_overview": {"facility_count": len(candidates), "unresolved_complaint_count": len(unresolved)},
        "sources": [source, reference], "scenario_mode": "mock",
        "warnings": [*result["warnings"], "시연용 비용과 예산입니다. 현장 확인 및 집행 승인 자료가 필요합니다."],
    }
    budget_html = render_template(optimize_result=saved, comparison=comparison)
    require(f"{result['budget']['spent_won']:,}원" in budget_html and "MOCK" in budget_html,
            "Budget report did not preserve saved amounts or simulation status")

    cluster_by_id = {c["id"]: c for c in clusters}

    def assessment(facility: str, cost_estimation: dict, saved_result: dict) -> str:
        history = [
            {"completed_at": by_id[cid]["completed_at"], "repair_area_m2": by_id[cid]["repair_area_m2"],
             "source_ids": [source["id"]]}
            for cid in lookup[facility]["completed_complaint_ids"]
        ]
        current = {**cluster_by_id[facility], **lookup[facility],
                   "repair_history": history, "source_ids": [source["id"]]}
        return render_template(
            kind="candidate_assessment", optimize_result=saved_result,
            candidate_snapshot=current, risk_assessment=built["risk_assessment"], cost_estimation=cost_estimation,
        )

    facility = result["selected"][0]["candidate_id"]
    assessment_html = assessment(facility, built["cost_estimation"], {**report_basics, "sources": [source]})
    require(facility in assessment_html and "UNKNOWN" in assessment_html and "모델 기반 위험 평가" in assessment_html,
            "Assessment did not preserve facility, unknown cost, or Champion method")
    reports = {"candidate_assessment.html": assessment_html, "budget_summary.html": budget_html}
    area_reference = read(root / "ml/data/repair_area_reference.json")
    evaluated_phase43 = run_phase43_cost_scenarios(
        clusters=clusters, complaints=rows, area_reference=area_reference,
        comparison_rate_won_per_m2=55_000, flat_repair_cost_won=6_600, model_path=str(model),
        prediction_date=cutoff, include_result_snapshots=True, selection_objective="monetary_benefit",
        recurrence_reduction_rate=0.1, recurrence_cost_per_repair_won=6_600,
    )
    phase43 = aggregate_scenarios(evaluated_phase43)
    require(phase43["objective"]["kind"] == "monetary_benefit", "Demo objective differs from BE1")
    require(phase43["scenarios"]["flat_repair_assumption"]["budgets"][0]["budget_won"] == 1_000_000,
            "Demo budget differs from BE1")
    require(phase43["scenarios"]["unknown"]["budgets"][0]["status"] == "no_candidates",
            "Unknown costs became actionable without explicit pricing")
    saved_cost_items = {item["cluster_id"]: item for item in built["cost_estimation"]["items"]}
    reports.update(render_phase43_examples(evaluated_phase43, area_reference, saved_cost_items,
                                          report_basics, source, assessment))
    snapshot(root / "data/cost-scenarios.json", phase43, generate)
    samples = root / "examples"
    if generate:
        samples.mkdir()
    for filename, output in reports.items():
        path = samples / filename
        if generate:
            path.write_text(output, encoding="utf-8")
        else:
            require(path.read_text(encoding="utf-8") == output, f"Report snapshot changed: {filename}")
    print(json.dumps({
        "status": result["status"], "scenario": "mock", "total_facilities": len(clusters),
        "active_facilities": len(candidates), "completed_facilities": len(clusters) - len(candidates),
        "partial_facilities": sum(c["completion_status"] == "partial" for c in candidates),
        "unresolved_complaints": len(unresolved),
        "selected_facilities": len(result["selected"]),
        "selected_unresolved": result["complaint_summary"]["selected_unresolved_complaint_count"],
        "spent_won": result["budget"]["spent_won"], "budget_won": budget, "raw_csv_present": False,
        "playbook_runtime_required": False, "report_examples": len(reports), "report_mode": "TEMPLATE",
        "phase43_cost_scenarios": list(phase43["scenarios"]), "weights_used": weights,
    }, ensure_ascii=False, allow_nan=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Verify CityFlow in an isolated BE1 package.")
    parser.add_argument("--generate", action="store_true")
    main(parser.parse_args().generate)
