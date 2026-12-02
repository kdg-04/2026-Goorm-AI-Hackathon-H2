"""
민감도 분석 엔진.

비용 변동, 가중치 변경에 따른 최적화 결과 변화를 분석한다.
"""

from __future__ import annotations

import copy
from hashlib import sha256
from typing import Any


def run_sensitivity(
    *,
    candidates: list[dict[str, Any]],
    base_budget_won: int,
    base_weights: dict[str, float] | None = None,
    cost_variations_pct: list[int] | None = None,
    weight_presets: list[dict[str, Any]] | None = None,
    budget_scenarios: list[int] | None = None,
    must_include: list[str] | None = None,
    exclude: list[str] | None = None,
    unknown_cost_percentages: list[int] | None = None,
    recurrence_effect_factors: list[float] | None = None,
    risk_priority_weights: list[float] | None = None,
) -> dict[str, Any]:
    """
    민감도 분석을 실행한다.

    Parameters
    ----------
    candidates : list[dict]
        optimize_budget() 입력 형식의 후보 목록.
    base_budget_won : int
        기본 예산.
    base_weights : dict
        기본 가중치.
    cost_variations_pct : list[int] | None
        비용 변동 비율 목록 (예: [10, 20, 30]).
    weight_presets : list[dict] | None
        가중치 프리셋 목록.
    budget_scenarios : list[int] | None
        예산 시나리오 목록 (원).
    must_include, exclude : list[str] | None
        필수 포함/제외 후보 ID.

    Returns
    -------
    dict
        {
            "base_result": dict,
            "cost_sensitivity": [...],
            "weight_sensitivity": [...],
            "budget_sensitivity": [...],
            "summary": dict,
        }
    """
    from ml.engine.optimize import optimize_budget
    from ml.engine.config import resolve_weights

    base_weights = resolve_weights(base_weights)
    if cost_variations_pct is None:
        cost_variations_pct = [10, 20, 30]
    if budget_scenarios is None:
        budget_scenarios = []

    base_result = optimize_budget(
        candidates=candidates,
        budget_won=base_budget_won,
        weights=base_weights,
        must_include=must_include,
        exclude=exclude,
        include_baselines=True,
    )
    base_ids = {s["candidate_id"] for s in base_result["selected"]}

    cost_results = _cost_sensitivity(
        candidates=candidates,
        budget_won=base_budget_won,
        weights=base_weights,
        variations_pct=cost_variations_pct,
        base_ids=base_ids,
        must_include=must_include,
        exclude=exclude,
    )

    weight_results = []
    if weight_presets:
        weight_results = _weight_sensitivity(
            candidates=candidates,
            budget_won=base_budget_won,
            presets=weight_presets,
            base_ids=base_ids,
            must_include=must_include,
            exclude=exclude,
        )

    budget_results = []
    if budget_scenarios:
        budget_results = _budget_sensitivity(
            candidates=candidates,
            scenarios=budget_scenarios,
            weights=base_weights,
            base_ids=base_ids,
            must_include=must_include,
            exclude=exclude,
        )

    def solve_variant(cases):
        summaries = []
        for name, factor, adjusted in cases:
            result = optimize_budget(candidates=adjusted, budget_won=base_budget_won,
                                     weights=base_weights, must_include=must_include,
                                     exclude=exclude, include_baselines=False)
            summaries.append({"label": name, "factor": factor, "status": result["status"],
                              **_summarize_result(result, base_ids)})
        return summaries

    known_cost_ids = sorted(
        {c["id"] for c in candidates if c.get("total_project_cost_won") is not None},
        key=lambda cid: sha256(cid.encode()).digest(),
    )
    missing_cases = []
    for percentage in unknown_cost_percentages or []:
        if not 0 <= percentage <= 100:
            raise ValueError("미확인 비용 비율은 0~100이어야 한다")
        masked = set(known_cost_ids[:round(len(known_cost_ids) * percentage / 100)])
        missing_cases.append(("비용 관측 제외", percentage, [
            {**c, "total_project_cost_won": None} if c["id"] in masked else c for c in candidates
        ]))
    missing_results = solve_variant(missing_cases)
    effect_results = solve_variant([
        ("재발 감소율 배수", factor, _scale_benefits(candidates, factor))
        for factor in recurrence_effect_factors or []
    ])
    risk_results = solve_variant([
        ("위험도 가중치", weight, _scale_benefits(candidates, 1, risk_weight=weight))
        for weight in risk_priority_weights or []
    ])
    changes = cost_results + weight_results + missing_results + effect_results + risk_results
    comparable = {"optimal", "feasible"}
    same_budget = [set(r["selected_ids"]) for r in changes if r["status"] in comparable]
    sets = [base_ids] + same_budget
    valid_base = base_result["status"] in comparable
    always_selected = set.intersection(*sets) if valid_base else set()
    never_selected = {c["id"] for c in candidates} - set.union(*sets) if valid_base else set()
    stable = None
    if valid_base and changes and len(same_budget) == len(changes):
        stable = all(ids == base_ids for ids in same_budget)

    return {
        "base_result": _summarize_result(base_result, base_ids),
        "cost_sensitivity": cost_results,
        "weight_sensitivity": weight_results,
        "budget_sensitivity": budget_results,
        "unknown_cost_sensitivity": missing_results,
        "recurrence_effect_sensitivity": effect_results,
        "risk_weight_sensitivity": risk_results,
        "summary": {
            "total_scenarios": 1 + len(changes) + len(budget_results),
            "comparable_same_budget_count": len(same_budget),
            "failed_or_unproven_same_budget_count": len(changes) - len(same_budget),
            "always_selected_ids": sorted(always_selected),
            "never_selected_ids": sorted(never_selected),
            "selection_stable": stable,
        },
        "note": "민감도 분석 결과이며 최적 설정을 추천하는 것이 아니다.",
    }


def _cost_sensitivity(
    *,
    candidates: list[dict],
    budget_won: int,
    weights: dict,
    variations_pct: list[int],
    base_ids: set[str],
    must_include: list[str] | None,
    exclude: list[str] | None,
) -> list[dict]:
    from ml.engine.optimize import optimize_budget

    results = []
    for pct in variations_pct:
        for direction in [-1, 1]:
            factor = 1.0 + direction * pct / 100.0
            label = f"비용 {'+'if direction > 0 else ''}{direction * pct}%"

            adjusted = _adjust_costs(candidates, factor)
            try:
                r = optimize_budget(
                    candidates=adjusted,
                    budget_won=budget_won,
                    weights=weights,
                    must_include=must_include,
                    exclude=exclude,
                    include_baselines=False,
                )
                results.append({
                    "label": label,
                    "cost_factor": round(factor, 2),
                    "status": r["status"],
                    **_summarize_result(r, base_ids),
                })
            except Exception as e:
                results.append({
                    "label": label,
                    "cost_factor": round(factor, 2),
                    "status": "error",
                    "error": str(e),
                })
    return results


def _weight_sensitivity(
    *,
    candidates: list[dict],
    budget_won: int,
    presets: list[dict],
    base_ids: set[str],
    must_include: list[str] | None,
    exclude: list[str] | None,
) -> list[dict]:
    from ml.engine.config import get_default_weights
    from ml.engine.optimize import optimize_budget

    defaults = get_default_weights()
    results = []
    for preset in presets:
        w = {key: preset.get(key, value) for key, value in defaults.items()}
        try:
            r = optimize_budget(
                candidates=candidates,
                budget_won=budget_won,
                weights=w,
                must_include=must_include,
                exclude=exclude,
                include_baselines=False,
            )
            results.append({
                "label": preset.get("name", str(w)),
                "weights": w,
                "status": r["status"],
                **_summarize_result(r, base_ids),
            })
        except Exception as e:
            results.append({
                "label": preset.get("name", str(w)),
                "weights": w,
                "status": "error",
                "error": str(e),
            })
    return results


def _budget_sensitivity(
    *,
    candidates: list[dict],
    scenarios: list[int],
    weights: dict,
    base_ids: set[str],
    must_include: list[str] | None,
    exclude: list[str] | None,
) -> list[dict]:
    from ml.engine.optimize import optimize_budget

    results = []
    for budget in scenarios:
        try:
            r = optimize_budget(
                candidates=candidates,
                budget_won=budget,
                weights=weights,
                must_include=must_include,
                exclude=exclude,
                include_baselines=True,
            )
            results.append({
                "label": f"예산 {budget:,}원",
                "budget_won": budget,
                "status": r["status"],
                **_summarize_result(r, base_ids),
                "baseline_comparison": r.get("baseline_comparison"),
            })
        except Exception as e:
            results.append({
                "label": f"예산 {budget:,}원",
                "budget_won": budget,
                "status": "error",
                "error": str(e),
            })
    return results


def _adjust_costs(candidates: list[dict], factor: float) -> list[dict]:
    adjusted = []
    for c in candidates:
        c2 = copy.deepcopy(c)
        cost = c2.get("total_project_cost_won")
        if cost is not None:
            c2["total_project_cost_won"] = round(cost * factor)
            # 입력 단가를 공유하는 재발 보수비와 편익만 동일 비율로 변경한다.
            components = c2.get("benefit_detail", {}).get("components", {})
            benefit = c2.get("weighted_benefit_won")
            if benefit is not None and components.get("annual_recurrence_cost_won") is not None:
                c2["weighted_benefit_won"] = round(benefit * factor)
        adjusted.append(c2)
    return adjusted


def _scale_benefits(candidates: list[dict], factor: float, *, risk_weight: float = 0) -> list[dict]:
    if not 0 <= factor <= 10 or not 0 <= risk_weight <= 1:
        raise ValueError("민감도 계수가 유효하지 않음")
    adjusted = []
    for candidate in candidates:
        benefit = candidate.get("weighted_benefit_won")
        risk = candidate.get("risk_score")
        multiplier = factor * (1 + risk_weight * (risk if risk is not None else 0))
        adjusted.append({**candidate, "weighted_benefit_won": round(benefit * multiplier)}
                        if benefit is not None else candidate)
    return adjusted


def _summarize_result(result: dict, base_ids: set[str]) -> dict:
    sel = result.get("selected", [])
    sel_ids = {s["candidate_id"] for s in sel}
    observed = result.get("status") in ("optimal", "feasible")
    selected_benefits = [s["benefit_won"] for s in sel if s.get("benefit_won") is not None]
    union = sel_ids | base_ids
    return {
        "selected_ids": sorted(sel_ids),
        "selected_count": len(sel),
        "spent_won": result.get("budget", {}).get("spent_won", 0),
        "remaining_won": result.get("budget", {}).get("remaining_won", 0),
        "total_benefit_won": sum(selected_benefits) if observed else None,
        "selection_jaccard": round(len(sel_ids & base_ids) / len(union), 4)
        if observed and union else (1.0 if observed else None),
        "elapsed_ms": result.get("solver", {}).get("time_ms"),
        "overlap_with_base": len(sel_ids & base_ids),
        "added_vs_base": sorted(sel_ids - base_ids),
        "removed_vs_base": sorted(base_ids - sel_ids),
    }
