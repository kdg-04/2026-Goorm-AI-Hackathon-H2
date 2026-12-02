"""
기존 방식 비교 엔진.

CityFlow 최적화 결과를 세 가지 비교 기준선과 비교한다.
모든 기준선은 동일한 후보 목록, 예산, 비용, 필수 안전조치, 집행 제약을 사용한다.
"""

from __future__ import annotations

from typing import Any

from ml.engine.candidates import (
    _apply_recurrence_benefit_scenario,
    _complaint_hold_reason,
    _complaint_summary,
    _receipt_datetime,
)
from ml.engine.types import (
    BASELINE_COUNT_ORDER,
    BASELINE_RECEIPT_ORDER,
    BASELINE_RISK_ORDER,
    DEFAULT_BASELINES,
    STATUS_FEASIBLE,
    STATUS_OPTIMAL,
)


def compare_baselines(
    *,
    optimize_result: dict[str, Any],
    candidates: list[dict[str, Any]],
    baselines: list[str] | None = None,
) -> dict[str, Any]:
    """
    CityFlow 최적화 결과를 기존 방식과 비교한다.

    Parameters
    ----------
    optimize_result : dict
        optimize_budget()의 반환값.

    candidates : list[dict]
        전체 후보 목록 (optimize_budget에 전달한 것과 동일).
        필수 필드:
        - id: str
        - total_project_cost_won: int | None
        - weighted_benefit_won: int | None
        선택 필드 (기준선별):
        - earliest_unresolved_receipt_date: str | None (최근 상태를 적용한 후보의 접수 순서)
        - earliest_receipt_date: str | None (상태 정보가 없는 기존 후보의 접수 순서)
        - record_count: int (발생 건수 순서에 필요)
        - risk_score: float (위험도 순서에 필요)

    baselines : list[str] | None
        비교할 기준선 목록. None이면 기본 3개.
        유효값: "receipt_order", "count_order", "risk_order"

    Returns
    -------
    dict
        실행 가능하지 않은 최적화 상태에서는 같은 상태와 빈 비교 결과를 반환한다.
        상태 필드가 없는 이전 스냅샷은 기존 방식으로 비교한다.

        {
            "cityflow": {
                "selected_ids": [str],
                "total_cost_won": int,
                "total_benefit_won": int,
                "count": int,
            },
            "baselines": {
                "<name>": {
                    "selected_ids": [str],
                    "total_cost_won": int,
                    "total_benefit_won": int,
                    "count": int,
                    "sort_criterion": str,
                    "overlap_with_cityflow": int,
                    "warnings": [str],
                },
                ...
            },
            "comparison_note": str,
        }
    """
    status = optimize_result.get("status")
    if status is not None and status not in (STATUS_OPTIMAL, STATUS_FEASIBLE):
        return {
            "status": status,
            "cityflow": {},
            "baselines": {},
            "comparison_note": "실행 가능한 계획이 없어 같은 제약으로 기준선을 비교할 수 없습니다.",
        }
    assumptions_used = optimize_result.get("assumptions_used") or {}
    if assumptions_used.get("recurrence_frequency_basis") == "observed_count_annualized_scenario":
        candidates = [
            _apply_recurrence_benefit_scenario(
                candidate,
                recurrence_cost_per_repair_won=assumptions_used["recurrence_cost_per_repair_won"],
                recurrence_reduction_rate=assumptions_used["recurrence_reduction_rate"],
                analysis_years=assumptions_used["analysis_years"],
                discount_rate=assumptions_used["discount_rate"],
            )
            for candidate in candidates
        ]
    return _compare_baselines(optimize_result=optimize_result, candidates=candidates, baselines=baselines)


def _compare_baselines(
    *,
    optimize_result: dict[str, Any],
    candidates: list[dict[str, Any]],
    baselines: list[str] | None,
    eligible: list[dict] | None = None,
    duplicate_groups: dict[str, str] | None = None,
) -> dict[str, Any]:
    from ml.engine.optimize import _duplicate_groups, _risk_priority_units

    bl_list = baselines or DEFAULT_BASELINES
    risk_objective = optimize_result.get("selection_objective") == "risk_priority"

    budget_won = optimize_result["budget"]["input_won"]
    must_ids = {
        s["candidate_id"]
        for s in optimize_result.get("selected", [])
        if s.get("must_include")
    }
    if duplicate_groups is None:
        duplicate_groups = _duplicate_groups(candidates)
    if eligible is None:
        blocked = {
            h["candidate_id"] for h in optimize_result.get("held", [])
            if h.get("reason") in ("excluded", "duplicate_possible")
        }
        unknown_benefit = {
            h["candidate_id"] for h in optimize_result.get("held", [])
            if h.get("reason") == "benefit_unknown"
        }
        eligible = [
            c for c in candidates if c["id"] not in blocked
            and _complaint_hold_reason(c) is None
            and type(c.get("total_project_cost_won")) is int and c["total_project_cost_won"] > 0
            and (c["id"] not in unknown_benefit or c.get("weighted_benefit_won") is not None)
            and (not risk_objective or _risk_priority_units(c) is not None)
        ]

    cf_selected = optimize_result.get("selected", [])
    cf_ids = [s["candidate_id"] for s in cf_selected]
    cf_cost = optimize_result["budget"]["spent_won"]
    cf_benefit = _benefit_summary(cf_selected, "benefit_won", absent_as_null=risk_objective)
    candidates_by_id = {c["id"]: c for c in candidates}
    cf_complaints = optimize_result.get("complaint_summary")
    if cf_complaints is None:
        cf_complaints = _complaint_summary([
            {**candidates_by_id.get(row["candidate_id"], {}), **row} for row in cf_selected
        ])

    result_baselines = {}
    for bl_name in bl_list:
        selected = _greedy_select(
            eligible=eligible,
            budget_won=budget_won,
            must_ids=must_ids,
            sort_key=_sort_key_for(bl_name),
            duplicate_groups=duplicate_groups,
        )
        sel_ids = [c["id"] for c in selected]
        total_cost = sum(c["total_project_cost_won"] for c in selected)

        benefit = _benefit_summary(selected, "weighted_benefit_won", absent_as_null=risk_objective)

        overlap = len(set(sel_ids) & set(cf_ids))
        bl_warnings = _baseline_warnings(eligible, bl_name)
        if benefit["benefit_incomplete_reason"] is not None:
            bl_warnings.append(benefit["benefit_incomplete_reason"])

        result_baselines[bl_name] = {
            "selected_ids": sel_ids,
            "total_cost_won": total_cost,
            **benefit,
            "complaint_summary": _complaint_summary(selected),
            "count": len(selected),
            "sort_criterion": _criterion_label(bl_name),
            "overlap_with_cityflow": overlap,
            "warnings": bl_warnings,
        }
        if risk_objective:
            result_baselines[bl_name]["selected_risk_priority_points"] = (
                sum(_risk_priority_units(c) for c in selected) / 1_000_000
            )

    cf_reason = cf_benefit["benefit_incomplete_reason"]

    comparison = {
        "cityflow": {
            "selected_ids": cf_ids,
            "total_cost_won": cf_cost,
            **cf_benefit,
            "complaint_summary": cf_complaints,
            "count": len(cf_ids),
            "warnings": [cf_reason] if cf_reason is not None else [],
        },
        "baselines": result_baselines,
        "comparison_note": (
            "가정된 비교 기준선이다. "
            "실제 공공기관의 기존 처리 방식이라고 단정하지 않는다."
        ),
    }
    if risk_objective:
        comparison["selection_objective"] = "risk_priority"
        comparison["selection_objective_unit"] = "relative_risk_points"
        comparison["cityflow"]["selected_risk_priority_points"] = round(
            sum(row["risk_priority_points"] for row in cf_selected), 6,
        )
    return comparison


def _benefit_summary(
    selected: list[dict[str, Any]], benefit_key: str, *, absent_as_null: bool = False,
) -> dict[str, Any]:
    benefits = []
    for row in selected:
        value = row.get(benefit_key)
        if type(value) is int and value >= 0:
            benefits.append(value)
    unknown = len(selected) - len(benefits)
    total = None if absent_as_null and unknown and not benefits else sum(benefits)
    reason = None
    if total is None:
        reason = f"선택 {unknown}건의 금전 편익 미확인"
    elif unknown:
        reason = f"{unknown}건의 편익 미확인. 합계 {total:,}원은 확인된 {len(benefits)}건의 합계"
    return {
        "total_benefit_won": total,
        "benefit_known_count": len(benefits),
        "benefit_unknown_count": unknown,
        "benefit_complete": unknown == 0,
        "benefit_incomplete_reason": reason,
    }


def _greedy_select(
    *,
    eligible: list[dict],
    budget_won: int,
    must_ids: set[str],
    sort_key,
    duplicate_groups: dict[str, str],
    skip_on_budget_exceed: bool = True,
) -> list[dict]:
    """
    필수 항목 먼저 포함, 나머지를 기준선 순서로 탐욕 선택.

    skip_on_budget_exceed=True (기본): 예산 초과 후보를 건너뛰고 다음 후보를 시도한다.
    skip_on_budget_exceed=False: 예산 초과 후보를 만나면 즉시 중단한다.
    """
    from ml.engine.optimize import _candidate_key

    required = {}
    for c in sorted(eligible, key=lambda c: (c["total_project_cost_won"], _candidate_key(c))):
        if c["id"] in must_ids:
            required.setdefault(c["id"], c)
    selected = [required[cid] for cid in sorted(required)]
    spent = sum(c["total_project_cost_won"] for c in selected)
    seen_ids = set(required)
    seen_groups = {duplicate_groups[cid] for cid in seen_ids if cid in duplicate_groups}

    for c in sorted(eligible, key=lambda item: (sort_key(item), _candidate_key(item))):
        cid = c["id"]
        group = duplicate_groups.get(cid)
        if cid in seen_ids or group in seen_groups:
            continue
        cost = c["total_project_cost_won"]
        if spent + cost <= budget_won:
            selected.append(c)
            spent += cost
            seen_ids.add(cid)
            if group is not None:
                seen_groups.add(group)
        elif not skip_on_budget_exceed:
            break

    return selected


def _receipt_date(candidate: dict) -> str | None:
    if candidate.get("complaint_scope_applied", "earliest_unresolved_receipt_date" in candidate):
        unresolved = _receipt_datetime(candidate.get("earliest_unresolved_receipt_date"))
        return unresolved.isoformat() if unresolved is not None else None
    value = candidate.get("earliest_receipt_date")
    parsed = _receipt_datetime(value)
    if parsed is not None:
        return parsed.isoformat()
    return (value.strip() or None) if isinstance(value, str) else None


def _receipt_sort_key(candidate: dict) -> tuple[bool, str, str]:
    received = _receipt_date(candidate)
    return received is None, received or "", candidate["id"]


def _sort_key_for(baseline: str):
    """각 기준선의 정렬 키를 반환한다."""
    if baseline == BASELINE_RECEIPT_ORDER:
        return _receipt_sort_key
    elif baseline == BASELINE_COUNT_ORDER:
        return lambda c: (
            -(c.get("record_count") if c.get("record_count") is not None else 0),
            c["id"],
        )
    elif baseline == BASELINE_RISK_ORDER:
        return lambda c: (
            -(c.get("risk_score") if c.get("risk_score") is not None else 0),
            c["id"],
        )
    else:
        return lambda c: c["id"]


def _criterion_label(baseline: str) -> str:
    labels = {
        BASELINE_RECEIPT_ORDER: "가장 오래된 미처리 민원 접수일(기존 후보는 군집 접수일) → ID 순",
        BASELINE_COUNT_ORDER: "발생 건수 내림차순 → ID 순",
        BASELINE_RISK_ORDER: "위험도 점수 내림차순 → ID 순",
    }
    return labels.get(baseline, baseline)


def _baseline_warnings(eligible: list[dict], baseline: str) -> list[str]:
    warnings = []
    if baseline == BASELINE_RECEIPT_ORDER:
        missing = sum(
            1 for c in eligible if _receipt_date(c) is None
        )
        if missing > 0:
            warnings.append(
                f"{missing}건의 접수일 미확인 — 정렬 최하위 배치, 임의 접수일 미생성"
            )
        incomplete = sum(
            (c.get("unresolved_receipt_date_missing_count") or 0)
            for c in eligible if _receipt_date(c) is not None
        )
        if incomplete:
            warnings.append(f"미처리 민원 {incomplete}건의 접수일 미확인. 확인된 접수일로 순서를 산정")
    return warnings
