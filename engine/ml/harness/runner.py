"""
CityFlow AI 평가 하네스 — CLI 실행기.

사용법:
    python -m ml.harness.runner                    # 전체 실행
    python -m ml.harness.runner --areas H01 H02    # 특정 영역만
    python -m ml.harness.runner --json             # JSON 출력
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ml.harness import (
    h01_data, h02_ml, h03_risk_cost, h04_budget, h05_report, h06_api,
    h07_phase2, h08_integration, h09_cost_scenarios, h10_weights, h11_report_llm, h12_phase43_cost,
)

AREA_MODULES = {
    "H01": ("데이터 신뢰성", 25, h01_data),
    "H02": ("ML/앙상블", 25, h02_ml),
    "H03": ("위험/비용", 15, h03_risk_cost),
    "H04": ("예산 최적화", 20, h04_budget),
    "H05": ("행정 보고서", 10, h05_report),
    "H06": ("API 통합", 5, h06_api),
    "H07": ("Phase 2.0 비교실험", 20, h07_phase2),
    "H08": ("민원 상태·팀 통합", 20, h08_integration),
    "H09": ("근거별 비용과 위험 우선순위", 10, h09_cost_scenarios),
    "H10": ("정책 가중치 기본값·계산식", 8, h10_weights),
    "H11": ("생성형 보고서 검증·대체", 12, h11_report_llm),
    "H12": ("미처리 보수비 및 시연 비교", 12, h12_phase43_cost),
}

MANDATORY_FAIL_CONDITIONS = [
    "data_leakage",
    "train_eval_overlap",
    "budget_exceeded",
    "cost_benefit_error",
    "safety_measure_missing",
    "duplicate_facility",
    "unverified_cost_as_actual",
    "report_fabrication",
    "complaint_id_mismatch",
    "mock_data_confusion",
    "privacy_exposure",
    "model_artifact_mismatch",
]


def _git_sha() -> str:
    import subprocess
    manifest = PROJECT_ROOT / "manifest.json"
    if manifest.is_file() and not (PROJECT_ROOT / ".git").exists():
        try:
            sha = json.loads(manifest.read_text(encoding="utf-8"))["source_tree_git_head"]
        except (OSError, ValueError, KeyError):
            return "unknown"
        return sha[:7] if isinstance(sha, str) else "unknown"
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=str(PROJECT_ROOT),
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def run_harness(
    areas: list[str] | None = None,
    config_path: str | None = None,
) -> dict[str, Any]:
    """하네스를 실행하고 결과를 반환한다."""
    run_id = f"RUN-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}"
    sha = _git_sha()
    t0 = time.monotonic()

    target_areas = list(dict.fromkeys(areas)) if areas else list(AREA_MODULES.keys())

    results: dict[str, Any] = {}
    mandatory_fails: list[str] = []
    total_score = 0
    total_max = 0
    not_verified: list[str] = []

    for area_id in target_areas:
        if area_id not in AREA_MODULES:
            results[area_id] = {"label": area_id, "score": 0, "max_score": 0, "checks": [],
                                "error": f"알 수 없는 영역: {area_id}"}
            continue

        label, max_score, module = AREA_MODULES[area_id]
        total_max += max_score

        try:
            area_result = module.evaluate(config_path=config_path)
        except Exception as e:
            area_result = {
                "score": 0,
                "max_score": max_score,
                "checks": [],
                "mandatory_fails": [],
                "not_verified": [f"{area_id} 실행 오류: {e}"],
            }

        area_score = max(0, min(area_result.get("score", 0), max_score))
        for check in area_result.get("checks", []):
            check.setdefault("status", "PASS" if check["passed"] else "FAIL")
            if check["status"] == "NOT_VERIFIED":
                area_result.setdefault("not_verified", []).append(check["name"])
        total_score += area_score

        for mf in area_result.get("mandatory_fails", []):
            if mf not in mandatory_fails:
                mandatory_fails.append(mf)

        not_verified.extend(area_result.get("not_verified", []))

        results[area_id] = {
            "label": label,
            "score": area_score,
            "max_score": max_score,
            "checks": area_result.get("checks", []),
            "mandatory_fails": area_result.get("mandatory_fails", []),
            "not_verified": area_result.get("not_verified", []),
        }

    if mandatory_fails or any(area.get("error") for area in results.values()):
        verdict = "BLOCKED"
    elif total_max == 0:
        verdict = "BLOCKED"
    elif not_verified:
        if total_score >= total_max * 0.8:
            verdict = "CONDITIONAL"
        elif total_score >= total_max * 0.6:
            verdict = "CONDITIONAL"
        else:
            verdict = "NEEDS_IMPROVEMENT"
    elif total_score >= total_max * 0.8:
        verdict = "APPROVED"
    elif total_score >= total_max * 0.6:
        verdict = "CONDITIONAL"
    else:
        verdict = "NEEDS_IMPROVEMENT"

    elapsed = round(time.monotonic() - t0, 2)

    return {
        "run_id": run_id,
        "git_sha": sha,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "elapsed_seconds": elapsed,
        "verdict": verdict,
        "score": {
            "total": total_score,
            "max": total_max,
            "percentage": round(total_score / total_max * 100, 1) if total_max > 0 else 0,
        },
        "disclaimer": (
            "이 점수는 하네스 체크 항목의 통과율이며 "
            "데이터의 실제 정확도나 신뢰 확률을 의미하지 않는다."
        ),
        "mandatory_fails": mandatory_fails,
        "not_verified": not_verified,
        "areas": results,
    }


def _format_markdown(result: dict[str, Any]) -> str:
    lines = [
        f"# CityFlow AI 평가 하네스 결과",
        f"",
        f"- **Run ID**: {result['run_id']}",
        f"- **Git SHA**: {result['git_sha']}",
        f"- **시각**: {result['timestamp']}",
        f"- **소요 시간**: {result['elapsed_seconds']}초",
        f"- **판정**: **{result['verdict']}**",
        f"- **점수**: {result['score']['total']}/{result['score']['max']} ({result['score']['percentage']}%)",
        f"",
        f"> {result['disclaimer']}",
        f"",
    ]

    if result["mandatory_fails"]:
        lines.append("## 필수 실패 조건 (BLOCKED)")
        for mf in result["mandatory_fails"]:
            lines.append(f"- {mf}")
        lines.append("")

    if result["not_verified"]:
        lines.append("## 미검증 항목 (NOT_VERIFIED)")
        for nv in result["not_verified"]:
            lines.append(f"- {nv}")
        lines.append("")

    lines.append("## 영역별 결과")
    lines.append("")
    lines.append("| 영역 | 이름 | 점수 | 만점 | 비율 |")
    lines.append("|---|---|---|---|---|")

    for area_id, area_data in result["areas"].items():
        label = area_data.get("label", area_id)
        score = area_data["score"]
        max_s = area_data["max_score"]
        pct = round(score / max_s * 100, 1) if max_s > 0 else 0
        lines.append(f"| {area_id} | {label} | {score} | {max_s} | {pct}% |")

    lines.append("")

    for area_id, area_data in result["areas"].items():
        label = area_data.get("label", area_id)
        lines.append(f"### {area_id} — {label} ({area_data['score']}/{area_data['max_score']})")
        lines.append("")
        for check in area_data.get("checks", []):
            status = check["status"]
            lines.append(f"- [{status}] {check.get('name', '?')}: {check.get('detail', '')}")
        if area_data.get("error"):
            lines.append(area_data["error"])
        if area_data.get("not_verified"):
            for nv in area_data["not_verified"]:
                lines.append(f"- [NOT_VERIFIED] {nv}")
        lines.append("")

    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="CityFlow AI 평가 하네스")
    parser.add_argument("--areas", nargs="+", help="실행할 영역 (H01-H12)")
    parser.add_argument("--json", action="store_true", help="JSON 출력")
    parser.add_argument("--config", default=None, help="설정 YAML 경로")
    parser.add_argument("--output", "-o", default=None, help="결과 파일 경로")
    args = parser.parse_args()

    result = run_harness(areas=args.areas, config_path=args.config)

    if args.json:
        import numpy as np

        class _Encoder(json.JSONEncoder):
            def default(self, o):
                if isinstance(o, (np.bool_,)):
                    return bool(o)
                if isinstance(o, (np.integer,)):
                    return int(o)
                if isinstance(o, (np.floating,)):
                    return float(o)
                return super().default(o)

        output = json.dumps(result, indent=2, ensure_ascii=False, cls=_Encoder)
    else:
        output = _format_markdown(result)

    if args.output:
        Path(args.output).parent.mkdir(parents=True, exist_ok=True)
        Path(args.output).write_text(output, encoding="utf-8")
        print(f"결과 저장: {args.output}")
    else:
        print(output)

    sys.exit(1 if result["verdict"] == "BLOCKED" else 0)


if __name__ == "__main__":
    main()
