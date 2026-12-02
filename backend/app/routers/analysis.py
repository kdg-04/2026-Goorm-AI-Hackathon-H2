from __future__ import annotations
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException

from app.models.common import (
    ANALYSIS_ID_PATTERN,
    COMPLAINT_ID_PATTERN,
    DataMeta,
    DataSource,
)
from app.models.analysis import AnalysisRequest
from app.engine import adapter as engine
from app.services import mock_data

router = APIRouter(prefix="/analysis", tags=["analysis"])

_analysis_store: dict[str, dict] = {}
_batch_done = False


def _ensure_batch_risk():
    """첫 분석 요청 시 전체 민원을 배치 위험 평가 → 캐시에 저장."""
    global _batch_done
    if _batch_done:
        return
    all_complaints = mock_data.get_all_complaints()
    if all_complaints:
        engine.assess_risk_batch(all_complaints)
    _batch_done = True


@router.post("", status_code=201)
def request_analysis(body: AnalysisRequest):
    if not COMPLAINT_ID_PATTERN.match(body.complaint_id):
        raise HTTPException(
            status_code=422,
            detail=f"민원 ID 형식이 올바르지 않습니다: '{body.complaint_id}'. 형식: C-NNNN",
        )

    complaint = mock_data.get_complaint_by_id(body.complaint_id)
    if complaint is None:
        raise HTTPException(
            status_code=404,
            detail=f"민원 {body.complaint_id}을(를) 찾을 수 없습니다",
        )

    _ensure_batch_risk()

    now = datetime.now(timezone.utc)
    seq = len(_analysis_store) + 1
    analysis_id = f"A-{seq:04d}"

    risk = engine.assess_risk(complaint)

    is_stub = risk.get("_stub", False)
    score_source = risk.get("risk_score_source", DataSource.MOCK.value) if not is_stub else DataSource.MOCK.value
    if risk["risk_score"] is None:
        score_source = None

    level_source = score_source if risk["risk_level"] is not None else None

    data_version = mock_data.get_data_version()
    _cleaned = mock_data.is_using_cleaned()
    input_src = DataSource.ACTUAL if _cleaned else DataSource.MOCK
    result_src = DataSource.MOCK if is_stub else DataSource.ESTIMATED

    complaint_snapshot = {
        "complaint_id": complaint["complaint_id"],
        "status": complaint.get("status"),
        "location": complaint.get("location"),
        "repair_area_m2": complaint.get("repair_area_m2"),
        "data_source": complaint.get("data_source"),
    }

    result = {
        "analysis_id": analysis_id,
        "complaint_id": body.complaint_id,
        "complaint_snapshot": complaint_snapshot,
        "risk_score": risk["risk_score"],
        "risk_score_source": score_source,
        "risk_score_unknown_reason": None if risk["risk_score"] is not None else "위험 점수 미산정 — 현장 확인 필요",
        "method": risk.get("method"),
        "risk_level": risk["risk_level"],
        "risk_level_source": level_source,
        "risk_level_unknown_reason": risk.get("risk_level_unknown_reason") or (None if risk["risk_level"] is not None else "위험 등급 미산정 — 현장 확인 필요"),
        "engine_risk_level": risk.get("engine_risk_level"),
        "risk_factors": risk["risk_factors"],
        "data_snapshot_time": now.isoformat(),
        "data_version": data_version,
        "rule_version": risk["rule_version"],
        "expired": False,
        "expired_reason": None,
        "ai_generated": risk["ai_generated"],
        "_stub": is_stub,
        "_stub_note": risk.get("_stub_note"),
        "created_at": now.isoformat(),
        "data_meta": DataMeta(
            data_source=input_src,
            input_source=input_src,
            result_source=result_src,
            snapshot_time=now,
            updated_at=now,
            is_simulation=not _cleaned,
        ).model_dump(),
    }

    _analysis_store[analysis_id] = result
    return result


@router.get("/{analysis_id}")
def get_analysis(analysis_id: str):
    return require_valid_analysis(analysis_id)


def get_analysis_from_store(analysis_id: str) -> dict | None:
    return _analysis_store.get(analysis_id)


def check_data_version_expired(analysis: dict) -> bool:
    """data_version이 바뀌었으면 만료 처리하고 True 반환."""
    current_version = mock_data.get_data_version()
    stored_version = analysis.get("data_version")
    if current_version and stored_version and current_version != stored_version:
        analysis["expired"] = True
        analysis["expired_reason"] = f"데이터 버전 변경: {stored_version} → {current_version}"
    return analysis.get("expired", False)


def require_valid_analysis(analysis_id: str) -> dict:
    """분석 결과를 가져오고 만료 검증. 없거나 만료면 HTTPException."""
    if not ANALYSIS_ID_PATTERN.match(analysis_id):
        raise HTTPException(
            status_code=422,
            detail=f"분석 ID 형식이 올바르지 않습니다: '{analysis_id}'. 형식: A-NNNN",
        )
    analysis = _analysis_store.get(analysis_id)
    if analysis is None:
        raise HTTPException(
            status_code=404,
            detail=f"분석 결과 {analysis_id}을(를) 찾을 수 없습니다. 서버 재시작으로 소실되었을 수 있습니다. 재분석을 요청하세요.",
        )
    if check_data_version_expired(analysis):
        raise HTTPException(
            status_code=409,
            detail=f"분석 결과 {analysis_id}이(가) 만료되었습니다: {analysis.get('expired_reason', '데이터 변경')}. 재분석을 요청하세요.",
        )
    return analysis


def expire_analysis(analysis_id: str, reason: str) -> bool:
    result = _analysis_store.get(analysis_id)
    if result is None:
        return False
    result["expired"] = True
    result["expired_reason"] = reason
    return True
