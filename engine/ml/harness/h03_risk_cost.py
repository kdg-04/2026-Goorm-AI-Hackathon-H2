"""H03 — 위험/비용 평가 (15점).

검사 항목:
- assess_risk 빈 입력 처리 (2점)
- assess_risk 결정론 (2점)
- 위험 등급 경계값 정확성 (3점)
- estimate_cost 비용 산정 (3점)
- 비용/편익 null 처리 (3점)
- NaN risk_score 처리 (2점)
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def _cluster(id_: str, **overrides):
    base = {
        "id": id_,
        "record_count": 5,
        "recur_count": 2,
        "early_recur_count": 1,
        "repair_area_m2": 10.0,
        "lat": 35.87,
        "lon": 128.60,
    }
    base.update(overrides)
    return base


def evaluate(config_path: str | None = None) -> dict[str, Any]:
    from ml.engine import assess_risk, build_candidates, estimate_cost
    from ml.engine.types import RISK_LEVEL_THRESHOLDS

    checks: list[dict] = []
    mandatory_fails: list[str] = []
    not_verified: list[str] = []
    score = 0

    # 1. 빈 입력 처리 (2점)
    try:
        result = assess_risk(clusters=[])
        ok = result["items"] == [] and result["metadata"]["cluster_count"] == 0
        checks.append({
            "name": "assess_risk 빈 입력",
            "passed": ok,
            "detail": f"items={len(result['items'])}, count={result['metadata']['cluster_count']}",
            "points": 2 if ok else 0,
        })
        if ok:
            score += 2
    except Exception as e:
        checks.append({"name": "assess_risk 빈 입력", "passed": False, "detail": str(e), "points": 0})

    # 2. 결정론 (2점)
    try:
        clusters = [_cluster("D-001"), _cluster("D-002", record_count=10, recur_count=5)]
        r1 = assess_risk(clusters=clusters)
        r2 = assess_risk(clusters=clusters)
        deterministic = r1["items"] == r2["items"]
        checks.append({
            "name": "assess_risk 결정론",
            "passed": deterministic,
            "detail": "동일 입력 → 동일 결과" if deterministic else "결과 불일치",
            "points": 2 if deterministic else 0,
        })
        if deterministic:
            score += 2
    except Exception as e:
        checks.append({"name": "assess_risk 결정론", "passed": False, "detail": str(e), "points": 0})

    # 3. 위험 등급 경계값 (3점)
    try:
        clusters = [
            _cluster("D-001", record_count=1, recur_count=0, early_recur_count=0, repair_area_m2=1.0),
            _cluster("D-002", record_count=4, recur_count=2, early_recur_count=1, repair_area_m2=4.0),
            _cluster("D-003", record_count=7, recur_count=4, early_recur_count=2, repair_area_m2=7.0),
            _cluster("D-004", record_count=9, recur_count=6, early_recur_count=4, repair_area_m2=9.0),
            _cluster("D-005", record_count=10, recur_count=8, early_recur_count=7, repair_area_m2=10.0),
        ]
        result = assess_risk(clusters=clusters)
        levels = {item["risk_level"] for item in result["items"]}
        all_valid = levels.issubset({"critical", "high", "moderate", "low", "insufficient_data"})
        for item in result["items"]:
            s = item["risk_score"]
            l = item["risk_level"]
            if s >= 0.8:
                all_valid = all_valid and l == "critical"
            elif s >= 0.6:
                all_valid = all_valid and l == "high"
            elif s >= 0.3:
                all_valid = all_valid and l == "moderate"
            else:
                all_valid = all_valid and l == "low"
        expected_levels = {"critical", "high", "moderate", "low"}
        covers_all = expected_levels.issubset(levels)
        checks.append({
            "name": "위험 등급 경계값",
            "passed": all_valid and covers_all,
            "detail": f"등급 분포: {levels}, 4등급 커버={'예' if covers_all else '아니오'}",
            "points": 3 if (all_valid and covers_all) else (1 if all_valid else 0),
        })
        if all_valid and covers_all:
            score += 3
        elif all_valid:
            score += 1
    except Exception as e:
        checks.append({"name": "위험 등급 경계값", "passed": False, "detail": str(e), "points": 0})

    # 4. estimate_cost 비용 산정 (3점)
    try:
        cost_result = estimate_cost(
            clusters=[_cluster("D-001", repair_area_m2=10.0)],
            repave_cost_per_m2_won=45000,
            unit_cost_source_ids=["COST-QA"],
            recurrence_reduction_rate=0.1,
        )
        item = cost_result["items"][0]
        initial = item["initial_repair_cost"]
        expected = 450_000
        weights = {"road": 1.0, "safety": 0.0}
        from ml.engine.config import get_default
        npv_factor = sum((1 + get_default("discount_rate")) ** -year
                         for year in range(1, get_default("analysis_years") + 1))
        candidates = [build_candidates(clusters=[_cluster("D-001", repair_area_m2=area)],
                                       repave_cost_per_m2_won=unit, weights=weights,
                                       recurrence_reduction_rate=0.1)["candidates"][0]
                      for area, unit in ((10.0, 45_000), (20.0, 90_000))]
        cost_ok = (
            initial["value_won"] == expected and initial["source_ids"] == ["COST-QA"]
            and initial["basis"] == "input" and item["annual_recurrence_cost"]["value_won"] == 900_000
            and [c["total_project_cost_won"] for c in candidates] == [450_000, 1_800_000]
            and [c["weighted_benefit_won"] for c in candidates] ==
            [round(90_000 * npv_factor), round(360_000 * npv_factor)]
        )
        checks.append({
            "name": "비용 산정 정확성",
            "passed": cost_ok,
            "detail": f"산출={item['initial_repair_cost']['value_won']}, 기대={expected}",
            "points": 3 if cost_ok else 0,
        })
        if cost_ok:
            score += 3
        else:
            mandatory_fails.append("cost_benefit_error")
    except Exception as e:
        checks.append({"name": "비용 산정 정확성", "passed": False, "detail": str(e), "points": 0})
        mandatory_fails.append("cost_benefit_error")

    # 5. 비용/편익 null 처리 (3점)
    try:
        cost_result = estimate_cost(
            clusters=[_cluster("D-001", repair_area_m2=None)],
            repave_cost_per_m2_won=45000,
        )
        item = cost_result["items"][0]
        null_ok = item["initial_repair_cost"]["value_won"] is None
        null_ok = null_ok and item["initial_repair_cost"]["basis"] == "unknown"
        checks.append({
            "name": "비용 null 처리",
            "passed": null_ok,
            "detail": f"면적 None → value={item['initial_repair_cost']['value_won']}, basis={item['initial_repair_cost']['basis']}",
            "points": 3 if null_ok else 0,
        })
        if null_ok:
            score += 3
        else:
            mandatory_fails.append("unverified_cost_as_actual")
    except Exception as e:
        checks.append({"name": "비용 null 처리", "passed": False, "detail": str(e), "points": 0})

    # 6. NaN risk_score 처리 (2점)
    try:
        import json
        clusters = [
            _cluster("D-001", repair_area_m2=float("nan"), recur_count=None),
            _cluster("D-002", record_count=10, recur_count=5, early_recur_count=3),
            _cluster("D-003", repair_area_m2=float("inf")),
        ]
        result = assess_risk(clusters=clusters)
        json.dumps(result, allow_nan=False)
        high, limited, unknown = result["items"]
        nan_ok = (
            high["cluster_id"] == "D-002" and high["risk_rank"] == 1
            and limited["cluster_id"] == "D-003" and limited["data_quality"] == "limited"
            and limited["risk_score"] is not None and limited["components"]["area_score"] is None
            and unknown["cluster_id"] == "D-001" and unknown["risk_score"] is None
            and unknown["risk_level"] == "insufficient_data" and unknown["risk_rank"] == 3
        )
        checks.append({
            "name": "NaN risk_score 처리",
            "passed": nan_ok,
            "detail": "유한 점수 우선 순위, 결측·무한대 처리, 표준 JSON 검증",
            "points": 2 if nan_ok else 0,
        })
        if nan_ok:
            score += 2
    except Exception as e:
        checks.append({"name": "NaN risk_score 처리", "passed": False, "detail": str(e), "points": 0})

    return {
        "score": score,
        "max_score": 15,
        "checks": checks,
        "mandatory_fails": mandatory_fails,
        "not_verified": not_verified,
    }
