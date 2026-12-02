"""
위험도 평가 엔진.

포트홀 군집의 재발 위험도를 산출한다.
모델이 없으면 규칙 기반(발생 건수·조기 재발·보수면적 가중합)으로 동작한다.
"""

from __future__ import annotations

import hashlib
import json
import math
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from ml.engine.config import load_config
from ml.engine.types import (
    BASIS_CALCULATED,
    BASIS_MOCK,
    METHOD_MODEL,
    METHOD_RULE,
    RISK_CRITICAL,
    RISK_HIGH,
    RISK_INSUFFICIENT_DATA,
    RISK_LEVEL_THRESHOLDS,
    RISK_LOW,
    RISK_MODERATE,
    EngineError,
)


def assess_risk(
    *,
    clusters: list[dict[str, Any]],
    model_path: str | None = None,
    config_path: str | None = None,
    prediction_date: str | None = None,
) -> dict[str, Any]:
    """
    포트홀 군집의 재발 위험도를 평가한다.

    Parameters
    ----------
    clusters : list[dict]
        PotholeCluster 형식의 딕셔너리 목록. 필수 필드:
        - id: str (예: "D-20250630-0042")
        - record_count: int (기간 내 발생 건수, >= 1)
        - recur_count: int (재발 건수, >= 0)
        - early_recur_count: int (30일 이내 조기 재발, >= 0)
        - repair_area_m2: float | None (보수면적 합, m²)
        - lat, lon: float (WGS84)
        선택 필드:
        - earliest_receipt_date: str | None (가장 오래된 접수일, YYYY-MM-DD)
        - last_completion_date: str | None (마지막 완료일)
        - crew_cutting_ratio: float | None (절삭조 비율, 0~1)
        - nearby_cluster_count: int | None (200m 반경 내 다른 군집 수)
        - lane_count: int | None
        - direction: str | None

    model_path : str | None
        학습된 모델 파일 경로. None이면 규칙 기반.

    config_path : str | None
        설정 YAML 경로. None이면 기본 설정.

    prediction_date : str | None
        예측 기준일 (YYYY-MM-DD).

    Returns
    -------
    dict
        {
            "items": [{
                "cluster_id": str,
                "risk_score": float (0~1),
                "risk_rank": int (1부터),
                "method": "model" | "rule",
                "components": {
                    "count_score": float,
                    "recur_score": float,
                    "area_score": float,
                    "early_recur_score": float,
                },
                "warnings": [str],
            }, ...],
            "metadata": {
                "prediction_date": str | None,
                "method": "model" | "rule",
                "model_version": str | None,
                "config_hash": str,
                "cluster_count": int,
                "source_ids": [str],
            },
        }

    Raises
    ------
    ml.engine.types.EngineError
        내부 오류 (BE1 → HTTP 500).
    """
    cfg = load_config(config_path)
    method = METHOD_MODEL if model_path else METHOD_RULE

    if not clusters:
        return _empty_result(prediction_date, method, cfg)

    global_warnings: list[str] = []
    if len(clusters) == 1 and method == METHOD_RULE:
        global_warnings.append(
            "군집 1개만 입력됨 — 전체 입력이 유효하면 상대 정규화로 risk_score=0.5. "
            "동일 분석 범위의 전체 군집을 한 번에 입력해야 정확한 상대 순위가 산출된다."
        )

    if method == METHOD_MODEL:
        clusters_with_date = [
            {**c, "prediction_date": prediction_date} for c in clusters
        ]
        scored = _model_score(clusters_with_date, model_path, cfg)
    else:
        scored = _rule_score(clusters, cfg)

    scored.sort(key=lambda item: (
        item["risk_score"] is None,
        -item["risk_score"] if item["risk_score"] is not None else 0,
        item["cluster_id"],
    ))
    for rank, item in enumerate(scored, 1):
        item["risk_rank"] = rank
        _assign_risk_level(item, len(scored))

    config_hash = _config_hash(cfg)

    result = {
        "items": scored,
        "metadata": {
            "prediction_date": prediction_date,
            "method": method,
            "model_version": _load_model_version(model_path) if model_path else None,
            "config_hash": config_hash,
            "cluster_count": len(scored),
            "source_ids": ["S-01"],
            "score_type": "relative_priority",
            "score_description": (
                "0~1 범위의 상대적 보수 우선순위. "
                "0.0은 위험이 없다는 의미가 아니라 "
                "평가 대상 중 상대적으로 낮은 우선순위를 나타낸다."
            ),
            "level_criteria": {
                "critical": "score >= 0.8",
                "high": "score >= 0.6",
                "moderate": "score >= 0.3",
                "low": "score < 0.3",
                "insufficient_data": "핵심 입력 데이터 부족",
            },
            "level_criteria_source": "cityflow_demo_rule",
            "level_criteria_note": (
                "CityFlow 시연용 평가 규칙이다. "
                "공식 지침이 아니며 실제 공공기관의 법적 필수 보수 기준이라고 단정하지 않는다."
            ),
            "warnings": global_warnings,
        },
    }
    return result


def _empty_result(
    prediction_date: str | None, method: str, cfg: dict
) -> dict[str, Any]:
    return {
        "items": [],
        "metadata": {
            "prediction_date": prediction_date,
            "method": method,
            "model_version": None,
            "config_hash": _config_hash(cfg),
            "cluster_count": 0,
            "source_ids": [],
            "score_type": "relative_priority",
            "score_description": (
                "0~1 범위의 상대적 보수 우선순위. "
                "0.0은 위험이 없다는 의미가 아니라 "
                "평가 대상 중 상대적으로 낮은 우선순위를 나타낸다."
            ),
            "level_criteria": {
                "critical": "score >= 0.8",
                "high": "score >= 0.6",
                "moderate": "score >= 0.3",
                "low": "score < 0.3",
                "insufficient_data": "핵심 입력 데이터 부족",
            },
            "level_criteria_source": "cityflow_demo_rule",
            "level_criteria_note": (
                "CityFlow 시연용 평가 규칙이다. "
                "공식 지침이 아니며 실제 공공기관의 법적 필수 보수 기준이라고 단정하지 않는다."
            ),
            "warnings": [],
        },
    }


def _assign_risk_level(item: dict, total_count: int) -> None:
    """위험 등급, 필수 안전조치, 현장 확인 필요 여부를 판정한다."""
    score = item["risk_score"]
    data_quality = item.get("data_quality", "sufficient")

    if score is None or data_quality == "insufficient":
        item["risk_level"] = RISK_INSUFFICIENT_DATA
        item["must_include"] = False
        item["must_include_reason"] = None
        item["needs_field_check"] = True
        item["needs_field_check_reason"] = "데이터 부족으로 위험 평가 불가, 현장 확인 필요"
        item["risk_basis"] = "데이터 부족으로 평가 불가"
        return

    if score >= RISK_LEVEL_THRESHOLDS[RISK_CRITICAL]:
        level = RISK_CRITICAL
    elif score >= RISK_LEVEL_THRESHOLDS[RISK_HIGH]:
        level = RISK_HIGH
    elif score >= RISK_LEVEL_THRESHOLDS[RISK_MODERATE]:
        level = RISK_MODERATE
    else:
        level = RISK_LOW

    item["risk_level"] = level

    if level == RISK_CRITICAL:
        item["must_include"] = True
        item["must_include_reason"] = (
            "CityFlow 시연용 규칙: 상대 위험 점수 0.8 이상. "
            "실제 공공기관의 법적 필수 보수 대상이라고 단정하지 않는다."
        )
    else:
        item["must_include"] = False
        item["must_include_reason"] = None

    item["needs_field_check"] = data_quality == "limited" or level in (RISK_CRITICAL, RISK_HIGH)
    item["needs_field_check_reason"] = (
        f"위험 등급 {level}, 현장 상태 확인 권고"
        if item["needs_field_check"] else None
    )

    method = item.get("method", METHOD_RULE)
    components = item.get("components", {})
    if method == METHOD_MODEL:
        item["risk_basis"] = "ML 모델의 재발 우선순위 점수"
    elif components:
        top_factors = sorted(
            ((name, value) for name, value in components.items() if value is not None),
            key=lambda kv: kv[1], reverse=True
        )[:2]
        factor_desc = ", ".join(
            f"{k.replace('_score', '')} {v:.2f}" for k, v in top_factors
        )
        item["risk_basis"] = f"주요 요인: {factor_desc}"
    else:
        item["risk_basis"] = "규칙 기반 가중합"


def _rule_score(
    clusters: list[dict], cfg: dict
) -> list[dict[str, Any]]:
    """규칙 기반 위험 점수. 발생 건수·조기 재발·면적의 min-max 정규화 가중합."""
    if not clusters:
        return []

    fields = (
        ("record_count", "count_score", 0.30),
        ("recur_count", "recur_score", 0.30),
        ("early_recur_count", "early_recur_score", 0.25),
        ("repair_area_m2", "area_score", 0.15),
    )
    normalized = {}
    for field, component, _ in fields:
        values = [_first_float(c.get(field)) for c in clusters]
        finite = [value for value in values if math.isfinite(value) and value >= 0]
        lo, hi = (min(finite), max(finite)) if finite else (0.0, 0.0)
        normalized[component] = [
            None if not math.isfinite(v) or v < 0 else
            (0.5 if hi == lo else (v - lo) / (hi - lo))
            for v in values
        ]

    result = []
    for i, c in enumerate(clusters):
        components = {name: normalized[name][i] for _, name, _ in fields}
        missing = [field for field, name, _ in fields if components[name] is None]
        score = None
        if len(missing) < 2:
            score = round(sum(
                components[name] * weight
                for _, name, weight in fields if components[name] is not None
            ), 4)
        result.append({
            "cluster_id": c["id"],
            "risk_score": score,
            "risk_rank": 0,
            "method": METHOD_RULE,
            "components": {
                name: round(value, 4) if value is not None else None
                for name, value in components.items()
            },
            "data_quality": "sufficient" if not missing else ("limited" if len(missing) == 1 else "insufficient"),
            "warnings": [f"{'보수면적' if field == 'repair_area_m2' else field} 미확인 또는 유효하지 않음, 가중합 기여 0 적용"
                         for field in missing] if score is not None else ["핵심 입력 두 개 이상 미확인"],
        })
    return result


FEATURE_COLUMNS = (
    "record_count",
    "days_since_last_receipt",
    "days_since_last_completion",
    "area_mean",
    "area_max",
    "area_sum",
    "cutting_ratio",
    "internal_recur_count",
    "internal_early_recur",
    "lane_count",
    "is_bidirectional",
    "nearby_cluster_200m",
    "taas_accident_250m",
    "school_500m",
)


def _model_score(
    clusters: list[dict], model_path: str, cfg: dict
) -> list[dict[str, Any]]:
    """학습된 모델로 위험 점수를 산출한다."""
    import joblib

    path = Path(model_path)
    if not path.exists():
        raise EngineError(f"모델 파일 없음: {model_path}")

    pipeline = joblib.load(path)

    rows = []
    date_warnings = []
    for c in clusters:
        area = _first_float(c.get("repair_area_m2"))
        record_count = _first_float(c.get("record_count"))
        receipt = c.get("latest_receipt_date") or c.get("earliest_receipt_date")
        completion = c.get("last_completion_date")
        reference = c.get("prediction_date")
        receipt_days = _days_between(receipt, reference)
        completion_days = _days_between(completion, reference)
        date_warnings.append([
            f"{field}가 기준일과 맞지 않아 모델 결측 처리"
            for field, value, days in (("접수일", receipt, receipt_days), ("완료일", completion, completion_days))
            if value and reference and not math.isfinite(days)
        ])
        direction = c.get("direction") or ""
        area_mean_approx = (
            area / record_count if math.isfinite(area) and record_count > 0
            else np.nan
        )
        rows.append({
            "record_count": record_count,
            "days_since_last_receipt": receipt_days,
            "days_since_last_completion": completion_days,
            "area_mean": _first_float(c.get("repair_area_mean_m2"), area_mean_approx),
            "area_max": _first_float(c.get("repair_area_max_m2")),
            "area_sum": _first_float(area),
            "cutting_ratio": _first_float(c.get("crew_cutting_ratio")),
            "internal_recur_count": _first_float(c.get("recur_count")),
            "internal_early_recur": _first_float(c.get("early_recur_count")),
            "lane_count": _first_float(c.get("lane_count")),
            "is_bidirectional": 1 if "양" in str(direction) else 0,
            "nearby_cluster_200m": _first_float(c.get("nearby_cluster_count")),
            "taas_accident_250m": np.nan,
            "school_500m": np.nan,
        })

    x = pd.DataFrame(rows, columns=list(FEATURE_COLUMNS))
    proba = pipeline.predict_proba(x)[:, 1]

    result = []
    for i, c in enumerate(clusters):
        missing = [
            field for field in ("record_count", "repair_area_m2", "recur_count", "early_recur_count")
            if not math.isfinite(_first_float(c.get(field)))
        ]
        score = round(float(proba[i]), 4) if len(missing) < 2 and math.isfinite(proba[i]) else None
        data_quality = "insufficient" if score is None else ("limited" if missing else "sufficient")
        warnings = date_warnings[i] + [
            f"{'보수면적' if field == 'repair_area_m2' else field} 미확인, 모델 결측 처리"
            for field in missing
        ]

        result.append({
            "cluster_id": c["id"],
            "risk_score": score,
            "risk_rank": 0,
            "method": METHOD_MODEL,
            "components": {},
            "data_quality": data_quality,
            "warnings": warnings,
        })
    return result


def _first_float(*values: Any) -> float:
    """첫 번째 유한 수치를 반환한다."""
    for value in values:
        if value is not None and not isinstance(value, bool):
            try:
                numeric = float(value)
            except (ValueError, TypeError, OverflowError):
                continue
            if math.isfinite(numeric):
                return numeric
    return np.nan


def _days_between(date_str: str | None, ref_str: str | None) -> float:
    """두 날짜 문자열 사이의 일수를 계산한다. 어느 쪽이든 None이면 NaN."""
    if not date_str or not ref_str:
        return np.nan
    try:
        d = datetime.strptime(date_str, "%Y-%m-%d")
        r = datetime.strptime(ref_str, "%Y-%m-%d")
        days = (r - d).days
        if days < 0:
            return np.nan
        return days
    except (ValueError, TypeError):
        return np.nan


def _load_model_version(model_path: str | None) -> str | None:
    if model_path is None:
        return None
    path = Path(model_path)
    meta = path.with_suffix(".meta.json")
    if meta.exists():
        with open(meta, encoding="utf-8") as f:
            return json.load(f).get("version")
    return None


def _config_hash(cfg: dict) -> str:
    raw = json.dumps(cfg, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(raw.encode()).hexdigest()[:12]


