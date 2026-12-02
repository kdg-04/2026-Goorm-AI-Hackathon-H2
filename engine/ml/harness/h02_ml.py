"""H02 — ML/앙상블 평가 (25점).

검사 항목:
- 모델 파일 존재 및 로드 (3점)
- Champion 레지스트리 등록 (2점)
- Spatial Block CV 적용 확인 (3점)
- 데이터 누수 검사 (5점)
- OOF 지표 임계값 (3점)
- Eval 지표 — 베이스라인 대비 개선 (3점)
- 앙상블 평가 기록 (3점)
- Train-serve 피처 일치 (3점)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def evaluate(config_path: str | None = None) -> dict[str, Any]:
    checks: list[dict] = []
    mandatory_fails: list[str] = []
    not_verified: list[str] = []
    score = 0

    model_path = PROJECT_ROOT / "ml" / "models" / "recurrence_model.joblib"
    train_result_path = PROJECT_ROOT / "ml" / "risk" / "train_result.json"
    ensemble_result_path = PROJECT_ROOT / "ml" / "risk" / "ensemble_result.json"

    from hashlib import file_digest
    from ml.harness.registry import get_champion
    champion = get_champion()
    expected_hash = (champion or {}).get("model_sha256")

    # 1. 모델 파일 로드 (3점)
    try:
        import joblib
        if expected_hash is None:
            not_verified.append("Champion 모델 SHA-256 미등록")
        else:
            with model_path.open("rb") as stream:
                observed_hash = file_digest(stream, "sha256").hexdigest()
            if observed_hash != expected_hash:
                mandatory_fails.append("model_artifact_mismatch")
                raise ValueError("Champion 모델 SHA-256 불일치")
        pipeline = joblib.load(model_path)
        checks.append({
            "name": "모델 파일 로드",
            "passed": True,
            "detail": f"파이프라인 {len(pipeline.steps)}단계, 등록 해시 {'검증' if expected_hash else '미확인'}",
            "points": 3,
        })
        score += 3
    except Exception as e:
        checks.append({
            "name": "모델 파일 로드",
            "passed": False,
            "detail": str(e),
            "points": 0,
        })

    # 2. Champion 레지스트리 (2점)
    if champion is not None:
        checks.append({
            "name": "Champion 레지스트리",
            "passed": True,
            "detail": f"{champion['model_name']}, 등록일 {champion.get('registered_at', '?')}",
            "points": 2,
        })
        score += 2
    else:
        checks.append({
            "name": "Champion 레지스트리",
            "passed": False,
            "detail": "Champion 미등록",
            "points": 0,
        })

    # 3. Spatial Block CV 적용 (3점)
    if train_result_path.exists():
        with open(train_result_path, encoding="utf-8") as f:
            tr = json.load(f)
        cv_method = tr.get("cv", {}).get("method", "unknown")
        fallback = tr.get("cv", {}).get("fallback_reason")
        is_spatial = cv_method == "spatial_block_cv" and fallback is None
        checks.append({
            "name": "Spatial Block CV",
            "passed": is_spatial,
            "detail": f"method={cv_method}, fallback={fallback}",
            "points": 3 if is_spatial else 0,
        })
        if is_spatial:
            score += 3
    else:
        not_verified.append("train_result.json 없음 — CV 확인 불가")

    # 4. 데이터 누수 검사 (5점)
    leakage_found = False
    if train_result_path.exists():
        with open(train_result_path, encoding="utf-8") as f:
            tr = json.load(f)
        cutoff = tr.get("completion_at_or_after_cutoff", {})
        train_leak = cutoff.get("train")
        eval_leak = cutoff.get("eval")
        counts_present = all(type(count) is int and count >= 0 for count in (train_leak, eval_leak))
        leakage_found = counts_present and (train_leak > 0 or eval_leak > 0)
        cutoff_ok = counts_present and not leakage_found
        if not tr.get("git_sha"):
            not_verified.append("기존 학습 결과의 생성 커밋이 별도 기록되어 있지 않음")
        checks.append({
            "name": "데이터 누수 (completion cutoff)",
            "passed": cutoff_ok,
            "status": "PASS" if cutoff_ok else ("FAIL" if leakage_found else "NOT_VERIFIED"),
            "detail": f"train={train_leak}, eval={eval_leak}",
            "points": 5 if cutoff_ok else 0,
        })
        if cutoff_ok:
            score += 5
        elif leakage_found:
            mandatory_fails.append("data_leakage")
    else:
        not_verified.append("데이터 누수 검사 — train_result.json 없음")

    # 5. OOF 지표 임계값 (3점)
    if train_result_path.exists():
        with open(train_result_path, encoding="utf-8") as f:
            tr = json.load(f)
        selected = tr.get("selected_model", "")
        oof = tr.get("cv", {}).get("oof_metrics", {}).get(selected, {})
        auroc = oof.get("auroc", 0)
        p20 = oof.get("precision_at_20", 0)
        thresholds_met = auroc >= 0.60 and p20 >= 0.70
        checks.append({
            "name": "OOF 지표 임계값",
            "passed": thresholds_met,
            "detail": f"AUROC={auroc:.4f} (≥0.60), P@20={p20:.2f} (≥0.70)",
            "points": 3 if thresholds_met else 0,
        })
        if thresholds_met:
            score += 3
    else:
        not_verified.append("OOF 지표 — train_result.json 없음")

    # 6. Eval 베이스라인 대비 개선 (3점)
    if train_result_path.exists():
        with open(train_result_path, encoding="utf-8") as f:
            tr = json.load(f)
        eval_m = tr.get("evaluation", {}).get("model", {})
        eval_b = tr.get("evaluation", {}).get("record_count_baseline", {})
        model_ap = eval_m.get("ap", 0)
        base_ap = eval_b.get("ap", 0)
        improved = model_ap > base_ap
        checks.append({
            "name": "Eval 베이스라인 개선 (AP)",
            "passed": improved,
            "detail": f"모델 AP={model_ap:.4f} vs 베이스라인 AP={base_ap:.4f}",
            "points": 3 if improved else 1,
        })
        score += 3 if improved else 1
    else:
        not_verified.append("Eval 비교 — train_result.json 없음")

    # 7. 앙상블 평가 기록 (3점)
    if ensemble_result_path.exists():
        with open(ensemble_result_path, encoding="utf-8") as f:
            ens = json.load(f)
        gate = ens.get("complexity_gate", {})
        bootstrap = ens.get("paired_bootstrap", {})
        decision = ens.get("decision", "unknown")
        has_records = gate and bootstrap and decision != "unknown"
        checks.append({
            "name": "앙상블 평가 기록",
            "passed": has_records,
            "detail": (f"gate approved={gate.get('approved')}, "
                      f"bootstrap verdict={bootstrap.get('verdict')}, "
                      f"decision={decision}"),
            "points": 3 if has_records else 0,
        })
        if has_records:
            score += 3
    else:
        not_verified.append("앙상블 결과 파일 없음")

    # 8. Train-serve 피처 일치 (3점)
    try:
        from ml.engine.risk import FEATURE_COLUMNS
        if train_result_path.exists():
            with open(train_result_path, encoding="utf-8") as f:
                tr = json.load(f)
            train_features = tr.get("feature_columns", [])
            serve_features = list(FEATURE_COLUMNS)
            match = train_features == serve_features
            checks.append({
                "name": "Train-serve 피처 일치",
                "passed": match,
                "detail": f"학습 {len(train_features)}개 vs 추론 {len(serve_features)}개",
                "points": 3 if match else 0,
            })
            if match:
                score += 3
        else:
            not_verified.append("피처 일치 — train_result.json 없음")
    except Exception as e:
        not_verified.append(f"피처 일치 검사 실패: {e}")

    return {
        "score": score,
        "max_score": 25,
        "checks": checks,
        "mandatory_fails": mandatory_fails,
        "not_verified": not_verified,
    }
