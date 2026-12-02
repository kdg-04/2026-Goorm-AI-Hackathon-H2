"""팀장 엔진 어댑터 — 엔진 import 성공 시 실제 호출, 실패 시 stub fallback.

환경변수 CITYFLOW_DATA_DIR → DATA 저장소 루트를 sys.path에 추가 후 import.
엔진 없거나 import 실패 → stub 모듈의 함수를 그대로 사용 (_stub=True 유지).
"""
from __future__ import annotations

import json
import logging
import os
import sys
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

_engine = None
_engine_errors: tuple[type, ...] = ()
_using_stub = True

_data_dir = os.environ.get("CITYFLOW_DATA_DIR")
_resolve_weights_fn = None
_get_default_weights_fn = None

if _data_dir:
    sys.path.insert(0, _data_dir)
    try:
        from ml.engine import (  # type: ignore[import-untyped]
            assess_risk as _assess_risk,
            build_candidates as _build_candidates,
            compare_baselines as _compare_baselines,
            estimate_cost as _estimate_cost,
            generate_report as _generate_report,
            optimize_budget as _optimize_budget,
            run_cost_scenarios as _run_cost_scenarios,
            run_phase43_cost_scenarios as _run_phase43_cost_scenarios,
        )
        from ml.engine.types import EngineError, ValidationError as EngineValidationError  # type: ignore[import-untyped]
        from ml.engine.config import resolve_weights as _rw, get_default_weights as _gdw  # type: ignore[import-untyped]

        _engine = {
            "assess_risk": _assess_risk,
            "build_candidates": _build_candidates,
            "estimate_cost": _estimate_cost,
            "optimize_budget": _optimize_budget,
            "compare_baselines": _compare_baselines,
            "generate_report": _generate_report,
            "run_cost_scenarios": _run_cost_scenarios,
            "run_phase43_cost_scenarios": _run_phase43_cost_scenarios,
        }
        _engine_errors = (EngineError, EngineValidationError)
        _resolve_weights_fn = _rw
        _get_default_weights_fn = _gdw
        _using_stub = False
        logger.info("팀장 엔진 로드 성공: %s", _data_dir)
    except Exception:
        logger.warning("팀장 엔진 import 실패 — stub fallback", exc_info=True)

if _using_stub:
    from app.engine import stub as _stub


def is_stub() -> bool:
    return _using_stub


# --- weights 로딩: 엔진 resolve_weights → 엔진 기본값 사용 ---


def load_weights(weights: dict[str, float] | None = None) -> tuple[dict[str, float], str]:
    """weights를 해결한다. (weights_dict, source_string)을 반환."""
    if weights:
        if _resolve_weights_fn:
            return _resolve_weights_fn(weights), "request"
        return weights, "request"
    if _resolve_weights_fn:
        return _resolve_weights_fn(None), "engine_default"
    if _get_default_weights_fn:
        return _get_default_weights_fn(), "engine_default"
    return {"safety": 0.5, "road": 0.5, "equity": 0.1}, "fallback"


# --- 군집 파일 로더 (항목 7) ---

_engine_data_dir = os.environ.get("CITYFLOW_ENGINE_DATA_DIR")

# --- 모델 경로 ---

_engine_model_path: str | None = os.environ.get("CITYFLOW_ENGINE_MODEL_PATH")


_model_path_cache: dict[str, str | None] = {}


def _resolve_model_path() -> str | None:
    """모델 파일 경로를 반환한다. 없거나 로드 불가하면 None (rule fallback)."""
    if "result" in _model_path_cache:
        return _model_path_cache["result"]

    path: str | None = None
    if _engine_model_path and Path(_engine_model_path).is_file():
        path = _engine_model_path
    elif _engine_data_dir:
        candidate = Path(_engine_data_dir) / "ml" / "models" / "recurrence_model.joblib"
        if candidate.is_file():
            path = str(candidate)
    if path is not None:
        try:
            import joblib
            pipeline = joblib.load(path)
            if hasattr(pipeline, "predict_proba"):
                import numpy as np
                dummy = np.zeros((1, pipeline.n_features_in_))
                pipeline.predict_proba(dummy)
        except Exception:
            logger.warning("모델 파일 로드/호환 실패 — rule fallback: %s", path)
            path = None
    _model_path_cache["result"] = path
    return path


def load_engine_clusters() -> list[dict[str, Any]] | None:
    """CITYFLOW_ENGINE_DATA_DIR/data/clusters.json 로드. 없으면 None."""
    if not _engine_data_dir:
        return None
    clusters_path = Path(_engine_data_dir) / "data" / "clusters.json"
    if not clusters_path.is_file():
        return None
    with open(clusters_path, encoding="utf-8") as f:
        return json.load(f)


def load_engine_candidates() -> list[dict[str, Any]] | None:
    """CITYFLOW_ENGINE_DATA_DIR/data/candidates.json 로드. 없으면 None."""
    if not _engine_data_dir:
        return None
    path = Path(_engine_data_dir) / "data" / "candidates.json"
    if not path.is_file():
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def load_engine_manifest() -> dict[str, Any] | None:
    """CITYFLOW_ENGINE_DATA_DIR/manifest.json 로드. 없으면 None."""
    if not _engine_data_dir:
        return None
    path = Path(_engine_data_dir) / "manifest.json"
    if not path.is_file():
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


_BASIS_MAP = {
    "actual": "ACTUAL",
    "estimated": "ESTIMATED",
    "input": "INPUT",
    "mock": "MOCK",
    "unknown": "UNKNOWN",
    "assumed": "ASSUMED",
    "published": "PUBLISHED",
    "calculated": "CALCULATED",
}

_VALID_RISK_LEVELS = {"LOW", "MEDIUM", "HIGH", "CRITICAL"}
_ENGINE_LEVEL_MAP = {"MODERATE": "MEDIUM"}


def _map_basis(raw: str | None) -> str | None:
    if raw is None:
        return None
    return _BASIS_MAP.get(raw.lower(), raw.upper())


def _normalize_risk_level(engine_level: str | None) -> dict[str, Any]:
    """엔진 risk_level을 BE1 목록(LOW~CRITICAL)으로 정규화."""
    if engine_level is None:
        return {
            "risk_level": None,
            "risk_level_unknown_reason": "엔진 등급 미제공",
            "engine_risk_level": None,
        }
    upper = engine_level.upper()
    mapped = _ENGINE_LEVEL_MAP.get(upper, upper)
    if mapped in _VALID_RISK_LEVELS:
        return {
            "risk_level": mapped,
            "risk_level_unknown_reason": None,
            "engine_risk_level": engine_level,
        }
    return {
        "risk_level": None,
        "risk_level_unknown_reason": f"엔진 판단: {engine_level}",
        "engine_risk_level": engine_level,
    }


def _has_engine_cluster_fields(c: dict[str, Any]) -> bool:
    return c.get("record_count") is not None and c.get("recur_count") is not None


_SKIP_REASON_NO_CLUSTER_DATA = "군집 데이터 대기(팀장 candidates.json·BE2 정제본)"


def _make_skip_result(reason: str) -> dict[str, Any]:
    return {
        "risk_score": None,
        "risk_score_source": None,
        "risk_level": None,
        "risk_level_unknown_reason": reason,
        "engine_risk_level": None,
        "method": None,
        "risk_factors": [],
        "ai_generated": False,
        "rule_version": "unknown",
        "_stub": False,
        "_stub_note": reason,
    }


# --- 위험 평가 캐시 ---

_risk_cache: dict[str, dict[str, Any]] = {}


def assess_risk_batch(
    complaints: list[dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    """전체 대상을 한 번에 위험 평가."""
    global _risk_cache

    if _using_stub:
        result = {}
        for c in complaints:
            cid = c.get("repair_target_id", c.get("complaint_id", ""))
            result[cid] = _stub.assess_risk(c)
        _risk_cache = result
        return result

    clusters = []
    skipped: dict[str, dict[str, Any]] = {}
    for c in complaints:
        cluster = _complaint_to_cluster(c)
        cid = cluster["id"]
        if cluster.get("lat") is None or cluster.get("lon") is None:
            skipped[cid] = _make_skip_result("좌표 없음 — 엔진 위험 평가 불가")
        elif not _has_engine_cluster_fields(cluster):
            skipped[cid] = _make_skip_result(_SKIP_REASON_NO_CLUSTER_DATA)
        else:
            clusters.append(cluster)

    if not clusters:
        _risk_cache = skipped
        return skipped

    model_path = _resolve_model_path()
    try:
        raw = _engine["assess_risk"](clusters=clusters, model_path=model_path)  # type: ignore[index]
    except _engine_errors as exc:
        raise _convert_engine_error(exc)

    result: dict[str, dict[str, Any]] = {}
    for item in raw.get("items", []):
        cid = item["cluster_id"]
        rl = _normalize_risk_level(item.get("risk_level"))
        method = item.get("method", "rule")
        result[cid] = {
            "risk_score": item.get("risk_score"),
            "risk_score_source": "ESTIMATED",
            "method": method,
            **rl,
            "risk_factors": [
                {
                    "factor_name": k,
                    "value": v,
                    "weight": 0.25,
                    "description": f"엔진 산출 ({method})",
                    "data_source": "ESTIMATED",
                }
                for k, v in (item.get("components") or {}).items()
            ],
            "ai_generated": method == "model",
            "rule_version": raw.get("metadata", {}).get("config_hash", "unknown"),
            "_stub": False,
            "_stub_note": None,
        }

    result.update(skipped)
    _risk_cache = result
    return result


def assess_risk(complaint_data: dict[str, Any]) -> dict[str, Any]:
    """개별 위험도 평가."""
    cid = complaint_data.get("repair_target_id", complaint_data.get("complaint_id", ""))
    if cid in _risk_cache:
        return _risk_cache[cid]

    if _using_stub:
        return _stub.assess_risk(complaint_data)

    cluster = _complaint_to_cluster(complaint_data)
    if cluster.get("lat") is None or cluster.get("lon") is None:
        return _make_skip_result("좌표 없음 — 엔진 위험 평가 불가")

    if not _has_engine_cluster_fields(cluster):
        return _make_skip_result(_SKIP_REASON_NO_CLUSTER_DATA)

    model_path = _resolve_model_path()
    try:
        result = _engine["assess_risk"](clusters=[cluster], model_path=model_path)  # type: ignore[index]
    except _engine_errors as exc:
        raise _convert_engine_error(exc)

    if not result.get("items"):
        return _make_skip_result("엔진 평가 결과 없음")

    item = result["items"][0]
    rl = _normalize_risk_level(item.get("risk_level"))
    method = item.get("method", "rule")
    return {
        "risk_score": item.get("risk_score"),
        "risk_score_source": "ESTIMATED",
        "method": method,
        **rl,
        "risk_factors": [
            {
                "factor_name": k,
                "value": v,
                "weight": 0.25,
                "description": f"엔진 산출 ({method})",
                "data_source": "ESTIMATED",
            }
            for k, v in (item.get("components") or {}).items()
        ],
        "ai_generated": method == "model",
        "rule_version": result.get("metadata", {}).get("config_hash", "unknown"),
        "_stub": False,
        "_stub_note": None,
    }


def estimate_cost(
    targets: list[dict[str, Any]],
    *,
    repave_cost_per_m2_won: int | None = None,
    per_repair_cost_won: int | None = None,
) -> dict[str, Any]:
    """비용 산정."""
    if _using_stub:
        return _stub.estimate_cost(targets[0] if targets else {})

    clusters = [_complaint_to_cluster(t) for t in targets]
    try:
        result = _engine["estimate_cost"](  # type: ignore[index]
            clusters=clusters,
            repave_cost_per_m2_won=repave_cost_per_m2_won,
            per_repair_cost_won=per_repair_cost_won,
        )
    except _engine_errors as exc:
        raise _convert_engine_error(exc)

    return result


def optimize_budget(
    budget: int,
    targets: list[dict[str, Any]],
    include_safety_mandatory: bool = True,
    *,
    repave_cost_per_m2_won: int | None = None,
    per_repair_cost_won: int | None = None,
    recurrence_reduction_rate: float | None = None,
    allow_assumed_flat_repair: bool = False,
    weights: dict[str, float] | None = None,
    must_include: list[str] | None = None,
    exclude: list[str] | None = None,
    assumptions: dict[str, Any] | None = None,
    complaint_statuses: dict[str, str | None] | None = None,
    complaint_repair_areas_m2: dict[str, float | None] | None = None,
    complaint_received_dates: dict[str, str | None] | None = None,
    engine_clusters: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """예산 최적화."""
    if _using_stub:
        return _stub.optimize_budget(budget, targets, include_safety_mandatory)

    valid_clusters = []
    excluded_targets: list[dict[str, Any]] = []

    if engine_clusters is not None:
        valid_clusters = engine_clusters
    else:
        for t in targets:
            cluster = _complaint_to_cluster(t)
            cid = cluster["id"]
            if cluster.get("lat") is None or cluster.get("lon") is None:
                excluded_targets.append({
                    "repair_target_id": cid,
                    "complaint_ids": [],
                    "estimated_cost": None,
                    "cost_source": None,
                    "cost_unknown_reason": "좌표 없음 — 엔진 평가 불가",
                    "risk_score": None,
                    "risk_score_source": None,
                    "risk_score_unknown_reason": "좌표 없음 — 엔진 평가 불가",
                    "reason": "좌표 없음 — 엔진 평가 불가",
                })
            elif not _has_engine_cluster_fields(cluster):
                excluded_targets.append({
                    "repair_target_id": cid,
                    "complaint_ids": [],
                    "estimated_cost": None,
                    "cost_source": None,
                    "cost_unknown_reason": _SKIP_REASON_NO_CLUSTER_DATA,
                    "risk_score": None,
                    "risk_score_source": None,
                    "risk_score_unknown_reason": _SKIP_REASON_NO_CLUSTER_DATA,
                    "reason": _SKIP_REASON_NO_CLUSTER_DATA,
                })
            else:
                valid_clusters.append(cluster)

    if not valid_clusters:
        reasons = set(t.get("reason", "") for t in excluded_targets)
        reason = " / ".join(sorted(reasons)) if reasons else "유효한 후보 없음"
        used_w, w_src = load_weights(weights)
        return {
            "status": "no_candidates",
            "selected": [],
            "unselected": excluded_targets,
            "completed_targets": [],
            "total_cost": 0,
            "remaining_budget": budget,
            "safety_mandatory_cost": 0,
            "safety_mandatory_count": 0,
            "feasible": None,
            "infeasible_reason": reason,
            "ai_generated": False,
            "rule_version": "unknown",
            "_stub": False,
            "_stub_note": None,
            "_raw_optimize_result": {},
            "_candidates": [],
            "weights_used": used_w,
            "weights_source": w_src,
        }

    used_weights, weights_source = load_weights(weights)
    model_path = _resolve_model_path()
    method_fallback_reason = None
    if model_path is None and not _using_stub:
        method_fallback_reason = "모델 파일 없음 — rule 기반 평가"

    try:
        bc_result = _engine["build_candidates"](  # type: ignore[index]
            clusters=valid_clusters,
            repave_cost_per_m2_won=repave_cost_per_m2_won,
            per_repair_cost_won=per_repair_cost_won,
            recurrence_reduction_rate=recurrence_reduction_rate,
            allow_assumed_flat_repair=allow_assumed_flat_repair,
            weights=used_weights,
            model_path=model_path,
            complaint_statuses=complaint_statuses,
            complaint_repair_areas_m2=complaint_repair_areas_m2,
            complaint_received_dates=complaint_received_dates,
        )
    except _engine_errors as exc:
        raise _convert_engine_error(exc)

    candidates = bc_result["candidates"]
    completed_candidates = bc_result.get("completed_candidates", [])

    try:
        opt_result = _engine["optimize_budget"](  # type: ignore[index]
            candidates=candidates,
            budget_won=budget,
            weights=used_weights,
            must_include=must_include or [],
            exclude=exclude or [],
            assumptions=assumptions,
        )
    except _engine_errors as exc:
        raise _convert_engine_error(exc)

    result = _convert_optimize_result(opt_result, budget, candidates, completed_candidates)
    result["unselected"].extend(excluded_targets)
    result["weights_used"] = opt_result.get("weights_used", used_weights)
    result["weights_source"] = weights_source
    if method_fallback_reason:
        result["method_fallback_reason"] = method_fallback_reason
    return result


def compare_baselines(
    optimize_result: dict[str, Any],
    candidates: list[dict[str, Any]],
    baselines: list[str] | None = None,
) -> dict[str, Any]:
    """기준선 비교. optimize_budget이 baseline_comparison을 포함하므로 별도 호출은 레거시 호환용."""
    if _using_stub:
        return {}

    try:
        return _engine["compare_baselines"](  # type: ignore[index]
            optimize_result=optimize_result,
            candidates=candidates,
            baselines=baselines or ["receipt_order"],
        )
    except _engine_errors as exc:
        raise _convert_engine_error(exc)


def generate_report(
    *,
    kind: str,
    format: str = "dict",
    optimize_result: dict[str, Any] | None = None,
    comparison: dict[str, Any] | None = None,
    risk_assessment: dict[str, Any] | None = None,
    cost_estimation: dict[str, Any] | None = None,
    complaint_data: dict[str, Any] | None = None,
    analysis_data: dict[str, Any] | None = None,
    candidate_snapshot: dict[str, Any] | None = None,
    generation_mode: str | None = None,
    cost_scenarios: dict[str, Any] | None = None,
    sensitivity: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """보고서 생성."""
    if _using_stub:
        if kind == "candidate_assessment" and complaint_data and analysis_data:
            return _stub.generate_evaluation(complaint_data, analysis_data)
        if kind == "budget_summary" and optimize_result:
            plan_data = optimize_result
            analysis_id = plan_data.get("analysis_id", "")
            return _stub.generate_comprehensive_report(plan_data, analysis_id)
        return {}

    opt = optimize_result or {}
    budget_field = opt.get("budget")
    is_engine_opt = isinstance(budget_field, dict)
    if kind == "budget_summary" and not is_engine_opt:
        from app.engine import stub as _stub_fallback
        return {
            **_stub_fallback.generate_comprehensive_report(opt, opt.get("analysis_id", "")),
            "_stub": False,
            "_stub_note": "유효한 엔진 결과 없음 — 서식 대체",
            "fallback_used": True,
            "fallback_reason": "엔진 최적화 결과 없음(후보 0개) — 서식 대체",
        }

    try:
        return _engine["generate_report"](  # type: ignore[index]
            optimize_result=opt,
            comparison=comparison,
            risk_assessment=risk_assessment,
            cost_estimation=cost_estimation,
            kind=kind,
            format=format,
            template_mode=True,
            candidate_snapshot=candidate_snapshot,
            cost_scenarios=cost_scenarios,
            sensitivity=sensitivity,
            generation_mode=generation_mode,
        )
    except (ImportError, TypeError) as exc:
        logger.warning("엔진 보고서 모듈 호환 오류 — stub fallback: %s", exc)
        from app.engine import stub as _stub_fallback
        base = {}
        if kind == "budget_summary":
            base = _stub_fallback.generate_comprehensive_report(opt, opt.get("analysis_id", ""))
        elif kind == "candidate_assessment":
            base = _stub_fallback.generate_evaluation(
                complaint_data or {}, analysis_data or {},
            )
        return {
            **base,
            "_stub": False,
            "fallback_used": True,
            "fallback_reason": f"엔진 보고서 모듈 호환 오류 — {exc}",
            "generation": {"mode": "TEMPLATE", "fallback_reason": str(exc)},
        }
    except _engine_errors as exc:
        raise _convert_engine_error(exc)


# --- 내부 변환 헬퍼 ---

def _complaint_to_cluster(c: dict[str, Any]) -> dict[str, Any]:
    """민원/대상 dict → 엔진 PotholeCluster 형식."""
    loc = c.get("location") or {}
    cluster: dict[str, Any] = {
        "id": c.get("repair_target_id", c.get("complaint_id", "")),
        "repair_area_m2": c.get("repair_area_m2"),
        "lat": loc.get("lat", c.get("lat")),
        "lon": loc.get("lng", loc.get("lon", c.get("lon"))),
        "earliest_receipt_date": (c.get("received_at") or "")[:10] or None,
    }
    _ENGINE_PASSTHROUGH = (
        "record_count", "recur_count", "early_recur_count",
        "last_completion_date", "crew_cutting_ratio",
        "nearby_cluster_count", "lane_count", "direction",
        "complaint_ids", "source_channel",
    )
    for key in _ENGINE_PASSTHROUGH:
        val = c.get(key)
        if val is not None:
            cluster[key] = val
    return cluster


class AdapterValidationError(Exception):
    def __init__(self, message: str, field: str | None = None):
        super().__init__(message)
        self.field = field


class AdapterEngineError(Exception):
    pass


def _convert_engine_error(exc: Exception) -> Exception:
    exc_type = type(exc).__name__
    if exc_type == "ValidationError":
        return AdapterValidationError(str(exc), field=getattr(exc, "field", None))
    return AdapterEngineError(str(exc))


def _convert_optimize_result(
    engine_result: dict[str, Any],
    budget: int,
    candidates: list[dict[str, Any]],
    completed_candidates: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """엔진 OptimizeResult → BE1 응답 형식."""
    status = engine_result.get("status", "optimal")
    budget_info = engine_result.get("budget", {})
    selected_raw = engine_result.get("selected", [])
    held_raw = engine_result.get("held", [])
    cand_by_id = {c["id"]: c for c in candidates}

    selected = []
    selected_ids = {s["candidate_id"] for s in selected_raw}
    for s in selected_raw:
        cand = cand_by_id.get(s["candidate_id"], {})
        rl = _normalize_risk_level(cand.get("risk_level") or s.get("risk_level"))
        selected.append({
            "repair_target_id": s["candidate_id"],
            "complaint_ids": s.get("complaint_ids", cand.get("complaint_ids", [])),
            "active_complaint_ids": s.get("unresolved_complaint_ids", cand.get("unresolved_complaint_ids", [])),
            "estimated_cost": s.get("cost_won"),
            "cost_source": _map_basis(cand.get("cost_basis")) or "ESTIMATED",
            "cost_unknown_reason": None,
            "risk_score": cand.get("risk_score", s.get("weighted_score")),
            "risk_score_source": "ESTIMATED",
            "risk_score_unknown_reason": None,
            "method": s.get("score_method", cand.get("method", "rule")),
            **rl,
            "reason": f"최적화 선정 (B/C={s.get('bc_ratio', 0):.2f})",
            "is_safety_mandatory": s.get("must_include", False),
            "completion_status": s.get("completion_status", cand.get("completion_status")),
            "completed_complaint_ids": s.get("completed_complaint_ids", cand.get("completed_complaint_ids", [])),
            "unresolved_complaint_ids": s.get("unresolved_complaint_ids", cand.get("unresolved_complaint_ids", [])),
            "unknown_complaint_ids": s.get("unknown_complaint_ids", cand.get("unknown_complaint_ids", [])),
        })

    unselected = []
    held_map = {h.get("candidate_id", ""): h for h in held_raw}
    for c in candidates:
        cid = c["id"]
        if cid in selected_ids:
            continue
        rl = _normalize_risk_level(c.get("risk_level"))
        held_item = held_map.get(cid)
        reason = held_item["reason"] if held_item else "예산 초과"
        if held_item and held_item.get("detail"):
            reason = f"{reason}: {held_item['detail']}"
        unselected.append({
            "repair_target_id": cid,
            "complaint_ids": c.get("complaint_ids", []),
            "active_complaint_ids": c.get("unresolved_complaint_ids", []),
            "estimated_cost": c.get("total_project_cost_won"),
            "cost_source": _map_basis(c.get("cost_basis")) if c.get("total_project_cost_won") is not None else None,
            "cost_unknown_reason": None if c.get("total_project_cost_won") is not None else "비용 미확인",
            "risk_score": c.get("risk_score"),
            "risk_score_source": "ESTIMATED" if c.get("risk_score") is not None else None,
            "risk_score_unknown_reason": None,
            "method": c.get("method", "rule"),
            **rl,
            "reason": reason,
            "completion_status": c.get("completion_status"),
            "completed_complaint_ids": c.get("completed_complaint_ids", []),
            "unresolved_complaint_ids": c.get("unresolved_complaint_ids", []),
            "unknown_complaint_ids": c.get("unknown_complaint_ids", []),
        })

    # completed_targets (보수 완료 제외 목록)
    completed_targets = []
    for c in (completed_candidates or []):
        rl = _normalize_risk_level(c.get("risk_level"))
        completed_targets.append({
            "repair_target_id": c["id"],
            "complaint_ids": c.get("complaint_ids", []),
            "estimated_cost": c.get("total_project_cost_won"),
            "cost_source": _map_basis(c.get("cost_basis")),
            "risk_score": c.get("risk_score"),
            **rl,
            "reason": "보수 완료 — 연결 민원 전부 처리 완료",
            "completion_status": "completed",
            "completed_complaint_ids": c.get("completed_complaint_ids", []),
        })

    total_cost = budget_info.get("spent_won", 0)
    remaining = budget_info.get("remaining_won", budget - total_cost)

    safety_items = [s for s in selected_raw if s.get("must_include")]
    safety_cost = sum(s.get("cost_won", 0) for s in safety_items)

    if status == "infeasible":
        feasible = False
        infeasible_reason = "필수 안전조치 비용이 예산을 초과합니다"
    elif status == "no_candidates":
        feasible = None
        infeasible_reason = "유효한 후보가 없습니다"
    elif status == "unknown":
        feasible = None
        infeasible_reason = None
    else:
        feasible = True
        infeasible_reason = None

    return {
        "status": status,
        "selected": selected,
        "unselected": unselected,
        "completed_targets": completed_targets,
        "total_cost": total_cost,
        "remaining_budget": remaining,
        "safety_mandatory_cost": safety_cost,
        "safety_mandatory_count": len(safety_items),
        "feasible": feasible,
        "infeasible_reason": infeasible_reason,
        "ai_generated": any(
            s.get("score_method") == "model" for s in selected_raw
        ),
        "rule_version": engine_result.get("solver", {}).get("name", "unknown"),
        "_stub": False,
        "_stub_note": None,
        "_raw_optimize_result": engine_result,
        "_candidates": candidates,
        "unresolved_must_include": engine_result.get("unresolved_must_include"),
        "complaint_summary": engine_result.get("complaint_summary"),
        "benefit_summary": engine_result.get("benefit_summary"),
        "baseline_comparison": engine_result.get("baseline_comparison"),
    }


def load_engine_complaints() -> list[dict[str, Any]] | None:
    """CITYFLOW_ENGINE_DATA_DIR/data/be2_complaints.json 로드. 없으면 None."""
    if not _engine_data_dir:
        return None
    path = Path(_engine_data_dir) / "data" / "be2_complaints.json"
    if not path.is_file():
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def load_area_reference() -> dict[str, Any] | None:
    """CITYFLOW_ENGINE_DATA_DIR/ml/data/repair_area_reference.json 로드."""
    if not _engine_data_dir:
        return None
    path = Path(_engine_data_dir) / "ml" / "data" / "repair_area_reference.json"
    if not path.is_file():
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def run_phase43_cost_scenarios(
    *,
    budgets_won: list[int] | None = None,
    comparison_rate_won_per_m2: int = 55_000,
    flat_repair_cost_won: int = 6_600,
) -> dict[str, Any] | None:
    """엔진 run_phase43_cost_scenarios 호출. 엔진·데이터 없으면 None."""
    if _using_stub:
        return None
    clusters = load_engine_clusters()
    complaints = load_engine_complaints()
    area_ref = load_area_reference()
    if not clusters or not complaints or not area_ref:
        return None
    manifest = load_engine_manifest()
    prediction_date = (manifest or {}).get("data", {}).get("snapshot_through", "2025-12-31")
    model_path = _resolve_model_path()
    try:
        return _engine["run_phase43_cost_scenarios"](  # type: ignore[index]
            clusters=clusters,
            complaints=complaints,
            area_reference=area_ref,
            prediction_date=prediction_date,
            budgets_won=budgets_won,
            comparison_rate_won_per_m2=comparison_rate_won_per_m2,
            flat_repair_cost_won=flat_repair_cost_won,
            model_path=model_path,
        )
    except _engine_errors as exc:
        raise _convert_engine_error(exc)
