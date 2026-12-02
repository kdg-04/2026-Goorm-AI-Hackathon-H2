"""Verify costs, scope constraints, and separate risk and monetary units."""

from __future__ import annotations

from typing import Any

from ml.engine.cost_scenarios import run_cost_scenarios


def evaluate(config_path: str | None = None) -> dict[str, Any]:
    clusters = [{"id": "D-QA", "complaint_ids": ["C-DONE", "C-OPEN"],
                 "record_count": 2, "recur_count": 0, "early_recur_count": 0,
                 "repair_area_m2": 15, "actual_repair_cost_won": 900_000}]
    complaints = [{"complaint_id": "C-DONE", "status": "COMPLETED", "repair_area_m2": 15},
                  {"complaint_id": "C-OPEN", "status": "PENDING", "repair_area_m2": None}]
    evidence = {"D-QA": {"complaint_ids": ["C-OPEN"], "method": "patch", "source_ids": ["survey"],
                        "repair_area_min_m2": 1, "repair_area_max_m2": 2}}
    input_cost = {"unit": "per_repair", "unit_cost_won": 40_000, "source_ids": ["officer"],
                  "method": "patch", "min_area_m2": 0.5, "max_area_m2": 3}
    inputs = {"clusters": clusters, "complaints": complaints, "budgets_won": [200_000],
              "config_path": config_path}
    scenarios = run_cost_scenarios(**inputs, work_evidence=evidence, input_cost=input_cost)["scenarios"]
    missing = run_cost_scenarios(**inputs, must_include=["D-QA"])["scenarios"]
    checks = []
    mandatory = set()

    def record(name: str, passed: bool, failure: str | None = None) -> None:
        checks.append({"name": name, "passed": passed, "points": 2 if passed else 0})
        if not passed and failure:
            mandatory.add(failure)

    record("과거 지출과 현재 확인 비용 분리", scenarios["actual"]["applicability"]["cost_known_count"] == 0,
           "unverified_cost_as_actual")
    record("공식 공정 일부와 전체 비용 분리", scenarios["official_estimated"]["applicability"]["cost_known_count"] == 0,
           "unverified_cost_as_actual")
    plan = scenarios["input"]["budgets"][0]
    record("확인된 범위의 정액 적용", plan["plans"].get("cityflow", {}).get("spent_won") == 40_000,
           "cost_benefit_error")
    record("가상 비용과 미확인 편익 분리", scenarios["mock"]["simulation"] is True
           and len(plan["plans"]) == 4 and all(row["monetary_benefit_won"] is None
               and row["selected_facilities"] == 1 and row["selected_unresolved_complaints"] == 1
               for row in plan["plans"].values()), "mock_data_confusion")
    required = missing["actual"]["budgets"][0]
    record("미확인 필수 비용 계산 중단", required["status"] == "unknown" and bool(required["unresolved_must_include"]),
           "safety_measure_missing")
    return {"score": sum(row["points"] for row in checks), "max_score": 10, "checks": checks,
            "mandatory_fails": sorted(mandatory), "not_verified": []}
