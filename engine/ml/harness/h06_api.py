"""H06 — API 통합 평가 (5점).

검사 항목:
- 엔진 함수 임포트 (2점)
- 함수 시그니처 keyword-only (1점)
- EngineError/ValidationError 에러 체계 (2점)
"""
from __future__ import annotations

import sys
import inspect
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def evaluate(config_path: str | None = None) -> dict[str, Any]:
    checks: list[dict] = []
    mandatory_fails: list[str] = []
    not_verified: list[str] = []
    score = 0

    # 1. 엔진 함수 임포트 (2점)
    required_funcs = [
        "assess_risk", "estimate_cost", "build_candidates",
        "optimize_budget", "compare_baselines", "generate_report",
    ]
    try:
        from ml.engine import (
            assess_risk, estimate_cost, build_candidates,
            optimize_budget, compare_baselines, generate_report,
        )
        all_callable = all(
            callable(getattr(sys.modules["ml.engine"], f, None))
            for f in required_funcs
        )
        checks.append({
            "name": "엔진 함수 임포트",
            "passed": all_callable,
            "detail": f"6개 함수 임포트 {'성공' if all_callable else '실패'}",
            "points": 2 if all_callable else 0,
        })
        if all_callable:
            score += 2
    except ImportError as e:
        checks.append({"name": "엔진 함수 임포트", "passed": False, "detail": str(e), "points": 0})

    # 2. keyword-only 시그니처 (1점)
    try:
        from ml.engine import assess_risk, optimize_budget
        kw_only = True
        for func in [assess_risk, optimize_budget]:
            sig = inspect.signature(func)
            for param in sig.parameters.values():
                if param.kind == inspect.Parameter.POSITIONAL_OR_KEYWORD:
                    kw_only = False
                    break
        checks.append({
            "name": "keyword-only 시그니처",
            "passed": kw_only,
            "detail": "핵심 함수 모두 keyword-only" if kw_only else "positional 인자 존재",
            "points": 1 if kw_only else 0,
        })
        if kw_only:
            score += 1
    except Exception as e:
        checks.append({"name": "keyword-only 시그니처", "passed": False, "detail": str(e), "points": 0})

    # 3. 에러 체계 (2점)
    try:
        from ml.engine.types import EngineError, ValidationError
        from ml.engine import assess_risk, optimize_budget

        # ValidationError: 잘못된 weights
        ve_ok = False
        try:
            optimize_budget(
                candidates=[],
                budget_won=1_000_000,
                weights={"safety": 0, "road": 0},
            )
        except ValidationError:
            ve_ok = True

        # EngineError: 존재하지 않는 모델
        ee_ok = False
        try:
            assess_risk(
                clusters=[{"id": "D-001", "record_count": 1, "recur_count": 0,
                           "early_recur_count": 0, "repair_area_m2": 1.0,
                           "lat": 35.87, "lon": 128.60}],
                model_path="/nonexistent/model.pkl",
            )
        except EngineError:
            ee_ok = True

        both = ve_ok and ee_ok
        checks.append({
            "name": "에러 체계",
            "passed": both,
            "detail": f"ValidationError={ve_ok}, EngineError={ee_ok}",
            "points": 2 if both else 0,
        })
        if both:
            score += 2
    except Exception as e:
        checks.append({"name": "에러 체계", "passed": False, "detail": str(e), "points": 0})

    return {
        "score": score,
        "max_score": 5,
        "checks": checks,
        "mandatory_fails": mandatory_fails,
        "not_verified": not_verified,
    }
