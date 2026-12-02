"""
후보 목록 생성 엔진.

군집 데이터에서 위험 평가 → 비용 산정 → 편익 계산 → 위험 등급 → 최적화 후보를 생성한다.
BE1이 단가 변경 시 build_candidates()를 재호출하면 편익이 재계산된다.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from math import isfinite
from typing import Any

from ml.engine.config import get_default, resolve_weights
from ml.engine.cost import estimate_cost
from ml.engine.risk import assess_risk
from ml.engine.types import (
    BASIS_ESTIMATED,
    BASIS_INPUT,
    BASIS_MOCK,
    BASIS_UNKNOWN,
    SECTOR_ROAD,
    ValidationError,
)


_COMPLETED_STATUSES = {"complete", "completed", "done", "resolved", "closed", "완료", "처리완료", "보수완료"}
_PENDING_STATUSES = {
    "open", "pending", "unresolved", "incomplete", "received", "in_progress", "new",
    "not_started", "unprocessed", "partially_completed",
    "접수", "일반", "미완료", "미처리", "처리중", "보수중", "진행중", "부분완료",
}
_KST = timezone(timedelta(hours=9))


def build_candidates(
    *,
    clusters: list[dict[str, Any]],
    repave_cost_per_m2_won: int | None = None,
    per_repair_cost_won: int | None = None,
    damage_claim_probability: float | None = None,
    damage_claim_avg_won: int = 1_990_000,
    weights: dict[str, float] | None = None,
    model_path: str | None = None,
    config_path: str | None = None,
    prediction_date: str | None = None,
    unit_cost_source_ids: list[str] | None = None,
    repave_rate_basis: str = BASIS_INPUT,
    allow_assumed_flat_repair: bool = True,
    area_proxy_m2_per_completed_record: float | None = None,
    area_proxy_completion_cutoff: str | None = None,
    area_proxy_source_ids: list[str] | None = None,
    area_proxy_reference: dict[str, Any] | None = None,
    recurrence_reduction_rate: float | None = None,
    mock: bool = False,
    complaint_statuses: dict[str, str | None] | None = None,
    complaint_repair_areas_m2: dict[str, float | None] | None = None,
    complaint_received_dates: dict[str, str | None] | None = None,
) -> dict[str, Any]:
    """
    군집에서 최적화 후보 목록을 생성한다.

    Parameters
    ----------
    clusters : list[dict]
        PotholeCluster 목록. assess_risk()와 동일한 필수/선택 필드.
        추가 필드:
        - complaint_ids: list[str] | None (군집에 포함된 민원 ID 목록)
        - source_channel: str | None (접수 경로)
        - repair_work_evidence: dict | None (work_count, complaint_ids, source_ids)

    complaint_statuses, complaint_repair_areas_m2, complaint_received_dates : dict | None
        민원 ID별 최신 상태, 남은 보수 면적, ISO 8601 접수일·시각(시간대 생략 시 한국 표준시).
        전역 입력을 주면 군집 내 지도 대신 그 스냅샷을 사용한다.
        상태를 확인한 미처리 민원만 새 사업비에 반영한다.

    repave_cost_per_m2_won, per_repair_cost_won : int | None
        비용 파라미터. estimate_cost()에 그대로 전달.

    damage_claim_probability : float | None
        배상 발생 확률 (0~1).

    damage_claim_avg_won : int
        배상 1건당 평균금액 (원).

    weights : dict | None
        생략 시 안전 0.5, 도로 0.5, 형평 0.1. 개별 후보의 원화 편익은 이 가중치와 별도로 계산한다.

    model_path : str | None
        ML 모델 경로. None이면 규칙 기반.

    config_path : str | None
        설정 YAML 경로.

    prediction_date : str | None
        예측 기준일.

    Returns
    -------
    dict
        {
            "candidates": [dict],  -- optimize_budget() 입력으로 직접 사용 가능
            "risk_assessment": dict,  -- assess_risk() 전체 반환값
            "cost_estimation": dict,  -- estimate_cost() 전체 반환값
            "metadata": {
                "total_clusters": int,
                "candidates_generated": int,
                "candidates_held": int,
                "cost_params_used": dict,
                "benefit_method": str,
            },
        }
    """
    weights_used = resolve_weights(weights)
    if len({c["id"] for c in clusters}) != len(clusters):
        raise ValidationError("분석 범위에 중복 군집 ID가 있다", "clusters")

    # 1. 위험도 평가
    risk_result = assess_risk(
        clusters=clusters,
        model_path=model_path,
        config_path=config_path,
        prediction_date=prediction_date,
    )

    scopes = {
        c["id"]: _complaint_scope(c, complaint_statuses, complaint_repair_areas_m2, complaint_received_dates)
        for c in clusters
    }
    # 2. 새 사업비의 산정 범위와 과거 위험도 평가 범위를 구분한다.
    cost_result = estimate_cost(
        clusters=[{**c, **scopes[c["id"]]} for c in clusters],
        repave_cost_per_m2_won=repave_cost_per_m2_won,
        per_repair_cost_won=per_repair_cost_won,
        damage_claim_probability=damage_claim_probability,
        damage_claim_avg_won=damage_claim_avg_won,
        unit_cost_source_ids=unit_cost_source_ids,
        repave_rate_basis=repave_rate_basis,
        allow_assumed_flat_repair=allow_assumed_flat_repair,
        area_proxy_m2_per_completed_record=area_proxy_m2_per_completed_record,
        area_proxy_completion_cutoff=area_proxy_completion_cutoff,
        area_proxy_source_ids=area_proxy_source_ids,
        area_proxy_reference=area_proxy_reference,
        prediction_date=prediction_date,
        recurrence_reduction_rate=recurrence_reduction_rate,
        mock=mock,
    )

    # 색인 구축
    risk_by_id = {
        item["cluster_id"]: item for item in risk_result["items"]
    }
    cost_by_id = {
        item["cluster_id"]: item for item in cost_result["items"]
    }
    a_years = get_default("analysis_years")
    a_discount = get_default("discount_rate")

    candidates = []
    completed_candidates = []

    for c in clusters:
        cid = c["id"]
        risk_item = risk_by_id.get(cid)
        cost_item = cost_by_id.get(cid)

        if risk_item is None:
            continue

        # 3-4. 편익 계산
        scope = scopes[cid]
        hold_reason = _complaint_hold_reason(scope)
        benefit_result = _calc_weighted_benefit(
            cost_item=cost_item if hold_reason is None else None,
            analysis_years=a_years,
            discount_rate=a_discount,
            reduction_rate=recurrence_reduction_rate,
            mock=mock,
        )
        if hold_reason is not None:
            benefit_result["reason"] = cost_item["initial_repair_cost"]["note"]
            benefit_result["warnings"] = []

        total_cost = cost_item["total_project_cost_won"] if cost_item else None
        initial_cost = cost_item["initial_repair_cost"] if cost_item else {}
        benefit_won = benefit_result["weighted_benefit_won"]

        # 5. 위험 등급 (assess_risk에서 이미 판정)
        risk_level = risk_item.get("risk_level", "low")
        must_include = risk_item.get("must_include", False)

        candidate = {
            "id": cid,
            "type": "D",
            "name": c.get("name", f"포트홀 군집 {cid}"),
            "total_project_cost_won": total_cost,
            "weighted_benefit_won": benefit_won,
            "benefit_detail": benefit_result,
            "sector": SECTOR_ROAD,
            "risk_score": risk_item["risk_score"],
            "risk_level": risk_level,
            "risk_basis": risk_item.get("risk_basis"),
            "must_include": must_include,
            "must_include_reason": risk_item.get("must_include_reason"),
            "needs_field_check": risk_item.get("needs_field_check", False),
            "needs_field_check_reason": risk_item.get("needs_field_check_reason"),
            "data_quality": risk_item.get("data_quality", "sufficient"),
            "method": risk_item["method"],
            "earliest_receipt_date": c.get("earliest_receipt_date"),
            "record_count": c.get("record_count", 0),
            "observed_recurrence_count": cost_item["annual_recurrence_cost"]["recur_count"] if cost_item else None,
            "equity_index": c.get("equity_index", 0),
            "lat": c.get("lat"),
            "lon": c.get("lon"),
            "complaint_ids": c.get("complaint_ids") or [],
            **scope,
            "unresolved_complaint_count": (
                len(scope["unresolved_complaint_ids"]) if scope["complaint_scope_applied"]
                else c.get("unresolved_complaint_count")
            ),
            "duplicate_group": c.get("duplicate_group"),
            "duplicate_relation": c.get("duplicate_relation"),
            "source_ids": sorted({
                source for key in ("initial_repair_cost", "annual_recurrence_cost")
                for source in cost_item[key]["source_ids"]
            }) if cost_item else [],
            "source_channel": c.get("source_channel"),
            "cost_basis": (
                initial_cost["basis"]
                if cost_item else BASIS_UNKNOWN
            ),
            "cost_estimation_method": initial_cost.get("estimation_method"),
            "cost_repair_work_count": initial_cost.get("repair_work_count"),
            "cost_area_basis": initial_cost.get("area_basis"),
            "cost_area_m2": initial_cost.get("area_m2"),
            "cost_area_reference": initial_cost.get("area_reference"),
            "cost_note": initial_cost.get("note"),
            "warnings": risk_item.get("warnings", []) + (
                cost_item.get("warnings", []) if cost_item else []
            ) + benefit_result.get("warnings", []),
        }
        if scope["completion_status"] == "completed":
            completed_candidates.append(candidate)
        else:
            candidates.append(candidate)

    return {
        "candidates": candidates,
        "completed_candidates": completed_candidates,
        "risk_assessment": risk_result,
        "cost_estimation": cost_result,
        "metadata": {
            "total_clusters": len(clusters),
            "candidates_generated": len(candidates),
            "candidates_completed": len(completed_candidates),
            "candidates_held": sum(
                _complaint_hold_reason(c) is not None or
                c["total_project_cost_won"] is None or c["total_project_cost_won"] <= 0 or
                c["weighted_benefit_won"] is None for c in candidates
            ),
            "recurrence_reduction_rate": recurrence_reduction_rate,
            "benefit_assumption": "observed_recurrence_cost_scenario" if recurrence_reduction_rate is not None else None,
            "prediction_date": prediction_date,
            "cost_params_used": cost_result.get("cost_params_used", {}),
            "benefit_method": "recurrence_cost_saving",
            "weights_used": weights_used,
        },
    }


def _complaint_scope(
    cluster: dict[str, Any],
    latest_statuses: dict[str, str | None] | None,
    latest_areas: dict[str, float | None] | None,
    latest_receipts: dict[str, str | None] | None,
) -> dict[str, Any]:
    embedded_statuses = cluster.get("complaint_statuses")
    scoped = latest_statuses is not None or embedded_statuses is not None
    statuses = latest_statuses if latest_statuses is not None else (embedded_statuses or {})
    areas = latest_areas if latest_areas is not None else (cluster.get("complaint_repair_areas_m2") or {})
    receipts = latest_receipts if latest_receipts is not None else (cluster.get("complaint_received_dates") or {})
    unresolved: list[str] = []
    completed: list[str] = []
    unknown: list[str] = []
    for complaint_id in sorted(set(cluster.get("complaint_ids") or [])):
        raw_status = statuses.get(complaint_id)
        status = ""
        if isinstance(raw_status, str):
            status = "_".join(raw_status.casefold().replace("-", " ").split())
        if status in _COMPLETED_STATUSES:
            completed.append(complaint_id)
        elif status in _PENDING_STATUSES:
            unresolved.append(complaint_id)
        else:
            unknown.append(complaint_id)

    completion_status = "unknown"
    if completed:
        completion_status = "partial" if unresolved or unknown else "completed"
    elif unresolved:
        completion_status = "unresolved"

    pending_areas = [areas.get(complaint_id) for complaint_id in unresolved]
    recorded_areas = [
        area for area in pending_areas if type(area) in (int, float) and isfinite(area) and area >= 0
    ]
    pending_area = None
    if pending_areas and len(recorded_areas) == len(pending_areas):
        pending_area = sum(recorded_areas)

    known_receipts = []
    for cid in unresolved:
        value = receipts.get(cid)
        parsed = _receipt_datetime(value)
        if parsed is not None:
            known_receipts.append((parsed, value.strip()))

    return {
        "complaint_scope_applied": scoped,
        "completion_status": completion_status,
        "unresolved_complaint_ids": unresolved,
        "completed_complaint_ids": completed,
        "unknown_complaint_ids": unknown,
        "unresolved_repair_area_m2": pending_area,
        "recorded_unresolved_area_subtotal_m2": sum(recorded_areas),
        "earliest_unresolved_receipt_date": min(known_receipts)[1] if known_receipts else None,
        "unresolved_receipt_date_missing_count": len(unresolved) - len(known_receipts),
    }


def _receipt_datetime(value: str | None) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.strip())
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=_KST)
        return parsed.astimezone(timezone.utc)
    except (ValueError, OverflowError):
        return None


def _complaint_hold_reason(candidate: dict[str, Any]) -> str | None:
    status = candidate.get("completion_status")
    if status == "completed":
        return "repair_completed"
    if candidate.get("complaint_scope_applied", status is not None) and not candidate.get("unresolved_complaint_ids"):
        return "complaint_status_unknown"
    return None


def _complaint_summary(selected: list[dict[str, Any]]) -> dict[str, Any]:
    unresolved = {cid for row in selected for cid in row.get("unresolved_complaint_ids") or []}
    completed = {cid for row in selected for cid in row.get("completed_complaint_ids") or []}
    unknown = set()
    facilities = set()
    for row in selected:
        unresolved_status = row.get("unknown_complaint_ids")
        if unresolved_status is None:
            unresolved_status = row.get("complaint_ids") or []
        unknown.update(unresolved_status)
        facility_id = row.get("candidate_id", row.get("id"))
        if isinstance(facility_id, str) and facility_id.strip():
            facilities.add(facility_id)
    unknown -= unresolved | completed
    return {
        "selected_facility_count": len(facilities),
        "selected_unresolved_complaint_count": len(unresolved),
        "selected_unresolved_complaint_ids": sorted(unresolved),
        "selected_unknown_complaint_count": len(unknown),
        "selected_unknown_complaint_ids": sorted(unknown),
    }


def _calc_weighted_benefit(
    *,
    cost_item: dict | None,
    analysis_years: int,
    discount_rate: float,
    reduction_rate: float | None,
    mock: bool,
) -> dict[str, Any]:
    """
    가중 편익을 산출한다.

    편익 = 재발 비용 절감 효과 (금전적, 추정 가능한 경우)
    위험 점수를 근거 없이 원 단위로 변환하지 않는다.
    """
    warnings: list[str] = []

    if cost_item is None:
        return {
            "weighted_benefit_won": None,
            "benefit_type": "unavailable",
            "reason": "비용 정보 없음, 편익 계산 불가",
            "components": {},
            "warnings": ["비용 미확인으로 편익 계산 불가"],
        }

    recur_cost = cost_item.get("annual_recurrence_cost", {})
    annual_saving = recur_cost.get("value_won")
    if reduction_rate is None:
        return {
            "weighted_benefit_won": None,
            "benefit_type": "unavailable",
            "reason": "재발 감소율을 입력해야 금전적 편익 계산 가능",
            "components": {},
            "warnings": ["재발 비용 절감 시나리오 미입력. 금전적 편익 미산정."],
        }

    if annual_saving is None or annual_saving <= 0:
        return {
            "weighted_benefit_won": None,
            "benefit_type": "unavailable",
            "reason": (
                "재발 비용 미확인 또는 재발 없음, "
                "금전적 편익 계산 불가"
            ),
            "components": {
                "annual_recurrence_cost_won": annual_saving,
            },
            "warnings": [
                "재발 비용 절감 근거 부족으로 편익 미산정. "
                "위험 점수를 임의 금액으로 변환하지 않음."
            ],
        }

    effect = reduction_rate
    warnings.append("관측 재발 건수와 단가를 사용한 가정 시나리오. 실제 감소 효과와 사고 확률은 미확인.")

    # NPV: 연간 절감액의 현재가치 합계
    npv = 0
    for yr in range(1, analysis_years + 1):
        npv += (annual_saving * effect) / ((1 + discount_rate) ** yr)
    npv = round(npv)

    return {
        "weighted_benefit_won": npv,
        "benefit_type": "recurrence_cost_saving",
        "reason": f"재발 비용 {annual_saving:,}원 × 감소 가정 {effect:.0%}의 {analysis_years}년 현재가치",
        "components": {
            "annual_recurrence_cost_won": annual_saving,
            "observed_recurrence_count": recur_cost.get("recur_count"),
            "recurrence_cost_per_repair_won": recur_cost.get("per_repair_won"),
            "recurrence_frequency_basis": "observed_count_annualized_scenario",
            "analysis_years": analysis_years,
            "discount_rate": discount_rate,
            "npv_won": npv,
            "recurrence_reduction_rate": effect,
        },
        "basis": BASIS_MOCK if mock else BASIS_ESTIMATED,
        "warnings": warnings,
    }


def _apply_recurrence_benefit_scenario(
    candidate: dict[str, Any],
    *,
    recurrence_cost_per_repair_won: int,
    recurrence_reduction_rate: float,
    analysis_years: int,
    discount_rate: float,
) -> dict[str, Any]:
    observed = candidate.get("observed_recurrence_count")
    annual_estimate = observed * recurrence_cost_per_repair_won if type(observed) is int and observed >= 0 else None
    benefit = _calc_weighted_benefit(
        cost_item={"annual_recurrence_cost": {
            "value_won": annual_estimate,
            "recur_count": observed,
            "per_repair_won": recurrence_cost_per_repair_won,
        }},
        analysis_years=analysis_years,
        discount_rate=discount_rate,
        reduction_rate=recurrence_reduction_rate,
        mock=candidate.get("cost_basis") == BASIS_MOCK,
    )
    warnings = [
        warning for warning in candidate.get("warnings", [])
        if warning not in (candidate.get("benefit_detail") or {}).get("warnings", [])
    ]
    return {
        **candidate,
        "weighted_benefit_won": benefit["weighted_benefit_won"],
        "benefit_detail": benefit,
        "warnings": warnings + benefit["warnings"],
    }
