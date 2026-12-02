"""
잔여 예산 최적화 엔진 (0-1 배낭 문제).

OR-Tools CP-SAT로 가중 편익 최대화, 예산 제약을 풀고
동점 시 비용 최소화 → ID 사전순으로 결정론적 결과를 보장한다.
"""

from __future__ import annotations

import math
import time
from collections import defaultdict
from typing import Any

from ml.engine.candidates import _apply_recurrence_benefit_scenario, _complaint_hold_reason, _complaint_summary
from ml.engine.compare import _benefit_summary, _compare_baselines
from ml.engine.config import get_default, resolve_weights
from ml.engine.cost import _validate_recurrence_reduction_rate
from ml.engine.types import (
    EngineError,
    HOLD_BENEFIT_UNKNOWN,
    HOLD_COST_INVALID,
    HOLD_EXCLUDED,
    HOLD_INPUT_NEEDED,
    METHOD_RULE,
    SECTOR_ROAD,
    SECTOR_SAFETY,
    STATUS_FEASIBLE,
    STATUS_INFEASIBLE,
    STATUS_NO_CANDIDATES,
    STATUS_OPTIMAL,
    STATUS_UNKNOWN,
    ValidationError,
    validate_budget,
)


def optimize_budget(
    *,
    candidates: list[dict[str, Any]],
    budget_won: int,
    weights: dict[str, float] | None = None,
    must_include: list[str] | None = None,
    exclude: list[str] | None = None,
    overrides: dict[str, Any] | None = None,
    assumptions: dict[str, Any] | None = None,
    include_baselines: bool = True,
    baselines: list[str] | None = None,
    selection_objective: str | None = None,
) -> dict[str, Any]:
    """
    잔여 예산 최적화를 실행한다.

    Parameters
    ----------
    candidates : list[dict]
        후보 목록. 필수 필드:
        - id: str
        - type: str ("D" 등)
        - name: str
        - total_project_cost_won: int | None (estimate_cost 결과)
        - weighted_benefit_won: int | None (가중 편익, 원)
        - sector: "safety" | "road"
        - risk_score: float (0~1)
        - method: "model" | "rule"
        선택 필드:
        - must_include: bool (기본 False)
        - earliest_receipt_date: str | None
        - record_count: int
        - equity_index: float (0~1)

    budget_won : int
        총 예산 (원, 1 이상 정수).

    weights : dict | None
        생략 시 안전 0.5, 도로 0.5, 형평 0.1.
        명시 입력의 안전·도로 가중치는 필수이며 동시에 0일 수 없다. 형평을 생략하면 0을 적용한다.

    must_include : list[str] | None
        필수 포함 후보 ID 목록.

    exclude : list[str] | None
        제외 후보 ID 목록.

    overrides : dict | None
        비용·효과 재정의. 키: repave_cost_per_m2_won, effect, unit_cost_won 등.

    assumptions : dict | None
        분석 가정. 키: analysis_years, discount_rate, price_base_year 등.
        recurrence_reduction_rate와 recurrence_cost_per_repair_won을 함께 주면
        관측 재발 건수를 연간 반복하는 금전적 비교 시나리오를 계산한다.

    include_baselines : bool
        True면 기존 방식 비교 결과를 반환값에 포함. 기본 True.

    baselines : list[str] | None
        비교할 기준선 목록. None이면 기본 3개.

    selection_objective : str | None
        기본은 금전 편익의 정책 가중 합계(`monetary_benefit`).
        직접 지정하지 않으면 assumptions.selection_objective로 설정할 수 있다.
        `risk_priority`는 점수가 확인된 후보의 상대 위험 우선순위 합계만 최적화한다.
        이 모드의 `weighted_score`는 null이며 금전 편익 미확인 자체로 후보를 보류하지 않는다.

    Returns
    -------
    dict
        OptimizeResult 형식.
    """
    validate_budget(budget_won)
    weights = resolve_weights(weights)
    assumptions = assumptions or {}
    if selection_objective is None:
        selection_objective = assumptions.get("selection_objective", "monetary_benefit")
    if selection_objective not in ("monetary_benefit", "risk_priority"):
        raise ValidationError("선정 목적이 유효하지 않음", "selection_objective")
    risk_objective = selection_objective == "risk_priority"

    must_set = set(must_include or [])
    excl_set = set(exclude or [])

    if must_set & excl_set:
        raise ValidationError(
            "must_include와 exclude에 같은 ID가 있다",
            "must_include",
        )

    if any(not isinstance(c.get("id"), str) or not c["id"].strip()
           or not isinstance(c.get("treatment_id", "T-REPAVE"), str)
           or not c.get("treatment_id", "T-REPAVE").strip() for c in candidates):
        raise ValidationError("후보 ID와 처리안 ID는 유효한 문자열이어야 한다", "candidates")
    candidates = sorted(candidates, key=_candidate_key)
    if len({_candidate_key(c) for c in candidates}) != len(candidates):
        raise ValidationError("후보 ID와 처리안 ID 조합이 중복됨", "candidates")
    duplicate_groups = _duplicate_groups(candidates)
    unknown_groups = {
        c.get("duplicate_group") for c in candidates
        if c.get("duplicate_group") is not None and c.get("duplicate_relation") == "unknown"
    }

    # 가정값 적용
    a_years = assumptions.get(
        "analysis_years", get_default("analysis_years")
    )
    a_discount = assumptions.get(
        "discount_rate", get_default("discount_rate")
    )
    a_base_year = assumptions.get(
        "price_base_year", get_default("price_base_year")
    )
    assumptions_used = {
        "analysis_years": a_years,
        "discount_rate": a_discount,
        "price_base_year": a_base_year,
    }
    if "recurrence_reduction_rate" in assumptions or "recurrence_cost_per_repair_won" in assumptions:
        reduction_rate = assumptions.get("recurrence_reduction_rate")
        recurrence_unit = assumptions.get("recurrence_cost_per_repair_won")
        _validate_recurrence_reduction_rate(reduction_rate)
        if reduction_rate is None or type(recurrence_unit) is not int or recurrence_unit <= 0:
            raise ValidationError("재발 감소율과 건당 재발 비용을 함께 입력해야 한다", "recurrence_cost_per_repair_won")
        if type(a_years) is not int or not 1 <= a_years <= 100:
            raise ValidationError("재발 분석 기간은 1~100년 정수여야 한다", "analysis_years")
        if type(a_discount) not in (int, float) or not math.isfinite(a_discount) or not 0 <= a_discount <= 1:
            raise ValidationError("재발 분석 할인율은 0~1이어야 한다", "discount_rate")
        assumptions_used.update(
            recurrence_cost_per_repair_won=recurrence_unit,
            recurrence_reduction_rate=reduction_rate,
            recurrence_frequency_basis="observed_count_annualized_scenario",
        )
        candidates = [
            _apply_recurrence_benefit_scenario(
                c, recurrence_cost_per_repair_won=recurrence_unit, recurrence_reduction_rate=reduction_rate,
                analysis_years=a_years, discount_rate=a_discount,
            )
            for c in candidates
        ]

    # 후보 분류: 유효 / 보류
    eligible: list[dict] = []
    held: list[dict] = []

    for c in candidates:
        cid = c["id"]

        if cid in excl_set:
            held.append({"candidate_id": cid, "reason": HOLD_EXCLUDED, "detail": "제외 지정"})
            continue

        complaint_hold = _complaint_hold_reason(c)
        if complaint_hold is not None:
            held.append({
                "candidate_id": cid,
                "reason": complaint_hold,
                "detail": {
                    "repair_completed": "모든 민원 처리 완료, 추가 보수 대상 없음",
                    "complaint_status_unknown": "확인된 미처리 민원이 없음",
                }[complaint_hold],
            })
            continue

        if duplicate_groups.get(cid) in unknown_groups and cid not in must_set:
            held.append({"candidate_id": cid, "reason": "duplicate_possible", "detail": "중복 가능 그룹"})
            continue

        cost = c.get("total_project_cost_won")
        if type(cost) is not int or cost <= 0:
            held.append({
                "candidate_id": cid,
                "reason": HOLD_INPUT_NEEDED if cost is None else HOLD_COST_INVALID,
                "detail": "비용 미입력" if cost is None else f"비용 {cost}원 (0 이하)",
            })
            continue

        benefit = c.get("weighted_benefit_won")
        if benefit is None and not risk_objective:
            held.append({
                "candidate_id": cid,
                "reason": HOLD_BENEFIT_UNKNOWN,
                "detail": "편익 미확인, 비용은 확인됨",
            })
            continue

        if benefit is not None and (type(benefit) is not int or benefit < 0):
            raise ValidationError("가중 편익은 0 이상 정수 또는 null이어야 한다", "candidates")
        if risk_objective and _risk_priority_units(c) is None:
            held.append({"candidate_id": cid, "reason": "risk_priority_unknown", "detail": "상대 위험 우선순위 미확인"})
            continue
        sector = c.get("sector", SECTOR_ROAD)
        equity = c.get("equity_index")
        if sector not in (SECTOR_ROAD, SECTOR_SAFETY) or (
            equity is not None and (not isinstance(equity, (int, float)) or not math.isfinite(equity) or not 0 <= equity <= 1)
        ):
            raise ValidationError("후보 분야 또는 형평 지수가 유효하지 않음", "candidates")
        eligible.append(c)

    # 필수 후보 미해결 → status unknown
    unresolved_must = []
    for cid in sorted(must_set):
        in_eligible = any(c["id"] == cid for c in eligible)
        if in_eligible:
            continue
        held_item = next((h for h in held if h["candidate_id"] == cid), None)
        if held_item:
            unresolved_must.append({
                "candidate_id": cid,
                "reason": held_item["reason"],
            })
        else:
            unresolved_must.append({
                "candidate_id": cid,
                "reason": "후보 목록에 없음",
            })

    if unresolved_must:
        return _build_result(
            status=STATUS_UNKNOWN,
            selected=[],
            held=held,
            budget_won=budget_won,
            weights=weights,
            assumptions_used=assumptions_used,
            warnings=[
                f"필수 포함 후보 {u['candidate_id']}: {u['reason']}으로 최적화를 수행할 수 없다"
                for u in unresolved_must
            ],
            unresolved_must_include=unresolved_must,
            selection_objective=selection_objective,
        )

    if not eligible:
        return _build_result(
            status=STATUS_NO_CANDIDATES,
            selected=[],
            held=held,
            budget_won=budget_won,
            weights=weights,
            assumptions_used=assumptions_used,
            selection_objective=selection_objective,
        )

    # 필수 비용 확인
    must_cost = sum(
        min(c["total_project_cost_won"] for c in eligible if c["id"] == cid)
        for cid in must_set
    )
    if must_cost > budget_won:
        return _build_result(
            status=STATUS_INFEASIBLE,
            selected=[],
            held=held,
            budget_won=budget_won,
            weights=weights,
            assumptions_used=assumptions_used,
            warnings=[
                f"필수 포함 후보 비용 합계 {must_cost:,}원이 예산 {budget_won:,}원을 초과"
            ],
            selection_objective=selection_objective,
        )

    # CP-SAT 풀이
    selected, solver_info = _solve_knapsack(
        eligible=eligible,
        budget_won=budget_won,
        must_set=must_set,
        weights=weights,
        duplicate_groups=duplicate_groups,
        risk_objective=risk_objective,
    )

    status = solver_info["status"]
    if sum(s["cost_won"] for s in selected) > budget_won:
        raise EngineError("CP-SAT 결과가 예산을 초과함")

    selected_ids = {s["candidate_id"] for s in selected}
    if status in (STATUS_OPTIMAL, STATUS_FEASIBLE):
        if not must_set <= selected_ids:
            raise EngineError("CP-SAT 결과에 필수 후보가 누락됨")
        held.extend(
            {"candidate_id": cid, "reason": "not_selected",
             "detail": "예산과 필수·중복 제약 내 최적화에서 미선정"}
            for cid in sorted({c["id"] for c in eligible} - selected_ids)
        )

    result = _build_result(
        status=status,
        selected=selected,
        held=held,
        budget_won=budget_won,
        weights=weights,
        assumptions_used=assumptions_used,
        solver=solver_info,
        selection_objective=selection_objective,
        warnings={
            STATUS_INFEASIBLE: ["필수 포함과 중복 제약을 동시에 충족하는 해가 없음"],
            STATUS_UNKNOWN: ["솔버 제한 시간 내 실행 가능한 해를 확인하지 못함"],
        }.get(status),
    )

    if include_baselines and status in (STATUS_OPTIMAL, STATUS_FEASIBLE):
        result["baseline_comparison"] = _compare_baselines(
            optimize_result=result,
            candidates=candidates,
            baselines=baselines,
            eligible=eligible,
            duplicate_groups=duplicate_groups,
        )

    return result


def _risk_priority_units(candidate: dict) -> int | None:
    score = candidate.get("risk_score")
    if type(score) in (int, float) and math.isfinite(score) and 0 <= score <= 1:
        return round(score * 1_000_000)
    return None


def _candidate_key(candidate: dict) -> tuple[str, str]:
    return candidate["id"], candidate.get("treatment_id", "T-REPAVE")


def _duplicate_groups(candidates: list[dict]) -> dict[str, str]:
    active = {
        c.get("duplicate_group") for c in candidates
        if c.get("duplicate_relation") in ("likely_same", "unknown")
    } - {None}
    groups: dict[str, str] = {}
    for candidate in candidates:
        group = candidate.get("duplicate_group")
        if group not in active:
            continue
        cid = candidate["id"]
        if groups.setdefault(cid, group) != group:
            raise ValidationError("한 후보에 서로 다른 중복 그룹이 지정됨", "candidates")
    return groups


def _solve_knapsack(
    *,
    eligible: list[dict],
    budget_won: int,
    must_set: set[str],
    weights: dict[str, float],
    duplicate_groups: dict[str, str],
    risk_objective: bool = False,
) -> tuple[list[dict], dict]:
    """가중 편익 최대화, 비용 최소화, ID 순으로 문제를 푼다."""
    from ortools.sat.python import cp_model

    model = cp_model.CpModel()
    x = [model.new_bool_var(f"x_{i}") for i in range(len(eligible))]
    costs = cp_model.LinearExpr.weighted_sum(x, [c["total_project_cost_won"] for c in eligible])
    model.add(costs <= budget_won)

    by_site = defaultdict(list)
    by_group = defaultdict(list)
    for c, var in zip(eligible, x):
        by_site[c["id"]].append(var)
        group = duplicate_groups.get(c["id"])
        if group is not None:
            by_group[group].append(var)
    for cid, options in by_site.items():
        if cid in must_set:
            model.add_exactly_one(options)
        else:
            model.add_at_most_one(options)
    for options in by_group.values():
        model.add_at_most_one(options)

    objective_values = []
    for c in eligible:
        if risk_objective:
            objective_values.append(_risk_priority_units(c))
            continue
        equity = c.get("equity_index")
        equity = equity if equity is not None else 0
        sector_weight = weights[c.get("sector", SECTOR_ROAD)]
        objective_values.append(round(c["weighted_benefit_won"] * sector_weight * (1 + weights.get("equity", 0) * equity)))
    score = cp_model.LinearExpr.weighted_sum(x, objective_values)
    model.maximize(score)

    t0 = time.monotonic()
    deadline = t0 + get_default("solver_time_limit_ms") / 1000
    valid = (cp_model.OPTIMAL, cp_model.FEASIBLE)

    def solve(*, lexical: bool = False) -> tuple[Any, Any]:
        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = max(0.0, deadline - time.monotonic())
        solver.parameters.num_search_workers = 1
        solver.parameters.random_seed = 0
        if lexical:
            solver.parameters.search_branching = cp_model.FIXED_SEARCH
            solver.parameters.stop_after_first_solution = True
            solver.parameters.cp_model_presolve = False
            solver.parameters.cp_model_probing_level = 0
            solver.parameters.symmetry_level = 0
        status = solver.solve(model)
        if status == cp_model.MODEL_INVALID:
            raise EngineError("CP-SAT 모델 검증 실패")
        return solver, status

    solver, primary = solve()
    chosen = [solver.value(v) for v in x] if primary in valid else []
    optimal = False
    if primary == cp_model.OPTIMAL:
        model.add(score == solver.value(score))
        model.minimize(costs)
        cheaper, secondary = solve()
        if secondary in valid:
            chosen = [cheaper.value(v) for v in x]
        if secondary == cp_model.OPTIMAL:
            model.add(costs == cheaper.value(costs))
            model.clear_objective()
            model.add_decision_strategy(x, cp_model.CHOOSE_FIRST, cp_model.SELECT_MAX_VALUE)
            tied, tertiary = solve(lexical=True)
            if tertiary in valid:
                chosen = [tied.value(v) for v in x]
                optimal = True

    feasible = primary in valid
    elapsed_ms = round((time.monotonic() - t0) * 1000)
    status = STATUS_UNKNOWN
    if feasible:
        status = STATUS_OPTIMAL if optimal else STATUS_FEASIBLE
    elif primary == cp_model.INFEASIBLE:
        status = STATUS_INFEASIBLE

    selected = []
    if feasible:
        for i, c in enumerate(eligible):
            if chosen[i]:
                selected.append({
                    "candidate_id": c["id"],
                    "candidate_name": c.get("name", ""),
                    "treatment_id": c.get("treatment_id", "T-REPAVE"),
                    "treatment_name": c.get("treatment_name", "절삭 재포장"),
                    "sector": c.get("sector", SECTOR_ROAD),
                    "cost_won": c["total_project_cost_won"],
                    "benefit_won": c.get("weighted_benefit_won"),
                    "weighted_score": None if risk_objective else objective_values[i],
                    **({"risk_priority_points": objective_values[i] / 1_000_000} if risk_objective else {}),
                    "equity_index": c.get("equity_index", 0),
                    "bc_ratio": (
                        round(
                            c["weighted_benefit_won"]
                            / c["total_project_cost_won"],
                            4,
                        )
                        if c.get("weighted_benefit_won") is not None
                        and c["total_project_cost_won"] > 0
                        else None
                    ),
                    "must_include": c["id"] in must_set,
                    "score_method": c.get("method", METHOD_RULE),
                    "basis_tags": [c.get("cost_basis", "estimated")],
                    "source_ids": c.get("source_ids", []),
                    "cost_estimation_method": c.get("cost_estimation_method"),
                    "cost_repair_work_count": c.get("cost_repair_work_count"),
                    "cost_area_basis": c.get("cost_area_basis"),
                    "cost_area_m2": c.get("cost_area_m2"),
                    "cost_area_reference": c.get("cost_area_reference"),
                    "cost_note": c.get("cost_note"),
                    "benefit_detail": c.get("benefit_detail"),
                    "warnings": c.get("warnings", []),
                    "complaint_ids": c.get("complaint_ids") or [],
                    "completion_status": c.get("completion_status"),
                    "earliest_unresolved_receipt_date": c.get("earliest_unresolved_receipt_date"),
                    "unresolved_complaint_ids": c.get("unresolved_complaint_ids") or [],
                    "completed_complaint_ids": c.get("completed_complaint_ids") or [],
                    "unknown_complaint_ids": c.get("unknown_complaint_ids", c.get("complaint_ids")) or [],
                })

        # 결정론적 정렬: 점수 내림 → 비용 오름 → ID 오름
        selected.sort(
            key=lambda s: (-s["risk_priority_points" if risk_objective else "weighted_score"],
                           s["cost_won"], s["candidate_id"], s["treatment_id"])
        )

    return selected, {
        "name": "CP-SAT",
        "time_ms": elapsed_ms,
        "optimal_proven": optimal,
        "feasible": feasible,
        "status": status,
        "seed": 0,
        "tie_break": "score_desc, cost_asc, id_asc",
    }


def _build_result(
    *,
    status: str,
    selected: list[dict],
    held: list[dict],
    budget_won: int,
    weights: dict,
    assumptions_used: dict,
    solver: dict | None = None,
    warnings: list[str] | None = None,
    unresolved_must_include: list[dict] | None = None,
    selection_objective: str = "monetary_benefit",
) -> dict[str, Any]:
    spent = sum(s["cost_won"] for s in selected)
    safety_won = sum(s["cost_won"] for s in selected if s.get("sector") == SECTOR_SAFETY)
    road_won = sum(s["cost_won"] for s in selected if s.get("sector") == SECTOR_ROAD)

    result = {
        "status": status,
        "budget": {
            "input_won": budget_won,
            "spent_won": spent,
            "remaining_won": budget_won - spent,
        },
        "by_sector": {
            "safety_won": safety_won,
            "road_won": road_won,
        },
        "weights_used": weights,
        "selected": selected,
        "complaint_summary": _complaint_summary(selected),
        "benefit_summary": _benefit_summary(selected, "benefit_won"),
        "held": held,
        "assumptions_used": {
            **assumptions_used,
            "basis": "assumed",
        },
        "solver": solver or {
            "name": "none",
            "time_ms": 0,
            "optimal_proven": False,
            "seed": 0,
            "tie_break": "score_desc, cost_asc, id_asc",
        },
        "warnings": warnings or [],
    }

    if unresolved_must_include:
        result["unresolved_must_include"] = unresolved_must_include
    if selection_objective == "risk_priority":
        result["selection_objective"] = selection_objective
        result["selection_objective_unit"] = "relative_risk_points"

    return result
