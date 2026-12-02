"""H01 — 데이터 신뢰성 평가 (25점).

검사 항목:
- 원본 데이터 존재 및 로드 가능 (3점)
- 필터링 통계 재현 (3점)
- 군집 ID 유일성 및 complaint_id 매핑 (3점)
- 좌표 범위 (대구 경계) (2점)
- 결측치 현황 보고 (2점)
- Playbook finite_report (2점)
- 학습/평가 기간 겹침 없음 (5점)
- TAAS 연도 필터 (2점)
- Mock 데이터 혼동 없음 (3점)
"""
from __future__ import annotations

import sys
from datetime import datetime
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

    # 1. 원본 데이터 로드 (3점)
    try:
        from ml.risk.preprocess import load_and_filter
        df, stats = load_and_filter(config_path)
        checks.append({
            "name": "원본 데이터 로드",
            "passed": True,
            "detail": f"필터 후 {stats['final']}건, 중복 제거 {stats['duplicates_removed']}건",
            "points": 3,
        })
        score += 3
    except Exception as e:
        checks.append({
            "name": "원본 데이터 로드",
            "passed": False,
            "detail": str(e),
            "points": 0,
        })
        return {"score": score, "max_score": 25, "checks": checks,
                "mandatory_fails": mandatory_fails, "not_verified": not_verified}

    # 2. 필터링 통계 재현 (3점)
    filtered = stats["after_status_filter"] - stats["duplicates_removed"] - stats["bad_coords_removed"]
    snapshot_ok = config_path is not None or stats["final"] == 7235
    if 0 < filtered == stats["final"] <= stats["after_status_filter"] <= stats["after_type_filter"] <= stats["raw"] and snapshot_ok:
        checks.append({
            "name": "필터링 통계 재현",
            "passed": True,
            "detail": f"단계별 집계 검산 후 최종 {filtered}건",
            "points": 3,
        })
        score += 3
    else:
        checks.append({
            "name": "필터링 통계 재현",
            "passed": False,
            "detail": "필터 및 중복 제거의 단계별 합계나 기존 스냅샷이 불일치",
            "points": 0,
        })

    # 3. complaint_id 유일성 (3점)
    if "complaint_id" in df.columns:
        n_unique = df["complaint_id"].nunique()
        is_unique = n_unique == len(df)
        checks.append({
            "name": "complaint_id 유일성",
            "passed": is_unique,
            "detail": f"유일값 {n_unique}/{len(df)}",
            "points": 3 if is_unique else 0,
        })
        if is_unique:
            score += 3
        else:
            mandatory_fails.append("complaint_id_mismatch")
    else:
        checks.append({
            "name": "complaint_id 유일성",
            "passed": False,
            "detail": "complaint_id 컬럼 없음",
            "points": 0,
        })
        mandatory_fails.append("complaint_id_mismatch")

    # 4. 좌표 범위 (2점)
    import numpy as np
    lat_ok = (df["위도"] >= 35.6).all() and (df["위도"] <= 36.3).all()
    lon_ok = (df["경도"] >= 128.3).all() and (df["경도"] <= 129.0).all()
    coord_ok = lat_ok and lon_ok
    checks.append({
        "name": "좌표 범위 (대구)",
        "passed": coord_ok,
        "detail": f"위도 [{df['위도'].min():.4f}, {df['위도'].max():.4f}], "
                  f"경도 [{df['경도'].min():.4f}, {df['경도'].max():.4f}]",
        "points": 2 if coord_ok else 0,
    })
    if coord_ok:
        score += 2

    # 5. 결측치 현황 (2점)
    import pandas as pd
    key_cols = ["접수일자", "완료일자", "위도", "경도"]
    missing = {c: int(df[c].isna().sum()) for c in key_cols if c in df.columns}
    critical_missing = missing.get("접수일자", 0) + missing.get("위도", 0) + missing.get("경도", 0)
    checks.append({
        "name": "핵심 필드 결측치",
        "passed": critical_missing == 0,
        "detail": f"결측: {missing}",
        "points": 2 if critical_missing == 0 else 0,
    })
    if critical_missing == 0:
        score += 2

    # 6. Playbook finite_report (2점)
    try:
        playbook = Path.home() / "Datasets" / "Competition_Playbook_v4"
        if str(playbook) not in sys.path:
            sys.path.insert(0, str(playbook))
        from competition_playbook.harness.data_quality import finite_report
        numeric_cols = df.select_dtypes(include="number").columns.tolist()
        report = finite_report(df, numeric_cols)
        inf_count = report["inf"]
        nan_count = report["nan"]
        no_inf = inf_count == 0
        checks.append({
            "name": "Playbook finite_report",
            "passed": no_inf,
            "detail": f"Inf={inf_count}, NaN={nan_count}",
            "points": 2 if no_inf else 0,
        })
        if no_inf:
            score += 2
    except Exception as e:
        checks.append({"name": "Playbook finite_report", "passed": False, "points": 0,
                       "status": "NOT_VERIFIED", "detail": str(e)})

    # 7. 학습/평가 기간 겹침 없음 (5점)
    from ml.engine.config import load_config
    cfg = load_config(config_path)
    temp = cfg.get("temporal", {})
    windows = {}
    for key in ("train_features", "train_labels", "eval_features", "eval_labels"):
        raw = temp.get(key)
        if not isinstance(raw, (list, tuple)) or len(raw) != 2:
            continue
        try:
            dates = [datetime.strptime(value, "%Y-%m") for value in raw]
        except (ValueError, TypeError):
            continue
        if [date.strftime("%Y-%m") for date in dates] == list(raw) and dates[0] <= dates[1]:
            windows[key] = dates
    has_windows = len(windows) == 4
    no_overlap = has_windows and (
        windows["train_features"][1] < windows["train_labels"][0]
        and windows["eval_features"][1] < windows["eval_labels"][0]
        and windows["train_labels"][1] < windows["eval_labels"][0]
    )
    if has_windows and not no_overlap:
        mandatory_fails.append("train_eval_overlap")
    checks.append({"name": "학습/평가 기간 겹침", "passed": no_overlap,
                   "status": "PASS" if no_overlap else ("FAIL" if has_windows else "NOT_VERIFIED"),
                   "detail": "학습·평가 피처와 라벨의 기간 순서 확인",
                   "points": 5 if no_overlap else 0})
    if no_overlap:
        score += 5

    # 8. TAAS 연도 필터 (2점)
    taas_year = temp.get("taas_max_query_year", None)
    taas_ok = taas_year is not None and taas_year <= 2023
    checks.append({
        "name": "TAAS 연도 필터",
        "passed": taas_ok,
        "detail": f"taas_max_query_year={taas_year}",
        "points": 2 if taas_ok else 0,
    })
    if taas_ok:
        score += 2

    # 9. Mock 데이터 혼동 없음 (3점)
    from ml.engine import estimate_cost

    fixture = [{"id": "D-QA", "repair_area_m2": 2.0, "recur_count": 1}]
    mock = estimate_cost(clusters=fixture, repave_cost_per_m2_won=100,
                         recurrence_reduction_rate=0.1, mock=True)
    estimated = estimate_cost(clusters=fixture, repave_cost_per_m2_won=100,
                              repave_rate_basis="estimated", unit_cost_source_ids=["FIXTURE-REFERENCE"])
    no_mock = (
        mock["metadata"]["input_data_basis"] == "mock"
        and mock["items"][0]["initial_repair_cost"]["basis"] == "mock"
        and mock["items"][0]["annual_recurrence_cost"]["basis"] == "mock"
        and estimated["items"][0]["initial_repair_cost"]["basis"] == "estimated"
    )
    checks.append({
        "name": "Mock 데이터 혼동",
        "passed": no_mock,
        "detail": "합성 입력과 근거 기반 추정의 비용 태그 구분 확인",
        "points": 3 if no_mock else 0,
    })
    if no_mock:
        score += 3
    else:
        mandatory_fails.append("mock_data_confusion")

    return {
        "score": score,
        "max_score": 25,
        "checks": checks,
        "mandatory_fails": mandatory_fails,
        "not_verified": not_verified,
    }
