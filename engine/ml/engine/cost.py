"""
보수 비용 산정 엔진.

현재 보수 예상 공사비(initial_repair_cost)와
향후 재발 시 예상 보수비(annual_recurrence_cost)를 분리하여 산정한다.
"""

from __future__ import annotations

from datetime import date
from math import isfinite
from typing import Any

from ml.engine.types import (
    BASIS_ACTUAL,
    BASIS_CALCULATED,
    BASIS_ESTIMATED,
    BASIS_MOCK,
    BASIS_INPUT,
    BASIS_UNKNOWN,
    ValidationError,
)


def _valid_area(value: Any) -> bool:
    return type(value) in (int, float) and isfinite(value) and value >= 0


def _valid_source_ids(value: Any) -> bool:
    return isinstance(value, (list, tuple)) and bool(value) and all(
        isinstance(source, str) and source.strip() for source in value
    )


def _validate_recurrence_reduction_rate(rate: float | None) -> None:
    if rate is not None and (
        type(rate) not in (int, float) or not isfinite(rate) or not 0 <= rate <= 1
    ):
        raise ValidationError("재발 감소율은 0~1이어야 한다", "recurrence_reduction_rate")


def estimate_cost(
    *,
    clusters: list[dict[str, Any]],
    repave_cost_per_m2_won: int | None = None,
    per_repair_cost_won: int | None = None,
    damage_claim_probability: float | None = None,
    damage_claim_avg_won: int = 1_990_000,
    unit_cost_source_ids: list[str] | None = None,
    repave_rate_basis: str = BASIS_INPUT,
    allow_assumed_flat_repair: bool = True,
    area_proxy_m2_per_completed_record: float | None = None,
    area_proxy_completion_cutoff: str | None = None,
    area_proxy_source_ids: list[str] | None = None,
    area_proxy_reference: dict[str, Any] | None = None,
    prediction_date: str | None = None,
    recurrence_reduction_rate: float | None = None,
    mock: bool = False,
) -> dict[str, Any]:
    """
    보수 대상의 예상 비용을 산정한다.

    Parameters
    ----------
    clusters : list[dict]
        assess_risk()의 items 또는 PotholeCluster 목록. 필수 필드:
        - id: str
        - repair_area_m2: float | None (보수면적 합, m²)
        선택 필드:
        - recur_count: int (연간 재발 건수 추정의 기초)
        - record_count: int
        - risk_score: float (assess_risk 결과에서 가져옴)
        - actual_repair_cost_won: int | None (출처 ID와 함께 기록하는 과거 지출)

    repave_cost_per_m2_won : int | None
        ㎡당 재포장 단가 (원). None이면 비용 미산정.
        BE1의 OptimizeRequest.overrides.repave_cost_per_m2_won 에 대응.
        참고 단가 비교에는 출처 ID와 repave_rate_basis="estimated"를 지정한다.

    per_repair_cost_won : int | None
        확인된 작업 건수에 적용하는 고정 보수비 (원). 확인된 미처리 범위에
        작업 증거가 없으면 기본적으로 시설당 1회로 가정하는 사용자 입력 단가다.
        allow_assumed_flat_repair=False이면 작업 근거가 있는 경우만 적용한다.
        확인된 작업 건수는 면적 단가보다 우선한다. 작업 건수를 가정하는
        경우에는 기록된 전체 미처리 면적과 면적 단가를 먼저 적용한다.

    area_proxy_m2_per_completed_record : float | None
        완료 기록 면적의 대푯값을 미처리 시설의 누락 면적에 적용하는 비교용 가정.
        단가, 출처 ID, 완료 기록 기준일과 그 이후인 분석 기준일이 필요하다.

    recurrence_reduction_rate : float | None
        관측 재발 건수를 연간 반복한다고 가정하는 비용·편익 비교를 명시적으로 켠다.
        재발 감소율은 build_candidates()의 절감액 현재가치 산정에 사용된다.

    damage_claim_probability : float | None
        배상 발생 확률 (0~1). None이면 배상 비용 미반영.

    damage_claim_avg_won : int
        배상 1건당 평균금액 (원). 기본값 199만원 (전국 영조물 평균, 계산값).

    Returns
    -------
    dict
        {
            "items": [{
                "cluster_id": str,
                "initial_repair_cost": {
                    "value_won": int | None,
                    "area_m2": float | None,
                    "cost_per_m2_won": int | None,
                    "basis": str,
                    "source_ids": [str],
                    "note": str | None,
                },
                "annual_recurrence_cost": {
                    "value_won": int | None,
                    "recur_count": int | None,
                    "per_repair_won": int | None,
                    "claim_cost_won": int | None,
                    "basis": str,
                    "source_ids": [str],
                    "note": str | None,
                },
                "total_project_cost_won": int | None,
                "warnings": [str],
            }, ...],
            "cost_params_used": {
                "repave_cost_per_m2_won": int | None,
                "per_repair_cost_won": int | None,
                "damage_claim_probability": float | None,
                "damage_claim_avg_won": int,
            },
        }
    """
    items = []
    unit_inputs = {
        "repave_cost_per_m2_won": repave_cost_per_m2_won,
        "per_repair_cost_won": per_repair_cost_won,
        "damage_claim_avg_won": damage_claim_avg_won,
    }
    for field, value in unit_inputs.items():
        if value is not None and (type(value) is not int or value < 0 or (
            field != "damage_claim_avg_won" and value == 0
        )):
            raise ValidationError(f"{field}에 유효한 원 단위 정수를 입력해야 한다", field)
    if damage_claim_avg_won is None:
        raise ValidationError("평균 배상 금액 미입력", "damage_claim_avg_won")
    if damage_claim_probability is not None and (
        type(damage_claim_probability) not in (int, float)
        or not isfinite(damage_claim_probability) or not 0 <= damage_claim_probability <= 1
    ):
        raise ValidationError("damage_claim_probability는 0~1이어야 한다", "damage_claim_probability")
    _validate_recurrence_reduction_rate(recurrence_reduction_rate)
    if unit_cost_source_ids is not None and unit_cost_source_ids != [] and not _valid_source_ids(unit_cost_source_ids):
        raise ValidationError("단가 출처는 문자열 목록이어야 한다", "unit_cost_source_ids")
    if repave_rate_basis not in (BASIS_INPUT, BASIS_ESTIMATED) or (
        repave_rate_basis == BASIS_ESTIMATED and not _valid_source_ids(unit_cost_source_ids)
    ):
        raise ValidationError("참고 단가에는 추정 근거 출처가 필요하다", "repave_rate_basis")
    if type(allow_assumed_flat_repair) is not bool:
        raise ValidationError("정액 시나리오 허용 여부는 참 또는 거짓이어야 한다", "allow_assumed_flat_repair")
    if area_proxy_m2_per_completed_record is not None:
        proxy_sources = area_proxy_source_ids if area_proxy_source_ids is not None else unit_cost_source_ids
        _validate_area_proxy(
            area_proxy_m2_per_completed_record, repave_cost_per_m2_won, proxy_sources,
            area_proxy_completion_cutoff, prediction_date,
        )
        if area_proxy_reference is not None and (
            area_proxy_reference.get("reference_id") not in proxy_sources
            or area_proxy_reference.get("completion_cutoff_inclusive") != area_proxy_completion_cutoff
        ):
            raise ValidationError("면적 근거와 단가 시나리오의 출처·기준일이 일치해야 한다", "area_proxy_reference")

    for c in clusters:
        cid = c.get("id") or c["cluster_id"]
        area = c.get("repair_area_m2")
        recur = c.get("recur_count")
        warnings: list[str] = []
        if area is not None and not _valid_area(area):
            warnings.append("보수 면적 값이 유효하지 않아 미확인 처리")
            area = None
        if recur is not None and (type(recur) is not int or recur < 0):
            warnings.append("재발 건수 값이 유효하지 않아 미확인 처리")
            recur = None

        scoped = c.get("complaint_scope_applied", c.get("completion_status") is not None)
        pending_area = c.get("unresolved_repair_area_m2") if scoped else area
        pending_ids = c.get("unresolved_complaint_ids")
        pending_ids = pending_ids if _valid_source_ids(pending_ids) else []
        if pending_area is not None and not _valid_area(pending_area):
            pending_area = None
            warnings.append("미처리 면적 값이 유효하지 않아 미확인 처리")
        if scoped and (not pending_ids or c.get("completion_status") == "completed"):
            completed = c.get("completion_status") == "completed"
            note = "모든 민원이 완료되어 남은 공사 없음" if completed else "미처리 민원의 상태가 확인되지 않음"
            initial = {
                "value_won": 0 if completed else None,
                "area_m2": 0 if completed else None,
                "cost_per_m2_won": None,
                "basis": BASIS_CALCULATED if completed else BASIS_UNKNOWN,
                "source_ids": [],
                "note": note,
                "estimation_method": None,
                "repair_work_count": None,
                "area_basis": None,
            }
            warnings.append(note)
        else:
            initial = _calc_initial_cost(
                cluster=c, area=pending_area, scoped=scoped, pending_ids=pending_ids,
                repave_cost_per_m2_won=repave_cost_per_m2_won,
                repave_rate_basis=repave_rate_basis,
                per_repair_cost_won=per_repair_cost_won,
                allow_assumed_flat_repair=allow_assumed_flat_repair,
                area_proxy_m2_per_completed_record=area_proxy_m2_per_completed_record,
                warnings=warnings,
            )
            if scoped:
                if pending_area is None and initial["value_won"] is None and repave_cost_per_m2_won is not None:
                    warnings.append("미처리 민원의 남은 면적이 누락되어 군집 전체 면적을 사업비에 사용하지 않음")
                if c.get("completion_status") == "partial":
                    warnings.append("일부 민원 완료. 새 사업비에는 확인된 미처리 작업만 반영")
                if c.get("unknown_complaint_ids"):
                    warnings.append("상태 미확인 민원은 새 사업비 범위에서 제외")

        # --- 향후 재발 예상 보수비 (연간) ---
        annual_recur = _calc_recurrence_cost(
            recur_count=recur,
            initial=initial,
            per_repair_cost_won=per_repair_cost_won,
            recurrence_reduction_rate=recurrence_reduction_rate,
            damage_claim_probability=damage_claim_probability,
            damage_claim_avg_won=damage_claim_avg_won,
            warnings=warnings,
        )

        actual = c.get("actual_repair_cost_won")
        actual_sources = c.get("actual_repair_cost_source_ids")
        historical_actual = None
        if actual is not None:
            if type(actual) is not int or actual < 0 or not _valid_source_ids(actual_sources):
                warnings.append("대상별 실제 지출 값 또는 출처가 유효하지 않아 추정 입력으로 계산")
            else:
                historical_actual = {"value_won": actual, "basis": BASIS_ACTUAL,
                                     "source_ids": list(actual_sources), "note": "대상별 확인된 과거 지출"}
        if initial["basis"] in (BASIS_INPUT, BASIS_ESTIMATED) and unit_cost_source_ids:
            initial["source_ids"] = list(dict.fromkeys([*initial["source_ids"], *unit_cost_source_ids]))
        if initial["estimation_method"] == "completed_record_area_proxy":
            initial["source_ids"] = list(dict.fromkeys([*initial["source_ids"], *proxy_sources]))
            initial["area_reference"] = {
                **(area_proxy_reference or {}),
                "completion_cutoff_inclusive": area_proxy_completion_cutoff,
                "proxy_area_m2_per_completed_record": area_proxy_m2_per_completed_record,
                "retrospective_scenario_only": True,
            }
        if annual_recur["per_repair_won"] is not None:
            annual_recur["source_ids"] = list(dict.fromkeys(annual_recur["source_ids"] + initial["source_ids"]))
        if mock:
            mock_components = (initial, annual_recur) if not scoped or pending_ids else (annual_recur,)
            for component in mock_components:
                if component["value_won"] is not None:
                    component["basis"] = BASIS_MOCK
                    component["note"] = "합성 시연 입력으로 산정"

        total = initial["value_won"]

        items.append({
            "cluster_id": cid,
            "initial_repair_cost": initial,
            "annual_recurrence_cost": annual_recur,
            "historical_actual_repair_cost": historical_actual,
            "total_project_cost_won": total,
            "warnings": warnings,
        })

    return {
        "items": items,
        "metadata": {"source_ids": sorted({
            ref for item in items for field in ("initial_repair_cost", "annual_recurrence_cost")
            for ref in item[field]["source_ids"]
        }), "input_data_basis": "mock" if mock else None},
        "cost_params_used": {
            "repave_cost_per_m2_won": repave_cost_per_m2_won,
            "per_repair_cost_won": per_repair_cost_won,
            "damage_claim_probability": damage_claim_probability,
            "damage_claim_avg_won": damage_claim_avg_won,
            "unit_cost_source_ids": list(unit_cost_source_ids or []),
            "repave_rate_basis": repave_rate_basis,
            "allow_assumed_flat_repair": allow_assumed_flat_repair,
            "area_proxy_m2_per_completed_record": area_proxy_m2_per_completed_record,
            "area_proxy_completion_cutoff": area_proxy_completion_cutoff,
            "area_proxy_source_ids": list(area_proxy_source_ids or []),
            "recurrence_reduction_rate": recurrence_reduction_rate,
        },
    }


def _validate_area_proxy(
    proxy_area: float,
    unit_rate: int | None,
    source_ids: list[str] | None,
    completion_cutoff: str | None,
    prediction_date: str | None,
) -> None:
    if not _valid_area(proxy_area) or proxy_area <= 0 or unit_rate is None or not _valid_source_ids(source_ids):
        raise ValidationError("면적 대푯값, 면적 단가 및 출처가 필요하다", "area_proxy_m2_per_completed_record")
    try:
        cutoff = date.fromisoformat(completion_cutoff)
        as_of = date.fromisoformat(prediction_date)
    except (TypeError, ValueError) as exc:
        raise ValidationError("완료 기록 기준일과 분석 기준일이 필요하다", "area_proxy_completion_cutoff") from exc
    if as_of < cutoff:
        raise ValidationError("분석 기준일 이후의 완료 기록 면적은 사용할 수 없다", "area_proxy_completion_cutoff")


def _calc_initial_cost(
    *,
    cluster: dict[str, Any],
    area: float | None,
    scoped: bool,
    pending_ids: list[str],
    repave_cost_per_m2_won: int | None,
    repave_rate_basis: str,
    per_repair_cost_won: int | None,
    allow_assumed_flat_repair: bool,
    area_proxy_m2_per_completed_record: float | None,
    warnings: list[str],
) -> dict[str, Any]:
    """현재 보수 예상 공사비를 산정한다."""
    work_count, work_sources = None, []
    assumed = False
    if per_repair_cost_won is not None:
        evidence = cluster.get("repair_work_evidence")
        recorded_pending_price = bool(pending_ids) and area is not None and area > 0 and repave_cost_per_m2_won is not None
        if evidence is not None:
            work_count, work_sources = _confirmed_repair_work(evidence, pending_ids)
            if work_count is None:
                warnings.append("정액 작업 건수 또는 출처가 현재 미처리 범위와 일치하지 않음")
        elif not recorded_pending_price:
            if allow_assumed_flat_repair and (pending_ids or (not scoped and not cluster.get("complaint_ids"))):
                work_count, assumed = 1, True
            else:
                warnings.append("미처리 보수 작업 범위 또는 정액 시나리오 확인이 필요함")
    if work_count is not None:
        note = (
            "입력 단가 시나리오: 시설당 보수 작업 1회를 가정함. 실제 작업 건수와 비용은 미확인."
            if assumed else f"출처로 확인한 미처리 보수 작업 {work_count}회에 입력 단가 적용"
        )
        if assumed:
            warnings.append(note)
        return {
            "value_won": work_count * per_repair_cost_won,
            "area_m2": area,
            "cost_per_m2_won": None,
            "basis": BASIS_INPUT,
            "source_ids": work_sources,
            "note": note,
            "estimation_method": "flat_repair_assumption" if assumed else "flat_repair_work",
            "repair_work_count": work_count,
            "area_basis": "recorded" if area is not None else None,
        }

    area_basis = "recorded" if area is not None else None
    method = "measured_area_rate"
    note_prefix = ""
    if area is None and pending_ids and area_proxy_m2_per_completed_record is not None:
        recorded_subtotal = cluster.get("recorded_unresolved_area_subtotal_m2")
        subtotal = recorded_subtotal if _valid_area(recorded_subtotal) else 0
        area = max(subtotal, area_proxy_m2_per_completed_record)
        area_basis = "completed_record_proxy"
        method = "completed_record_area_proxy"
        note_prefix = "완료 기록 면적 대푯값을 사용한 미처리 시설 비교 가정: "
        warnings.append("시설당 완료 기록 1건의 면적 대푯값을 적용하고 알려진 미처리 면적 소계를 보존함")
    if repave_cost_per_m2_won is not None and area is not None:
        value = round(area * repave_cost_per_m2_won)
        return {
            "value_won": value,
            "area_m2": area,
            "cost_per_m2_won": repave_cost_per_m2_won,
            "basis": BASIS_ESTIMATED if method == "completed_record_area_proxy" else repave_rate_basis,
            "source_ids": [],
            "note": f"{note_prefix}보수면적 {area:g}㎡ × {repave_cost_per_m2_won:,}원/㎡",
            "estimation_method": method,
            "repair_work_count": None,
            "area_basis": area_basis,
        }

    if repave_cost_per_m2_won is not None and area is None:
        warnings.append("repair_area_m2 없음, 비용 미산정")

    return {
        "value_won": None,
        "area_m2": area,
        "cost_per_m2_won": repave_cost_per_m2_won,
        "basis": BASIS_UNKNOWN,
        "source_ids": [],
        "note": "단가 또는 면적 미입력",
        "estimation_method": None,
        "repair_work_count": None,
        "area_basis": area_basis,
    }


def _confirmed_repair_work(evidence: Any, pending_ids: list[str]) -> tuple[int | None, list[str]]:
    if not isinstance(evidence, dict) or not pending_ids:
        return None, []
    count, covered, source_ids = (evidence.get(key) for key in ("work_count", "complaint_ids", "source_ids"))
    if (
        type(count) is not int or count <= 0
        or not _valid_source_ids(covered) or set(covered) != set(pending_ids)
        or not _valid_source_ids(source_ids)
    ):
        return None, []
    return count, list(source_ids)


def _calc_recurrence_cost(
    *,
    recur_count: int | None,
    initial: dict[str, Any],
    per_repair_cost_won: int | None,
    recurrence_reduction_rate: float | None,
    damage_claim_probability: float | None,
    damage_claim_avg_won: int,
    warnings: list[str],
) -> dict[str, Any]:
    """향후 재발 시 연간 예상 보수비를 산정한다."""
    if recurrence_reduction_rate is None:
        return {
            "value_won": None,
            "recur_count": recur_count,
            "per_repair_won": None,
            "claim_cost_won": None,
            "basis": BASIS_UNKNOWN,
            "source_ids": [],
            "note": "관측 재발 건수를 쓰는 연간 비용 비교 가정이 미입력됨",
        }
    if recur_count is None:
        return {
            "value_won": None,
            "recur_count": None,
            "per_repair_won": None,
            "claim_cost_won": None,
            "basis": BASIS_UNKNOWN,
            "source_ids": [],
            "note": "재발 건수 미확인",
        }

    if recur_count <= 0:
        return {
            "value_won": 0,
            "recur_count": 0,
            "per_repair_won": None,
            "claim_cost_won": None,
            "basis": BASIS_ESTIMATED,
            "source_ids": [],
            "note": "관측 재발 건수 0건을 연간 반복하는 비교 가정",
        }

    unit_cost = None
    if initial["estimation_method"] in ("flat_repair_assumption", "flat_repair_work"):
        unit_cost = per_repair_cost_won
    elif initial["estimation_method"] in ("measured_area_rate", "completed_record_area_proxy"):
        unit_cost = initial["value_won"]

    repair_total: int | None = None
    if unit_cost is not None:
        repair_total = recur_count * unit_cost

    claim_cost: int | None = None
    if damage_claim_probability is not None:
        claim_cost = round(
            recur_count * damage_claim_probability * damage_claim_avg_won
        )
    else:
        warnings.append("damage_claim_probability 미입력, 배상 비용 미반영")

    total: int | None = None
    if repair_total is not None:
        total = repair_total + (claim_cost if claim_cost is not None else 0)

    basis = BASIS_ESTIMATED if total is not None else BASIS_UNKNOWN

    return {
        "value_won": total,
        "recur_count": recur_count,
        "per_repair_won": unit_cost,
        "claim_cost_won": claim_cost,
        "basis": basis,
        "source_ids": ["S-03"] if claim_cost is not None else [],
        "note": "관측 재발 건수와 보수 단가를 연간 반복하는 비교 가정. 향후 재발률과 실제 원가는 미확인.",
    }
