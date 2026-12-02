"""Evidence-bounded estimates and risk-priority comparisons for a live snapshot."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from math import isfinite
from pathlib import Path
from typing import Any

from ml.engine import build_candidates, optimize_budget
from ml.engine.types import DEFAULT_BASELINES, ValidationError


_DEFAULT_BUDGETS = (5_000_000, 10_000_000, 30_000_000, 50_000_000, 100_000_000, 300_000_000)
_PHASE43_BUDGETS = (1_000_000, 5_000_000, 20_000_000)
_COMPARISON_METHODS = ("cityflow", *DEFAULT_BASELINES)
_OFFICIAL_SOURCE = "CODIL-2026-H1-LC401.00750"
_OFFICIAL_RATE = 7_886
_OFFICIAL_URL = "https://www.codil.or.kr/filebank/files/202601/helpdesk/BBS_202601021024178292.pdf?atchFileId=FILE_000000000011034&fileSn=2"
_SCENARIOS = {
    "actual": ("ACTUAL", False, "현재 미처리 작업과 범위가 일치하는 확인된 잔여 금액"),
    "official_estimated": ("ESTIMATED", False, "공식 시공 단가와 별도 검증된 나머지 항목의 합계"),
    "input": ("INPUT", False, "공법과 적용 규모가 확인된 작업에 담당자 단가 적용"),
    "mock": ("MOCK", True, "실제 후보 위험 점수에 가상의 표준 보수 작업 1회 비용 적용"),
}


def run_cost_scenarios(
    *,
    clusters: list[dict[str, Any]],
    complaints: list[dict[str, Any]],
    budgets_won: list[int] | None = None,
    work_evidence: dict[str, dict[str, Any]] | None = None,
    current_cost_records: dict[str, dict[str, Any]] | None = None,
    input_cost: dict[str, Any] | None = None,
    mock_cost_per_repair_won: int = 120_000,
    must_include: list[str] | None = None,
    exclude: list[str] | None = None,
    model_path: str | None = None,
    config_path: str | None = None,
    prediction_date: str | None = None,
    include_result_snapshots: bool = False,
) -> dict[str, Any]:
    """Compare four pricing bases using the same confirmed-pending cohort.

    ``work_evidence`` is keyed by candidate ID and must identify the exact
    unresolved ``complaint_ids``, ``method`` and ``source_ids``. Area-based rates
    need a positive ``repair_area_m2``. A fixed price also accepts a verified
    ``repair_area_min_m2`` to ``repair_area_max_m2`` range inside its pricing scope. The CODIL scenario also verifies the construction scope
    and requires complete source-backed cost components beyond the listed rate.
    ``current_cost_records`` accept ``confirmed_quote``, ``approved_plan``, or
    ``payment_ledger`` with the exact scope, sources and ``remaining_cost_won``.
    ``input_cost`` includes ``method``, ``unit`` (``per_m2`` or ``per_repair``),
    ``unit_cost_won`` and ``source_ids``. A per-repair quote requires explicit
    inclusive ``min_area_m2`` and ``max_area_m2`` bounds.
    """
    if type(mock_cost_per_repair_won) is not int or mock_cost_per_repair_won <= 0:
        raise ValidationError("시뮬레이션 단가는 양의 정수여야 한다", "mock_cost_per_repair_won")
    _validate_input_cost(input_cost)
    by_complaint = {row["complaint_id"]: row for row in complaints}
    if len(by_complaint) != len(complaints):
        raise ValidationError("최신 스냅샷에 중복 민원 ID가 있다", "complaints")
    built = build_candidates(
        clusters=clusters,
        model_path=model_path,
        config_path=config_path,
        prediction_date=prediction_date,
        complaint_statuses={cid: row.get("status") for cid, row in by_complaint.items()},
        complaint_repair_areas_m2={cid: row.get("repair_area_m2") for cid, row in by_complaint.items()},
        complaint_received_dates={cid: row.get("received_at") for cid, row in by_complaint.items()},
    )
    cohort = [c for c in built["candidates"] if c["unresolved_complaint_ids"]]
    by_candidate = {row["id"]: row for row in cohort}
    budgets = list(_DEFAULT_BUDGETS) if budgets_won is None else budgets_won
    evidence = work_evidence or {}
    records = current_cost_records or {}
    scenarios = {}
    for key, (basis, simulation, description) in _SCENARIOS.items():
        assessed = [
            _assess_cost(key, candidate, evidence.get(candidate["id"]), records.get(candidate["id"]),
                         input_cost, mock_cost_per_repair_won)
            for candidate in cohort
        ]
        scenarios[key] = {
            "basis": basis,
            "simulation": simulation,
            "description": description,
            "assumptions": _assumptions(key, input_cost, mock_cost_per_repair_won),
            "applicability": _applicability(assessed),
            "budgets": [_compare_budget(assessed, budget, by_candidate, must_include, exclude,
                                        include_result_snapshots) for budget in budgets],
        }
    scenarios["mock"]["pricing_sensitivity"] = _mock_pricing_sensitivity(
        cohort, budgets, by_candidate, must_include, exclude, include_result_snapshots,
    )
    return {
        "cohort": {
            "candidate_count": len(cohort),
            "partial_count": sum(c["completion_status"] == "partial" for c in cohort),
            "unresolved_complaint_count": len({cid for c in cohort for cid in c["unresolved_complaint_ids"]}),
            "remaining_area_known_count": sum(_positive_number(c["unresolved_repair_area_m2"]) for c in cohort),
            "verified_work_scope_count": sum(_verified_work(c, evidence.get(c["id"])) is not None for c in cohort),
            "status_unknown_candidate_count": len(built["candidates"]) - len(cohort),
            "prediction_date": prediction_date,
            "risk_method": built["risk_assessment"]["metadata"]["method"],
        },
        "objective": {
            "kind": "risk_priority",
            "unit": "relative_risk_points",
            "description": "시설별 상대 위험 우선순위 합계 최대화. 예상 절감액이나 사고 확률로 해석하지 않는다.",
            "monetary_benefit_claimed": False,
        },
        "constraints": {"must_include": sorted(set(must_include or [])), "exclude": sorted(set(exclude or []))},
        "scenarios": scenarios,
    }


def _positive_number(value: Any) -> bool:
    return type(value) in (int, float) and isfinite(value) and value > 0


def run_phase43_cost_scenarios(
    *,
    clusters: list[dict[str, Any]],
    complaints: list[dict[str, Any]],
    area_reference: dict[str, Any],
    prediction_date: str,
    budgets_won: list[int] | None = None,
    comparison_rate_won_per_m2: int = 55_000,
    flat_repair_cost_won: int = 6_600,
    selection_objective: str = "risk_priority",
    recurrence_reduction_rate: float = 0.1,
    recurrence_cost_per_repair_won: int = 6_600,
    must_include: list[str] | None = None,
    exclude: list[str] | None = None,
    model_path: str | None = None,
    config_path: str | None = None,
    include_result_snapshots: bool = False,
) -> dict[str, Any]:
    """Compare recorded-area, area-proxy and flat repair inputs on one snapshot."""
    by_complaint = {row["complaint_id"]: row for row in complaints}
    if len(by_complaint) != len(complaints):
        raise ValidationError("최신 스냅샷에 중복 민원 ID가 있다", "complaints")
    fields = {"complaint_statuses": "status", "complaint_repair_areas_m2": "repair_area_m2",
              "complaint_received_dates": "received_at"}
    scope_args = {
        target: {cid: row.get(field) for cid, row in by_complaint.items()} for target, field in fields.items()
    }
    source = area_reference["reference_id"]
    cutoff = area_reference["completion_cutoff_inclusive"]
    reference_metadata = {
        "reference_id": source,
        "sample_count": area_reference.get("common_sample", {}).get("sample_count"),
        "completion_cutoff_inclusive": cutoff,
        "public_catalog_registered_on": area_reference.get("public_catalog_registered_on"),
        "public_catalog_modified_on": area_reference.get("public_catalog_modified_on"),
        "unit_basis": area_reference.get("unit_basis"),
        "retrospective_scenario_only": True,
        "usage": "기준일 스냅샷에 적용한 사후 비교용 가정",
    }
    rate = {"repave_cost_per_m2_won": comparison_rate_won_per_m2}
    catalog_rate = {**rate, "repave_rate_basis": "estimated", "unit_cost_source_ids": ["COST-02"]}
    specs = {
        "unknown": ("UNKNOWN", {}, "단가와 보수 작업 범위 미확인"),
        "legacy_measured_area": ("ESTIMATED", catalog_rate, "기록된 전체 미처리 면적에만 비교 단가 적용"),
    }
    for quantile in ("p25", "p50", "p90"):
        specs[f"completed_record_area_{quantile}"] = (
            "ESTIMATED",
            {
                **catalog_rate,
                "area_proxy_source_ids": [source],
                "area_proxy_reference": reference_metadata,
                "area_proxy_m2_per_completed_record": area_reference["proxy_area_m2_per_completed_record"][quantile],
                "area_proxy_completion_cutoff": cutoff,
            },
            "완료 기록 면적 대푯값을 시설당 1건으로 적용. 누락된 전체 면적은 알려진 미처리 면적 소계 이상으로 가정.",
        )
    specs["flat_repair_assumption"] = (
        "INPUT",
        {**rate, "per_repair_cost_won": flat_repair_cost_won},
        "담당자 입력 시나리오. 전체 미처리 면적에 단가 적용, 미확인 면적은 시설당 보수 작업 1회 가정.",
    )
    objective_assumptions = None
    if selection_objective == "monetary_benefit":
        objective_assumptions = {
            "recurrence_reduction_rate": recurrence_reduction_rate,
            "recurrence_cost_per_repair_won": recurrence_cost_per_repair_won,
        }
    scenarios = {}
    cohort_summary = None
    for key, (basis, settings, description) in specs.items():
        built = build_candidates(
            clusters=clusters, model_path=model_path, config_path=config_path, prediction_date=prediction_date,
            **scope_args, **settings,
        )
        cohort = [c for c in built["candidates"] if c["unresolved_complaint_ids"]]
        if cohort_summary is None:
            cohort_summary = {
                "candidate_count": len(cohort),
                "completed_candidate_count": len(built["completed_candidates"]),
                "status_unknown_candidate_count": len(built["candidates"]) - len(cohort),
                "partial_count": sum(c["completion_status"] == "partial" for c in cohort),
                "unresolved_complaint_count": len({cid for c in cohort for cid in c["unresolved_complaint_ids"]}),
                "remaining_area_known_count": sum(_positive_number(c["unresolved_repair_area_m2"]) for c in cohort),
                "high_risk_facilities": sum(c["risk_level"] in ("high", "critical") for c in cohort),
                "prediction_date": prediction_date,
                "risk_method": built["risk_assessment"]["metadata"]["method"],
            }
        by_candidate = {row["id"]: row for row in cohort}
        assessed = [
            {**c, "cost_applicability_reason": c["cost_estimation_method"] or "missing_rate_or_scope"}
            for c in cohort
        ]
        applicable = _applicability(assessed)
        amounts = [c["total_project_cost_won"] for c in assessed if c["total_project_cost_won"] is not None]
        applicable.update(
            cost_basis_counts=dict(sorted(Counter(c["cost_basis"] for c in assessed).items())),
            cost_known_total_won=sum(amounts) if amounts else None,
            cost_known_min_won=min(amounts) if amounts else None,
            cost_known_max_won=max(amounts) if amounts else None,
        )
        scenarios[key] = {
            "basis": basis,
            "simulation": key != "unknown",
            "description": description,
            "assumptions": settings,
            "applicability": applicable,
            "budgets": [
                _compare_budget(
                    assessed, budget, by_candidate, must_include, exclude, include_result_snapshots,
                    selection_objective=selection_objective, objective_assumptions=objective_assumptions,
                    include_inactive_plans=True,
                ) for budget in (_PHASE43_BUDGETS if budgets_won is None else budgets_won)
            ],
        }
    return {
        "cohort": cohort_summary,
        "objective": {
            "kind": selection_objective,
            "unit": "relative_risk_points" if objective_assumptions is None else "scenario_npv_won",
            "monetary_benefit_claimed": False,
            "scenario_assumptions": objective_assumptions,
        },
        "area_reference": reference_metadata,
        "constraints": {"must_include": sorted(set(must_include or [])), "exclude": sorted(set(exclude or []))},
        "scenarios": scenarios,
    }


def _source_ids(value: Any) -> bool:
    return isinstance(value, list) and bool(value) and all(isinstance(item, str) and item.strip() for item in value)


def _same_scope(candidate: dict, record: dict) -> bool:
    ids = record.get("complaint_ids")
    return isinstance(ids, list) and all(isinstance(cid, str) for cid in ids) and (
        sorted(set(ids)) == candidate["unresolved_complaint_ids"]
    )


def _verified_work(candidate: dict, work: dict | None) -> dict | None:
    if (not work or not _same_scope(candidate, work) or not _source_ids(work.get("source_ids"))
            or not isinstance(work.get("method"), str) or not work["method"].strip()):
        return None
    if _positive_number(work.get("repair_area_m2")):
        return work
    low, high = work.get("repair_area_min_m2"), work.get("repair_area_max_m2")
    return work if _positive_number(low) and _positive_number(high) and low <= high else None


def _validate_input_cost(value: dict | None) -> None:
    if value is None:
        return
    if (not isinstance(value.get("method"), str) or not value["method"].strip()
            or value.get("unit") not in ("per_repair", "per_m2")
            or type(value.get("unit_cost_won")) is not int or value["unit_cost_won"] <= 0
            or not _source_ids(value.get("source_ids"))):
        raise ValidationError("담당자 단가의 공법·단위·금액·출처가 필요하다", "input_cost")
    low, high = value.get("min_area_m2"), value.get("max_area_m2")
    if value["unit"] == "per_repair" or low is not None or high is not None:
        if not _positive_number(low) or not _positive_number(high) or low > high:
            raise ValidationError("단가 적용 면적의 양수 하한·상한이 필요하다", "input_cost")


def _assess_cost(
    key: str, candidate: dict, work: dict | None, record: dict | None, input_cost: dict | None,
    mock_cost_per_repair_won: int,
) -> dict:
    amount, source_ids, reason = _price(key, candidate, work, record, input_cost, mock_cost_per_repair_won)
    basis = _SCENARIOS[key][0].lower() if amount is not None else "unknown"
    return {
        **candidate,
        "total_project_cost_won": amount,
        "weighted_benefit_won": None,
        "cost_basis": basis,
        "treatment_name": ("시연 가상 패칭" if key == "mock" else
                           "확인된 작업 범위" if _verified_work(candidate, work) else "공법 미확인"),
        "source_ids": source_ids,
        "warnings": ["시나리오 비용이며 현재 근거를 검토해야 한다"] if basis != "actual" else [],
        "cost_applicability_reason": reason,
    }


def _price(
    key: str, candidate: dict, work: dict | None, record: dict | None, input_cost: dict | None,
    mock_cost_per_repair_won: int,
) -> tuple[int | None, list[str], str]:
    if key == "mock":
        return mock_cost_per_repair_won, ["MOCK-ONE-REPAIR"], "simulated_work"
    if key == "actual":
        if record is None:
            return None, [], "current_target_record_missing"
        amount = record.get("remaining_cost_won")
        if (record.get("record_kind") not in ("confirmed_quote", "approved_plan", "payment_ledger")
                or not _same_scope(candidate, record) or not _source_ids(record.get("source_ids"))
                or type(amount) is not int or amount < 0):
            return None, [], "current_target_record_inapplicable"
        return amount, record["source_ids"], f"confirmed_remaining_cost_{record['record_kind']}"

    work = _verified_work(candidate, work)
    if work is None:
        return None, [], "verified_work_scope_missing"
    area = work.get("repair_area_m2")
    if key == "input":
        if input_cost is None:
            return None, [], "input_rate_missing"
        if input_cost["unit"] == "per_m2" and not _positive_number(area):
            return None, [], "measured_area_missing"
        low, high = (area, area) if _positive_number(area) else (
            work["repair_area_min_m2"], work["repair_area_max_m2"]
        )
        if work["method"] != input_cost["method"] or (
            input_cost.get("min_area_m2") is not None
            and not input_cost["min_area_m2"] <= low <= high <= input_cost["max_area_m2"]
        ):
            return None, [], "input_rate_outside_work_scope"
        amount = input_cost["unit_cost_won"]
        if input_cost["unit"] == "per_m2":
            amount = round(amount * area)
        return amount, sorted(set(input_cost["source_ids"] + work["source_ids"])), "verified_input_rate"

    if not _positive_number(area):
        return None, [], "measured_area_missing"
    thickness = work.get("thickness_cm")
    if (work["method"] != "lc401_small_asphalt_placement" or work.get("uses_paver") is not False
            or type(work.get("layer_count")) is not int or work["layer_count"] != 1
            or work.get("course") not in ("surface", "intermediate")
            or not _positive_number(thickness) or thickness > 7.5):
        return None, [], "official_profile_outside_work_scope"
    rest = work.get("remaining_components_cost_won")
    component_sources = work.get("remaining_components_source_ids")
    if (work.get("remaining_components_complete") is not True or type(rest) is not int or rest < 0
            or not _source_ids(component_sources)):
        return None, [], "official_full_cost_components_missing"
    sources = sorted(set([_OFFICIAL_SOURCE] + work["source_ids"] + component_sources))
    return round(_OFFICIAL_RATE * area) + rest, sources, "official_rate_with_documented_components"


def _assumptions(key: str, input_cost: dict | None, mock_amount: int) -> dict:
    if key == "official_estimated":
        return {
            "source_id": _OFFICIAL_SOURCE,
            "source_url": _OFFICIAL_URL,
            "listed_component_rate_won_per_m2": _OFFICIAL_RATE,
            "source_location": "2026년 상반기 건설공사 표준시장단가, 토목-75, LC401.00750",
            "scope": "피니셔 미사용 아스팔트 표층·중간층 1층, 두께 7.5 cm 이하",
            "scope_exclusions": "재료·장비 운반·절삭·현장 출동 등 별도 항목 필요",
        }
    if key == "input":
        return {"rate_supplied": input_cost is not None, **(input_cost or {})}
    if key == "mock":
        return {"work": "시설마다 가상 패칭 보수 1회", "cost_per_repair_won": mock_amount, "source_id": "MOCK-ONE-REPAIR"}
    return {"required": "동일 미처리 민원 범위의 현재 견적·승인 계획·지급 원장과 추가 집행 필요 금액"}


def _applicability(candidates: list[dict]) -> dict:
    amounts = [c["total_project_cost_won"] for c in candidates]
    return {
        "cost_known_count": sum(amount is not None for amount in amounts),
        "cost_unknown_count": sum(amount is None for amount in amounts),
        "cost_zero_count": amounts.count(0),
        "cost_positive_count": sum(amount is not None and amount > 0 for amount in amounts),
        "reason_counts": dict(sorted(Counter(c["cost_applicability_reason"] for c in candidates).items())),
        "source_ids": sorted({source for c in candidates for source in c["source_ids"]}),
    }


def _mock_pricing_sensitivity(
    cohort: list[dict], budgets: list[int], by_candidate: dict, must_include: list[str] | None,
    exclude: list[str] | None, include_result_snapshots: bool,
) -> dict[str, Any]:
    cases = {}
    for amount in (50_000, 100_000, 200_000, None):
        if amount is None:
            name = "heterogeneous_by_unresolved_count"
            policy = {"unresolved_1": 50_000, "unresolved_2": 100_000, "unresolved_at_least_3": 200_000}
        else:
            name = f"uniform_{amount}"
            policy = {"all": amount}
        assessed = []
        for candidate in cohort:
            count = len(candidate["unresolved_complaint_ids"])
            simulated_amount = amount if amount is not None else (50_000, 100_000, 200_000)[min(count, 3) - 1]
            assessed.append(_assess_cost("mock", candidate, None, None, None, simulated_amount))
        cases[name] = {
            "simulation": True,
            "assumptions": {
                "cost_per_facility_won": policy,
                "note": "민원 수 구간은 가상 가격을 배정하는 기준이며 실제 공법·면적·단가 근거가 아니다.",
            },
            "budgets": [_compare_budget(assessed, budget, by_candidate, must_include, exclude,
                                        include_result_snapshots) for budget in budgets],
        }
    return cases


def _compare_budget(
    candidates: list[dict], budget: int, by_candidate: dict, must_include: list[str] | None,
    exclude: list[str] | None,
    include_result_snapshots: bool = False,
    *,
    selection_objective: str = "risk_priority",
    objective_assumptions: dict | None = None,
    include_inactive_plans: bool = False,
) -> dict:
    result = optimize_budget(
        candidates=candidates, budget_won=budget, selection_objective=selection_objective,
        must_include=must_include, exclude=exclude, assumptions=objective_assumptions,
    )
    comparison = result.get("baseline_comparison")
    blocked = [row for row in result["held"] if row["reason"] != "not_selected"]
    plans = {}
    high_ids = {cid for cid, c in by_candidate.items() if c["risk_level"] in ("high", "critical")}
    if comparison:
        branches = {"cityflow": comparison["cityflow"], **comparison["baselines"]}
        for method, plan in branches.items():
            complaints = plan["complaint_summary"]
            served = len(high_ids.intersection(plan["selected_ids"]))
            plans[method] = {
                "selected_ids": plan["selected_ids"],
                "selected_facilities": complaints["selected_facility_count"],
                "selected_unresolved_complaints": complaints["selected_unresolved_complaint_count"],
                "selected_high_risk_facilities": served,
                "high_risk_facilities_in_cohort": len(high_ids),
                "high_risk_coverage": round(served / len(high_ids), 6) if high_ids else None,
                "spent_won": plan["total_cost_won"],
                "remaining_won": budget - plan["total_cost_won"],
                "budget_utilization": round(plan["total_cost_won"] / budget, 6),
                "selected_risk_priority_points": round(sum(
                    round(by_candidate[cid]["risk_score"] * 1_000_000) for cid in set(plan["selected_ids"])
                    if by_candidate[cid]["risk_score"] is not None
                ) / 1_000_000, 6),
                "monetary_benefit_won": plan["total_benefit_won"] if objective_assumptions is not None else None,
                "benefit_known_count": plan["benefit_known_count"],
                "benefit_unknown_count": plan["benefit_unknown_count"],
                "warnings": [warning for warning in plan["warnings"] if warning != plan["benefit_incomplete_reason"]],
            }
    elif include_inactive_plans:
        plans = {
            method: {
                "selected_ids": [], "selected_facilities": 0, "selected_unresolved_complaints": 0,
                "selected_high_risk_facilities": 0, "high_risk_facilities_in_cohort": len(high_ids),
                "high_risk_coverage": 0.0 if high_ids else None,
                "spent_won": 0, "remaining_won": budget, "budget_utilization": 0.0,
                "selected_risk_priority_points": 0.0, "monetary_benefit_won": None,
                "benefit_known_count": 0, "benefit_unknown_count": 0, "warnings": result["warnings"],
            }
            for method in _COMPARISON_METHODS
        }
    return {
        "budget_won": budget,
        "status": result["status"],
        "eligible_candidate_count": len(candidates) - len({row["candidate_id"] for row in blocked}),
        "plans": plans,
        "ineligible_reason_counts": dict(sorted(Counter(
            row["reason"] for row in blocked
        ).items())),
        "unresolved_must_include": result.get("unresolved_must_include", []),
        "solver_time_ms": result["solver"]["time_ms"],
        **({"result_snapshot": result} if include_result_snapshots else {}),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Phase 2.1 BE2 cost applicability and comparison")
    parser.add_argument("--integration-package", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--budget-won", type=int, action="append")
    parser.add_argument("--evidence", type=Path, help="JSON work_evidence, current_cost_records, input_cost")
    parser.add_argument("--mock-cost-per-repair-won", type=int, default=120_000)
    args = parser.parse_args()
    package = args.integration_package

    def read(path: Path) -> Any:
        return json.loads(path.read_text(encoding="utf-8"))

    manifest = read(package / "manifest.json")
    data = read(args.evidence) if args.evidence else {}
    result = run_cost_scenarios(
        clusters=read(package / "data/clusters.json"),
        complaints=read(package / "data/be2_complaints.json"),
        prediction_date=manifest["data"]["snapshot_through"],
        model_path=str(package / manifest["model"]["path"]),
        budgets_won=args.budget_won,
        mock_cost_per_repair_won=args.mock_cost_per_repair_won,
        **data,
    )
    result["cohort"]["be2_revision"] = manifest["data"].get("be2_revision")
    output = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(output, encoding="utf-8")
    else:
        print(output, end="")


if __name__ == "__main__":
    main()
