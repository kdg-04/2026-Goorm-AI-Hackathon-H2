from __future__ import annotations
import logging
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Query

from math import ceil

from app.models.common import (
    PLAN_ID_PATTERN,
    DataMeta,
    DataSource,
    PageMeta,
)
from app.models.report import ComprehensiveReportRequest
from app.engine import adapter as engine
from app.routers.analysis import require_valid_analysis, check_data_version_expired, get_analysis_from_store
from app.routers.budget import get_plan_from_store
from app.services import mock_data

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/reports", tags=["reports"])

_evaluation_store: dict[str, dict] = {}
_report_store: dict[str, dict] = {}


def _generation_fields(report_data: dict) -> dict:
    """report_data에서 generation 메타를 추출하여 report_mode/fallback_reason/model 반환."""
    gen = report_data.get("generation", {})
    mode = gen.get("mode", "TEMPLATE")
    is_generated = mode == "LLM"
    fallback_reason = gen.get("fallback_reason") if mode in ("TEMPLATE", "FALLBACK") else None
    model = gen.get("model") if is_generated else None
    return {
        "report_mode": "generated" if is_generated else "template",
        "fallback_reason": fallback_reason,
        "generation_model": model,
    }


@router.get("/{analysis_id}/evaluation")
def get_evaluation(analysis_id: str):
    if analysis_id in _evaluation_store:
        return _evaluation_store[analysis_id]

    analysis = require_valid_analysis(analysis_id)

    snapshot = analysis.get("complaint_snapshot") or {}

    now = datetime.now(timezone.utc)
    generation_mode = "LLM" if not engine.is_stub() else None
    eval_data = engine.generate_report(
        kind="candidate_assessment",
        complaint_data=snapshot,
        analysis_data=analysis,
        generation_mode=generation_mode,
    )

    is_stub = analysis.get("_stub", False)
    _cleaned = mock_data.is_using_cleaned()
    input_src = DataSource.ACTUAL if _cleaned else DataSource.MOCK

    gen_fields = _generation_fields(eval_data)
    is_generated = gen_fields["report_mode"] == "generated"
    result_src = DataSource.MOCK if is_stub else (
        DataSource.GENERATED if is_generated else DataSource.ESTIMATED
    )
    sim = snapshot.get("data_source") == DataSource.MOCK.value or not _cleaned

    seq_id = analysis_id.replace("A-", "E-")
    result = {
        "evaluation_id": seq_id,
        "analysis_id": analysis_id,
        "complaint_id": analysis["complaint_id"],
        **eval_data,
        **gen_fields,
        "rule_version": analysis.get("rule_version", "v1.0-mock"),
        "data_snapshot_time": analysis["data_snapshot_time"],
        "created_at": now.isoformat(),
        "data_meta": DataMeta(
            data_source=input_src,
            input_source=input_src,
            result_source=result_src,
            snapshot_time=datetime.fromisoformat(analysis["data_snapshot_time"]),
            updated_at=now,
            is_simulation=sim,
        ).model_dump(),
    }

    _evaluation_store[analysis_id] = result
    _report_store[seq_id] = result
    return result


@router.get("", name="list_reports")
def list_reports(
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
):
    items = []
    for rid, r in _report_store.items():
        kind = "evaluation" if rid.startswith("E-") else "comprehensive"
        analysis_id = r.get("analysis_id")
        analysis = get_analysis_from_store(analysis_id) if analysis_id else None
        expired = False
        if analysis is not None:
            expired = check_data_version_expired(analysis)
        items.append({
            "report_id": rid if not rid.startswith("E-") else r.get("evaluation_id", rid),
            "kind": kind,
            "analysis_id": analysis_id,
            "plan_id": r.get("plan_id"),
            "created_at": r.get("created_at"),
            "expired": expired,
        })
    items.sort(key=lambda x: x.get("created_at") or "", reverse=True)
    total = len(items)
    pages = max(1, ceil(total / size))
    start = (page - 1) * size
    page_items = items[start:start + size]
    now = datetime.now(timezone.utc)
    _cleaned = mock_data.is_using_cleaned()
    input_src = DataSource.ACTUAL if _cleaned else DataSource.MOCK
    return {
        "items": page_items,
        "meta": PageMeta(total=total, page=page, size=size, pages=pages).model_dump(),
        "data_meta": DataMeta(
            data_source=input_src,
            input_source=input_src,
            result_source=DataSource.MOCK,
            updated_at=now,
            is_simulation=not _cleaned,
        ).model_dump(),
    }


@router.get("/{report_id}", name="get_report")
def get_report(report_id: str):
    r = _report_store.get(report_id)
    if r is None:
        raise HTTPException(status_code=404, detail=f"보고서 {report_id}을(를) 찾을 수 없습니다")
    return r


@router.post("/comprehensive", status_code=201)
def create_comprehensive_report(body: ComprehensiveReportRequest):
    if not PLAN_ID_PATTERN.match(body.plan_id):
        raise HTTPException(
            status_code=422,
            detail=f"계획 ID 형식이 올바르지 않습니다: '{body.plan_id}'. 형식: P-NNNN",
        )

    report_id = body.plan_id.replace("P-", "RPT-")
    if report_id in _report_store:
        return _report_store[report_id]

    analysis = require_valid_analysis(body.analysis_id)

    plan = get_plan_from_store(body.plan_id)
    if plan is None:
        raise HTTPException(
            status_code=404,
            detail=f"예산 계획 {body.plan_id}을(를) 찾을 수 없습니다. 서버 재시작으로 소실되었을 수 있습니다.",
        )

    plan_analysis_id = plan.get("analysis_id")
    if plan_analysis_id and plan_analysis_id != "none" and plan_analysis_id != body.analysis_id:
        raise HTTPException(
            status_code=409,
            detail=(
                f"계획 {body.plan_id}은 분석 {plan_analysis_id}로 생성되었습니다. "
                f"요청한 분석 ID({body.analysis_id})와 불일치합니다."
            ),
        )

    now = datetime.now(timezone.utc)
    raw_opt = plan.get("_raw_optimize_result")
    has_engine_result = raw_opt and isinstance(raw_opt, dict) and raw_opt.get("budget")
    generation_mode = "LLM" if not engine.is_stub() and has_engine_result else None
    report_data = engine.generate_report(
        kind="budget_summary",
        optimize_result=raw_opt if has_engine_result else plan,
        generation_mode=generation_mode,
    )

    is_stub = plan.get("_stub", False)
    _cleaned = mock_data.is_using_cleaned()
    input_src = DataSource.ACTUAL if _cleaned else DataSource.MOCK

    gen_fields = _generation_fields(report_data)
    is_generated = gen_fields["report_mode"] == "generated"
    result_src = DataSource.MOCK if is_stub else (
        DataSource.GENERATED if is_generated else DataSource.ESTIMATED
    )

    result = {
        "report_id": report_id,
        "analysis_id": body.analysis_id,
        "plan_id": body.plan_id,
        **gen_fields,
        **report_data,
        "rule_version": plan.get("rule_version", "v1.0-mock"),
        "data_snapshot_time": analysis["data_snapshot_time"],
        "reference_date": analysis["data_snapshot_time"],
        "budget": plan["budget"],
        "budget_source": DataSource.MOCK.value,
        "created_at": now.isoformat(),
        "data_meta": DataMeta(
            data_source=input_src,
            input_source=input_src,
            result_source=result_src,
            snapshot_time=datetime.fromisoformat(analysis["data_snapshot_time"]),
            updated_at=now,
            is_simulation=not _cleaned,
        ).model_dump(),
    }
    _report_store[report_id] = result
    return result
