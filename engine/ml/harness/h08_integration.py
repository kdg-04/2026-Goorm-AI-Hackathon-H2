"""Integration checks for live complaint status, costs and comparison parity."""

from __future__ import annotations

from pathlib import Path
import os
import subprocess
import sys
from typing import Any

from ml.engine import build_candidates, compare_baselines, optimize_budget


def evaluate(config_path: str | None = None) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []
    failures: set[str] = set()

    def record(name: str, passed: bool, mandatory: str | None = None) -> None:
        checks.append({"name": name, "passed": passed, "points": 2 if passed else 0})
        if not passed and mandatory:
            failures.add(mandatory)

    weights = {"road": 1.0, "safety": 0.0}
    clusters = [
        {"id": cid, "complaint_ids": ids, "record_count": 12, "recur_count": 2,
         "early_recur_count": 1, "repair_area_m2": 50.0, "earliest_receipt_date": date}
        for cid, ids, date in (
            ("D-001", ["C-001"], "2025-01-01"),
            ("D-002", ["C-001", "C-002", "C-002", "C-009"], "2025-02-01"),
            ("D-003", ["C-002", "C-003"], "2025-03-01"),
            ("D-004", ["C-010"], "2025-04-01"),
        )
    ]
    statuses = {"C-001": "COMPLETED", "C-002": "PENDING", "C-003": "IN_PROGRESS"}
    areas = {"C-001": 40.0, "C-002": 2.0, "C-003": 3.0, "C-009": 20.0}

    def rebuild(live_statuses: dict[str, str]) -> dict[str, Any]:
        return build_candidates(clusters=clusters, weights=weights, config_path=config_path,
                                repave_cost_per_m2_won=100, recurrence_reduction_rate=0.1,
                                complaint_statuses=live_statuses,
                                complaint_repair_areas_m2=areas)

    candidate_result = rebuild(statuses)
    candidates = candidate_result["candidates"]
    lookup = {row["id"]: row for row in candidates}
    partial = lookup["D-002"]
    open_group = lookup["D-003"]
    record("전체 완료 후보 제외", "D-001" not in lookup, "complaint_id_mismatch")
    record("일부 완료·미처리·미확인 구분", partial["completion_status"] == "partial"
           and partial["completed_complaint_ids"] == ["C-001"]
           and partial["unresolved_complaint_ids"] == ["C-002"]
           and partial["unknown_complaint_ids"] == ["C-009"]
           and partial["complaint_ids"] == clusters[1]["complaint_ids"]
           and open_group["unresolved_complaint_ids"] == ["C-002", "C-003"], "complaint_id_mismatch")
    record("미처리 면적만 신규 비용에 반영", partial["total_project_cost_won"] == 200
           and open_group["total_project_cost_won"] == 500, "cost_benefit_error")
    refreshed = rebuild({**statuses, "C-002": "COMPLETED", "C-009": "COMPLETED"})
    record("최신 상태로 후보 재구성", "D-002" not in {row["id"] for row in refreshed["candidates"]}
           and len(refreshed["risk_assessment"]["items"]) == len(clusters), "complaint_id_mismatch")

    result = optimize_budget(candidates=candidates, budget_won=700, weights=weights,
                             must_include=["D-002"])
    comparison = result["baseline_comparison"]
    comparisons = [comparison["cityflow"], *comparison["baselines"].values()]
    record("기준선과 최적화에 동일 후보·필수·예산 적용",
           len(comparisons) == 4 and all(set(row["selected_ids"]) == {"D-002", "D-003"}
                                        and row["total_cost_won"] == 700 for row in comparisons),
           "safety_measure_missing")
    record("시설과 고유 미처리 민원 수 분리", all(
        row["complaint_summary"]["selected_facility_count"] == 2
        and row["complaint_summary"]["selected_unresolved_complaint_ids"] == ["C-002", "C-003"]
        and row["complaint_summary"]["selected_unknown_complaint_ids"] == ["C-009"]
        for row in comparisons), "complaint_id_mismatch")

    legacy = compare_baselines(
        optimize_result={"budget": {"input_won": 30, "spent_won": 0}, "selected": []},
        candidates=[{"id": "D-0", "total_project_cost_won": 10, "weighted_benefit_won": 0},
                    {"id": "D-N", "total_project_cost_won": 10, "weighted_benefit_won": None}],
    )["baselines"]["receipt_order"]
    record("확인된 편익 0과 미확인 편익 구분", legacy["benefit_known_count"] == 1
           and legacy["benefit_unknown_count"] == 1 and legacy["benefit_complete"] is False
           and bool(legacy["benefit_incomplete_reason"]), "cost_benefit_error")

    root = Path(__file__).resolve().parents[2]
    original = "data-raw/datagokr/대구_포트홀_2025_원본.csv"
    tracked = subprocess.run(["git", "ls-files", "--", original], cwd=root,
                             capture_output=True, text=True, check=True)
    ignored = subprocess.run(["git", "check-ignore", "--", original], cwd=root,
                             capture_output=True, check=False)
    record("개인정보 원본 Git 추적 제외", not tracked.stdout.strip() and ignored.returncode == 0,
           "privacy_exposure")
    package_dir = os.environ.get("CITYFLOW_INTEGRATION_PACKAGE")
    if package_dir is None:
        for name in ("통합 패키지 파일 범위", "원본 없는 독립 패키지 실행"):
            checks.append({"name": name, "status": "NOT_VERIFIED", "passed": False,
                           "points": 0, "detail": "CITYFLOW_INTEGRATION_PACKAGE 미지정"})
    else:
        from scripts.build_be1_integration import PACKAGE_FILES, RUNTIME

        package = Path(package_dir).resolve()
        expected = set(RUNTIME) | PACKAGE_FILES
        packaged_paths = [path for path in package.rglob("*") if path.is_file() or path.is_symlink()]
        record("통합 패키지 파일 범위", not any(p.is_symlink() for p in packaged_paths)
               and {str(p.relative_to(package)) for p in packaged_paths} == expected,
               "privacy_exposure")
        if expected == {str(p.relative_to(package)) for p in packaged_paths}:
            execution = subprocess.run([sys.executable, "-B", "-P", "smoke.py"], cwd=package,
                                       env={"PYTHONPATH": str(package), "PATH": os.defpath,
                                            "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1"},
                                       capture_output=True, text=True, timeout=60, check=False)
            record("원본 없는 독립 패키지 실행", execution.returncode == 0)
        else:
            record("원본 없는 독립 패키지 실행", False)
    return {"score": sum(row["points"] for row in checks), "max_score": 20,
            "checks": checks, "mandatory_fails": sorted(failures), "not_verified": []}
