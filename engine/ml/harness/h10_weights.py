"""Check policy defaults and the unchanged weighted-benefit formula."""

from __future__ import annotations

from typing import Any

from ml.engine import build_candidates, optimize_budget
from ml.engine.config import get_default_weights
from ml.engine.types import ValidationError


def evaluate(config_path: str | None = None) -> dict[str, Any]:
    candidate = {"id": "D-QA", "sector": "road", "total_project_cost_won": 100,
                 "weighted_benefit_won": 1000, "equity_index": 1.0}
    defaults = {"safety": 0.5, "road": 0.5, "equity": 0.1}
    built = build_candidates(clusters=[], config_path=config_path)
    default_plan = optimize_budget(candidates=[candidate], budget_won=100)
    explicit = {"safety": 0.8, "road": 0.9, "equity": 0.2}
    explicit_plan = optimize_budget(candidates=[candidate], budget_won=100, weights=explicit)
    without_equity = optimize_budget(candidates=[candidate], budget_won=100,
                                     weights={"safety": 0.8, "road": 0.9})
    checks = [
        ("엔진의 공통 기본값 사용", get_default_weights() == built["metadata"]["weights_used"]
         == default_plan["weights_used"] == defaults
         and default_plan["selected"][0]["weighted_score"] == 550),
        ("명시 가중치를 정규화 없이 사용", explicit_plan["weights_used"] == explicit
         and explicit_plan["selected"][0]["weighted_score"] == 1080),
        ("명시 입력의 형평 생략은 기존 0 유지", without_equity["weights_used"]["equity"] == 0
         and without_equity["selected"][0]["weighted_score"] == 900),
    ]
    invalid = ({}, {"safety": 0, "road": 0}, {"safety": False, "road": 1},
               {"safety": 0.5, "road": 0.5, "equity": float("inf")})
    rejected = 0
    for weights in invalid:
        try:
            optimize_budget(candidates=[candidate], budget_won=100, weights=weights)
        except ValidationError:
            rejected += 1
    checks.append(("잘못된 가중치 검증", rejected == len(invalid)))
    return {"score": 2 * sum(passed for _, passed in checks), "max_score": 8,
            "checks": [{"name": name, "passed": passed, "points": 2 if passed else 0}
                       for name, passed in checks],
            "mandatory_fails": [] if all(passed for _, passed in checks) else ["cost_benefit_error"],
            "not_verified": []}
