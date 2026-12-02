"""
CityFlow AI 분석 엔진 — 백엔드 연동 공개 API.

사용법 (BE1):
    from ml.engine import (
        assess_risk,
        estimate_cost,
        build_candidates,
        optimize_budget,
        compare_baselines,
        generate_report,
        run_cost_scenarios,
        run_phase43_cost_scenarios,
    )

모든 함수는 dict를 받아 dict를 반환한다 (JSON 직렬화 가능).
모델이 없으면 규칙 기반으로 동작한다.
같은 입력·설정 버전에서는 동일한 결과를 반환한다.
"""

from ml.engine.risk import assess_risk
from ml.engine.cost import estimate_cost
from ml.engine.candidates import build_candidates
from ml.engine.optimize import optimize_budget
from ml.engine.compare import compare_baselines
from ml.engine.report import generate_report
from ml.engine.sensitivity import run_sensitivity
from ml.engine.cost_scenarios import run_cost_scenarios, run_phase43_cost_scenarios

__version__ = "3.0.0"

__all__ = [
    "assess_risk",
    "estimate_cost",
    "build_candidates",
    "optimize_budget",
    "compare_baselines",
    "generate_report",
    "run_sensitivity",
    "run_cost_scenarios",
    "run_phase43_cost_scenarios",
]
