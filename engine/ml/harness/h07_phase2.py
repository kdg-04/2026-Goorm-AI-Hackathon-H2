"""H07 — Phase 2.0 비용 데이터 및 비교 실험 평가 (20점).

검사 항목:
- 비용 참조 데이터 완결성 (3점)
- 비용 프로필 basis 구분 (3점)
- 4-way 비교 공정성 (4점)
- 예산 시나리오 커버리지 (3점)
- 민감도 분석 실행 (3점)
- CityFlow 열세 기록 (4점)
"""
from __future__ import annotations

import json
import sys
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

    # 1. 비용 참조 데이터 완결성 (3점)
    try:
        refs_path = PROJECT_ROOT / "ml" / "data" / "cost_references.json"
        with open(refs_path, encoding="utf-8") as f:
            refs = json.load(f)

        profiles = refs.get("repair_unit_costs", {}).get("profiles", [])
        has_profiles = len(profiles) >= 2
        all_have_source = all(p.get("source") and p.get("source_year") for p in profiles)
        all_have_range = all(
            p.get("cost_range_low_won") is not None and p.get("cost_range_high_won") is not None
            for p in profiles
        )
        has_scenarios = len(refs.get("budget_scenarios", {}).get("scenarios", [])) >= 4
        source_files = refs.get("official_source_files", [])
        has_collection_log = len(source_files) >= 9 and all(
            isinstance(row.get("sha256"), str) and len(row["sha256"]) == 64
            and row.get("url", "").startswith("https://") for row in source_files
        )

        ok = has_profiles and all_have_source and all_have_range and has_scenarios and has_collection_log
        checks.append({
            "name": "비용 참조 데이터 완결성",
            "passed": ok,
            "detail": (
                f"프로필 {len(profiles)}개, 출처 {'모두 있음' if all_have_source else '누락'}, "
                f"범위 {'모두 있음' if all_have_range else '누락'}, "
                f"시나리오 {len(refs.get('budget_scenarios', {}).get('scenarios', []))}개, "
                f"수집 로그 {'있음' if has_collection_log else '없음'}"
            ),
            "points": 3 if ok else 0,
        })
        if ok:
            score += 3
    except Exception as e:
        checks.append({"name": "비용 참조 데이터 완결성", "passed": False, "detail": str(e), "points": 0})

    # 2. 비용 프로필 basis 구분 (3점)
    try:
        no_actual_as_daegu = True
        for p in profiles:
            if p.get("basis") == "actual" and p.get("region") == "대구":
                no_actual_as_daegu = False
            if "대구 실제" in (p.get("note") or "") and p.get("basis") != "actual":
                pass
            elif "대구 실제 단가" in (p.get("note") or ""):
                no_actual_as_daegu = False

        all_basis_valid = all(
            p.get("basis") in ("reference", "actual", "input", "estimated", "mock")
            for p in profiles
        )
        all_region_explicit = all(p.get("region") for p in profiles)

        ok = no_actual_as_daegu and all_basis_valid and all_region_explicit
        checks.append({
            "name": "비용 프로필 basis 구분",
            "passed": ok,
            "detail": (
                f"대구 실제 단가 오표기 {'없음' if no_actual_as_daegu else '있음'}, "
                f"basis 유효 {'모두' if all_basis_valid else '일부 무효'}, "
                f"지역 명시 {'모두' if all_region_explicit else '일부 누락'}"
            ),
            "points": 3 if ok else 0,
        })
        if ok:
            score += 3
        if not no_actual_as_daegu:
            mandatory_fails.append("unverified_cost_as_actual")
    except Exception as e:
        checks.append({"name": "비용 프로필 basis 구분", "passed": False, "detail": str(e), "points": 0})

    # 3. 4-way 비교 공정성 (4점)
    try:
        from ml.engine import optimize_budget

        candidates = _make_test_candidates(10)
        budget = 3_000_000
        weights = {"safety": 0.5, "road": 0.5, "equity": 0.1}

        result = optimize_budget(
            candidates=candidates,
            budget_won=budget,
            weights=weights,
            include_baselines=True,
        )

        bl = result.get("baseline_comparison", {})
        baselines = bl.get("baselines", {})
        has_all_3 = {"receipt_order", "count_order", "risk_order"}.issubset(baselines.keys())

        same_budget = True
        for name, bl_data in baselines.items():
            if bl_data["total_cost_won"] > budget:
                same_budget = False

        cf_data = bl.get("cityflow", {})
        cf_cost = cf_data.get("total_cost_won", 0)
        if cf_cost > budget:
            same_budget = False

        all_use_same_candidates = True
        cf_possible = {c["id"] for c in candidates if c.get("total_project_cost_won") and c["total_project_cost_won"] > 0}
        for name, bl_data in baselines.items():
            bl_ids = set(bl_data.get("selected_ids", []))
            if not bl_ids.issubset(cf_possible):
                all_use_same_candidates = False

        ok = has_all_3 and same_budget and all_use_same_candidates
        checks.append({
            "name": "4-way 비교 공정성",
            "passed": ok,
            "detail": (
                f"3개 기준선 {'모두 있음' if has_all_3 else '누락'}, "
                f"예산 준수 {'예' if same_budget else '아니오'}, "
                f"동일 후보 풀 {'예' if all_use_same_candidates else '아니오'}"
            ),
            "points": 4 if ok else 0,
        })
        if ok:
            score += 4
    except Exception as e:
        checks.append({"name": "4-way 비교 공정성", "passed": False, "detail": str(e), "points": 0})

    # 4. 예산 시나리오 커버리지 (3점)
    try:
        scenarios = refs.get("budget_scenarios", {}).get("scenarios", [])
        budgets = [s["budget_won"] for s in scenarios]
        has_small = any(b <= 10_000_000 for b in budgets)
        has_medium = any(30_000_000 <= b <= 50_000_000 for b in budgets)
        has_large = any(b >= 100_000_000 for b in budgets)

        expected_budgets = [5_000_000, 10_000_000, 30_000_000, 50_000_000, 100_000_000, 300_000_000]
        ok = has_small and has_medium and has_large and budgets == expected_budgets
        artifacts = PROJECT_ROOT / "data-raw/phase-2.0-local"
        for name in ("phase2-historical-results.json", "phase2-be2-results.json"):
            path = artifacts / name
            if not path.is_file():
                not_verified.append(f"{name} 실데이터 결과 재현 파일 미확인")
                continue
            observed = json.loads(path.read_text(encoding="utf-8"))["budget_experiments"]
            methods = {"cityflow", "receipt_order", "count_order", "risk_order"}
            ok = ok and [entry["budget_won"] for entry in observed] == expected_budgets and all(
                entry["status"] in ("optimal", "feasible") and set(entry["metrics"]) == methods
                and all(row["spent_won"] + row["remaining_won"] == entry["budget_won"]
                        and row["remaining_won"] >= 0 for row in entry["metrics"].values())
                for entry in observed
            )
        checks.append({
            "name": "예산 시나리오 커버리지",
            "passed": ok,
            "detail": (
                f"시나리오 {len(scenarios)}개: "
                f"소규모 {'있음' if has_small else '없음'}, "
                f"중규모 {'있음' if has_medium else '없음'}, "
                f"대규모 {'있음' if has_large else '없음'}"
            ),
            "points": 3 if ok else 0,
        })
        if ok:
            score += 3
    except Exception as e:
        checks.append({"name": "예산 시나리오 커버리지", "passed": False, "detail": str(e), "points": 0})

    # 5. 민감도 분석 실행 (3점)
    try:
        from ml.engine.sensitivity import run_sensitivity

        candidates = _make_test_candidates(2)
        candidates[0].update(total_project_cost_won=1_000_000, weighted_benefit_won=900_000, sector="safety")
        candidates[1].update(total_project_cost_won=600_000, weighted_benefit_won=400_000, sector="road")
        result = run_sensitivity(
            candidates=candidates, base_budget_won=1_300_000,
            base_weights={"safety": 0.5, "road": 0.5, "equity": 0.1},
            cost_variations_pct=[10, 20, 30],
            weight_presets=[{"name": "도로", "safety": 0.1, "road": 0.9, "equity": 0.1}],
        )
        cost_cases = {row["cost_factor"]: (row["status"], row["spent_won"], row["selected_count"])
                      for row in result["cost_sensitivity"]}
        expected = {0.7: (1_120_000, 2), 0.8: (1_280_000, 2), 0.9: (900_000, 1),
                    1.1: (1_100_000, 1), 1.2: (1_200_000, 1), 1.3: (1_300_000, 1)}
        has_base = result["base_result"]["spent_won"] == 1_000_000
        has_cost = set(cost_cases) == set(expected) and all(
            cost_cases[factor] == ("optimal", *values) for factor, values in expected.items()
        )
        has_weight = len(result["weight_sensitivity"]) == 1 and result["weight_sensitivity"][0]["spent_won"] == 600_000
        has_summary = result["summary"]["selection_stable"] is False
        ok = has_base and has_cost and has_weight and has_summary
        checks.append({
            "name": "민감도 분석 실행",
            "passed": ok,
            "detail": (
                f"기본 결과 {'있음' if has_base else '없음'}, "
                f"비용 민감도 {len(result.get('cost_sensitivity', []))}건, "
                f"가중치 민감도 {len(result.get('weight_sensitivity', []))}건, "
                f"요약 {'있음' if has_summary else '없음'}"
            ),
            "points": 3 if ok else 0,
        })
        if ok:
            score += 3
    except Exception as e:
        checks.append({"name": "민감도 분석 실행", "passed": False, "detail": str(e), "points": 0})

    # 6. CityFlow 열세 기록 (4점)
    try:
        from ml.engine.experiment import _analyze_comparison, _generate_findings

        cases = {
            "cityflow_wins": (500_000, 300_000, 400_000, 350_000, True),
            "baseline_wins": (400_000, 300_000, 500_000, 350_000, False),
            "cityflow_wins_efficiency": (500_000, 300_000, 500_000, 350_000, True),
            "baseline_wins_efficiency": (500_000, 350_000, 500_000, 300_000, False),
            "tie": (500_000, 300_000, 500_000, 300_000, False),
        }
        tested = []
        for expected, (cf_benefit, cf_cost, bl_benefit, bl_cost, won) in cases.items():
            analysis = _analyze_comparison({"baseline_comparison": {
                "cityflow": {"total_benefit_won": cf_benefit, "total_cost_won": cf_cost, "count": 1},
                "baselines": {"count_order": {"total_benefit_won": bl_benefit,
                                             "total_cost_won": bl_cost, "count": 1}},
            }})
            row = analysis["count_order"]
            if (row["outcome"] == expected and row["cityflow_wins"] is won
                    and row["benefit_diff_won"] == cf_benefit - bl_benefit
                    and row["cost_diff_won"] == cf_cost - bl_cost):
                tested.append({"status": "optimal", "budget_label": expected,
                               "comparison_analysis": analysis})
        kinds = {row["type"] for row in _generate_findings(tested, {})}
        ok = len(tested) == len(cases) and {
            "cityflow_underperform", "cityflow_cost_efficiency", "baseline_cost_efficiency"
        } <= kinds
        checks.append({"name": "CityFlow 열세 기록", "passed": ok,
                       "detail": f"판정과 차이 검산 {len(tested)}/{len(cases)}", "points": 4 if ok else 0})
        if ok:
            score += 4
    except Exception as e:
        checks.append({"name": "CityFlow 열세 기록", "passed": False, "detail": str(e), "points": 0})

    return {
        "score": score,
        "max_score": 20,
        "checks": checks,
        "mandatory_fails": mandatory_fails,
        "not_verified": not_verified,
    }


def _make_test_candidates(n: int) -> list[dict]:
    import random
    random.seed(42)
    candidates = []
    for i in range(n):
        cost = random.randint(200_000, 800_000)
        benefit = random.randint(100_000, 600_000)
        candidates.append({
            "id": f"D-{i+1:03d}",
            "type": "D",
            "name": f"테스트 군집 {i+1}",
            "total_project_cost_won": cost,
            "weighted_benefit_won": benefit,
            "sector": "road",
            "risk_score": round(random.random(), 4),
            "method": "rule",
            "record_count": random.randint(1, 20),
            "earliest_receipt_date": f"2025-{random.randint(1,12):02d}-{random.randint(1,28):02d}",
        })
    return candidates


def _make_disadvantaged_candidates() -> list[dict]:
    """CityFlow가 단순 건수순보다 불리할 수 있는 후보 세트."""
    return [
        {
            "id": "D-001", "type": "D", "name": "고건수 저비용",
            "total_project_cost_won": 300_000,
            "weighted_benefit_won": 100_000,
            "sector": "road", "risk_score": 0.3, "method": "rule",
            "record_count": 15,
            "earliest_receipt_date": "2025-02-01",
        },
        {
            "id": "D-002", "type": "D", "name": "저건수 고편익",
            "total_project_cost_won": 500_000,
            "weighted_benefit_won": 400_000,
            "sector": "road", "risk_score": 0.7, "method": "rule",
            "record_count": 3,
            "earliest_receipt_date": "2025-06-01",
        },
        {
            "id": "D-003", "type": "D", "name": "중건수 중비용",
            "total_project_cost_won": 400_000,
            "weighted_benefit_won": 200_000,
            "sector": "road", "risk_score": 0.5, "method": "rule",
            "record_count": 10,
            "earliest_receipt_date": "2025-03-01",
        },
    ]
