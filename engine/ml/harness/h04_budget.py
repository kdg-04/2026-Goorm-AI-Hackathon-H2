"""H04 — 예산 최적화 평가 (20점).

검사 항목:
- 예산 초과 방지 (5점)
- 필수 포함 후보 처리 (3점)
- 동일 시설 중복 선정 방지 (3점)
- benefit null → held 처리 (3점)
- CP-SAT 결정론 (3점)
- 기준선 비교 (3점)
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def _candidate(id_: str, cost: int | None = 1_000_000, benefit: int = 500_000, **kw):
    base = {
        "id": id_,
        "type": "D",
        "name": f"테스트 {id_}",
        "total_project_cost_won": cost,
        "weighted_benefit_won": benefit,
        "sector": "road",
        "risk_score": 0.5,
        "method": "rule",
    }
    base.update(kw)
    return base


def evaluate(config_path: str | None = None) -> dict[str, Any]:
    from ml.engine import optimize_budget
    from ml.engine.types import ValidationError

    checks: list[dict] = []
    mandatory_fails: list[str] = []
    not_verified: list[str] = []
    score = 0

    weights = {"safety": 0.6, "road": 0.4, "equity": 0.1}

    # 1. 예산 초과 방지 (5점)
    try:
        candidates = [
            _candidate("D-001", cost=600_000, benefit=300_000),
            _candidate("D-002", cost=500_000, benefit=250_000),
            _candidate("D-003", cost=400_000, benefit=200_000),
        ]
        result = optimize_budget(
            candidates=candidates,
            budget_won=1_000_000,
            weights=weights,
        )
        spent = result["budget"]["spent_won"]
        budget = result["budget"]["input_won"]
        no_exceed = (spent <= budget and spent == sum(row["cost_won"] for row in result["selected"])
                     and result["budget"]["remaining_won"] == budget - spent
                     and sum(result["by_sector"].values()) == spent)
        checks.append({
            "name": "예산 초과 방지",
            "passed": no_exceed,
            "detail": f"예산 {budget:,}원, 집행 {spent:,}원",
            "points": 5 if no_exceed else 0,
        })
        if no_exceed:
            score += 5
        else:
            mandatory_fails.append("budget_exceeded")
    except Exception as e:
        checks.append({"name": "예산 초과 방지", "passed": False, "detail": str(e), "points": 0})
        mandatory_fails.append("budget_exceeded")

    # 2. 필수 포함 후보 처리 (3점)
    try:
        candidates = [
            _candidate("D-001", cost=300_000, benefit=500_000),
            _candidate("D-002", cost=400_000, benefit=50_000),
        ]
        r_without = optimize_budget(
            candidates=candidates,
            budget_won=500_000,
            weights=weights,
        )
        without_ids = {s["candidate_id"] for s in r_without["selected"]}
        r_with = optimize_budget(
            candidates=candidates,
            budget_won=500_000,
            weights=weights,
            must_include=["D-002"],
        )
        with_ids = {s["candidate_id"] for s in r_with["selected"]}
        must_ok = "D-002" in with_ids and "D-002" not in without_ids
        checks.append({
            "name": "필수 포함 후보",
            "passed": must_ok,
            "detail": f"must_include 없이: {without_ids}, 있으면: {with_ids}",
            "points": 3 if must_ok else 0,
        })
        if must_ok:
            score += 3
        else:
            mandatory_fails.append("safety_measure_missing")
    except Exception as e:
        checks.append({"name": "필수 포함 후보", "passed": False, "detail": str(e), "points": 0})
        mandatory_fails.append("safety_measure_missing")

    # 3. 동일 시설 중복 선정 방지 (3점)
    try:
        candidates = [
            _candidate("D-001", cost=500_000, benefit=300_000, treatment_id="T-ONE",
                       duplicate_group="group", duplicate_relation="likely_same"),
            _candidate("D-001", cost=600_000, benefit=400_000, treatment_id="T-TWO",
                       duplicate_group="group", duplicate_relation="likely_same"),
            _candidate("D-002", cost=200_000, benefit=100_000,
                       duplicate_group="group", duplicate_relation="likely_same"),
        ]
        result = optimize_budget(candidates=candidates, budget_won=2_000_000, weights=weights)
        selected_ids = [item["candidate_id"] for item in result["selected"]]
        no_dups = selected_ids == ["D-001"] and all(
            len(row["selected_ids"]) == 1 for row in result["baseline_comparison"]["baselines"].values()
        )
        checks.append({
            "name": "중복 선정 방지",
            "passed": no_dups,
            "detail": f"선정 {len(selected_ids)}건, 고유 {len(set(selected_ids))}건",
            "points": 3 if no_dups else 0,
        })
        if no_dups:
            score += 3
        else:
            mandatory_fails.append("duplicate_facility")
    except Exception as e:
        checks.append({"name": "중복 선정 방지", "passed": False, "detail": str(e), "points": 0})

    # 4. benefit null → held (3점)
    try:
        candidates = [
            _candidate("D-001", cost=500_000, benefit=300_000),
            _candidate("D-002", cost=600_000),
        ]
        candidates[1]["weighted_benefit_won"] = None
        result = optimize_budget(
            candidates=candidates,
            budget_won=2_000_000,
            weights=weights,
        )
        held_ids = {h["candidate_id"] for h in result["held"]}
        null_held = "D-002" in held_ids
        selected_ids = {s["candidate_id"] for s in result["selected"]}
        not_selected = "D-002" not in selected_ids
        checks.append({
            "name": "benefit null → held",
            "passed": null_held and not_selected,
            "detail": f"held={held_ids}, selected={selected_ids}",
            "points": 3 if (null_held and not_selected) else 0,
        })
        if null_held and not_selected:
            score += 3
    except Exception as e:
        checks.append({"name": "benefit null → held", "passed": False, "detail": str(e), "points": 0})

    # 5. CP-SAT 결정론 (3점)
    try:
        cheaper = _candidate("D-002", cost=300_000, benefit=500_000)
        expensive = _candidate("D-001", cost=800_000, benefit=500_000)
        def solve_ids(rows: list[dict]) -> list[str]:
            r = optimize_budget(candidates=rows, budget_won=800_000, weights=weights, include_baselines=False)
            return [row["candidate_id"] for row in r["selected"]]
        ids1 = solve_ids([cheaper, expensive])
        ids2 = solve_ids([expensive, cheaper])
        equal_cost = solve_ids([cheaper, {**expensive, "total_project_cost_won": 300_000,
                                         "weighted_benefit_won": 500_000}])
        # Equal-price rows require conflict to expose the ID tie-break.
        common = {"duplicate_group": "same", "duplicate_relation": "likely_same"}
        lexical = solve_ids([{**cheaper, **common},
                             {**expensive, **common, "total_project_cost_won": 300_000}])
        det = ids1 == ids2 == ["D-002"] and set(equal_cost) == {"D-001", "D-002"} and lexical == ["D-001"]
        checks.append({
            "name": "CP-SAT 결정론",
            "passed": det,
            "detail": f"입력 순서 반전 {ids1}/{ids2}, 비용 동률 시 {lexical}",
            "points": 3 if det else 0,
        })
        if det:
            score += 3
    except Exception as e:
        checks.append({"name": "CP-SAT 결정론", "passed": False, "detail": str(e), "points": 0})

    # 6. 기준선 비교 (3점)
    try:
        candidates = [
            _candidate("D-001", cost=500_000, benefit=100_000, earliest_receipt_date="2025-01-01"),
            _candidate("D-002", cost=500_000, benefit=200_000, record_count=30),
            _candidate("D-003", cost=500_000, benefit=300_000, risk_score=0.9),
            _candidate("D-004", cost=500_000, benefit=400_000),
        ]
        result = optimize_budget(candidates=candidates, budget_won=500_000, weights=weights)
        bl = result["baseline_comparison"]
        expected = {"receipt_order": ("D-001", 100_000), "count_order": ("D-002", 200_000),
                    "risk_order": ("D-003", 300_000)}
        baselines = bl["baselines"]
        has_all = set(baselines) == set(expected) and bl["cityflow"]["selected_ids"] == ["D-004"]
        has_all = has_all and all(
            row["selected_ids"] == [expected[name][0]] and row["total_cost_won"] == 500_000
            and row["total_benefit_won"] == expected[name][1] and row["overlap_with_cityflow"] == 0
            and row["count"] == 1 for name, row in baselines.items()
        )
        checks.append({
            "name": "기준선 비교",
            "passed": has_all,
            "detail": f"기준선 {len(result.get('baseline_comparison', []))}개",
            "points": 3 if has_all else 0,
        })
        if has_all:
            score += 3
    except Exception as e:
        checks.append({"name": "기준선 비교", "passed": False, "detail": str(e), "points": 0})

    return {
        "score": score,
        "max_score": 20,
        "checks": checks,
        "mandatory_fails": mandatory_fails,
        "not_verified": not_verified,
    }
