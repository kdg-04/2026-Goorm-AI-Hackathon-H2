from __future__ import annotations
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse

from app.models.common import ANALYSIS_ID_PATTERN, ComplaintStatus, DataMeta, DataSource
from app.models.budget import BudgetOptimizeRequest
from app.engine import adapter as engine
from app.routers.analysis import require_valid_analysis
from app.services import mock_data

router = APIRouter(prefix="/budget", tags=["budget"])

_plan_store: dict[str, dict] = {}


def _build_targets() -> tuple[list[dict], list[dict]]:
    """예산 후보 목록과 보수 완료 제외 목록을 반환한다.

    - 연결 민원 전부 COMPLETED → 제외(보수 완료)
    - 일부만 COMPLETED → 후보 유지, partially_completed=True + completed_count
    - 처리 민원 수는 COMPLETED 아닌 민원만 active_complaint_ids로 집계
    """
    complaints = mock_data.get_all_complaints()
    groups: dict[str, dict] = {}
    for c in complaints:
        rtid = c.get("repair_target_id")
        if rtid is None:
            continue
        if rtid not in groups:
            groups[rtid] = {
                "repair_target_id": rtid,
                "complaint_ids": [],
                "cost": c.get("cost"),
                "cost_source": c.get("cost_source"),
                "cost_unknown_reason": c.get("cost_unknown_reason"),
                "risk_score": c.get("risk_score"),
                "risk_level": c.get("risk_level"),
                "received_at": c.get("received_at"),
                "location": c.get("location"),
                "repair_area_m2": c.get("repair_area_m2"),
                "record_count": c.get("record_count"),
                "recur_count": c.get("recur_count"),
            }
        groups[rtid]["complaint_ids"].append(c["complaint_id"])
        if c.get("cost") is not None and groups[rtid]["cost"] is None:
            groups[rtid]["cost"] = c["cost"]
            groups[rtid]["cost_source"] = c.get("cost_source")
            groups[rtid]["cost_unknown_reason"] = None
        if c.get("received_at") is not None:
            existing = groups[rtid].get("received_at")
            if existing is None or c["received_at"] < existing:
                groups[rtid]["received_at"] = c["received_at"]

    complaint_map = {c["complaint_id"]: c for c in complaints}
    targets: list[dict] = []
    completed_excluded: list[dict] = []

    for rtid, t in groups.items():
        cids = t["complaint_ids"]
        statuses = [complaint_map[cid].get("status") for cid in cids]
        completed_count = sum(1 for s in statuses if s == ComplaintStatus.COMPLETED.value)
        all_completed = completed_count == len(cids)

        if all_completed:
            completed_excluded.append({
                "repair_target_id": rtid,
                "complaint_ids": cids,
                "estimated_cost": t.get("cost"),
                "cost_source": t.get("cost_source"),
                "cost_unknown_reason": t.get("cost_unknown_reason"),
                "risk_score": t.get("risk_score"),
                "risk_score_source": None,
                "risk_score_unknown_reason": "보수 완료 — 평가 불필요" if t.get("risk_score") is None else None,
                "risk_level": t.get("risk_level"),
                "reason": "보수 완료 — 연결 민원 전부 COMPLETED",
            })
            continue

        active_ids = [cid for cid in cids if complaint_map[cid].get("status") != ComplaintStatus.COMPLETED.value]
        t["active_complaint_ids"] = active_ids
        if completed_count > 0:
            t["partially_completed"] = True
            t["completed_count"] = completed_count
        targets.append(t)

    return targets, completed_excluded


def _build_complaint_maps(complaints: list[dict]) -> tuple[
    dict[str, str | None],
    dict[str, float | None],
    dict[str, str | None],
]:
    """전체 민원에서 complaint_statuses, complaint_repair_areas_m2, complaint_received_dates를 생성."""
    statuses: dict[str, str | None] = {}
    areas: dict[str, float | None] = {}
    dates: dict[str, str | None] = {}
    for c in complaints:
        cid = c.get("complaint_id")
        if cid is None:
            continue
        statuses[cid] = c.get("status")
        area = c.get("repair_area_m2")
        areas[cid] = float(area) if area is not None else None
        dates[cid] = c.get("received_at")
    return statuses, areas, dates


def _count_high_risk(items: list[dict]) -> tuple[int, int]:
    """risk_level HIGH/CRITICAL 건수와 등급 미확인 건수를 반환."""
    high = sum(1 for i in items if i.get("risk_level") in ("HIGH", "CRITICAL"))
    unknown = sum(1 for i in items if i.get("risk_level") is None)
    return high, unknown


@router.post("/optimize", status_code=201)
def optimize_budget(body: BudgetOptimizeRequest):
    if body.analysis_id is not None:
        require_valid_analysis(body.analysis_id)

    targets, completed_excluded = _build_targets()

    assumptions = dict(body.assumptions) if body.assumptions else {}
    if body.recurrence_reduction_rate is not None:
        assumptions.setdefault("recurrence_reduction_rate", body.recurrence_reduction_rate)
    if body.per_repair_cost_won is not None:
        assumptions.setdefault("recurrence_cost_per_repair_won", body.per_repair_cost_won)

    if engine.is_stub():
        result = engine.optimize_budget(
            body.budget,
            targets,
            body.include_safety_mandatory,
            repave_cost_per_m2_won=body.repave_cost_per_m2_won,
            per_repair_cost_won=body.per_repair_cost_won,
        )
        result["unselected"].extend(completed_excluded)
    else:
        all_complaints = mock_data.get_all_complaints()
        complaint_statuses, complaint_areas, complaint_dates = _build_complaint_maps(all_complaints)

        engine_clusters = engine.load_engine_clusters()

        result = engine.optimize_budget(
            body.budget,
            targets,
            body.include_safety_mandatory,
            repave_cost_per_m2_won=body.repave_cost_per_m2_won,
            per_repair_cost_won=body.per_repair_cost_won,
            recurrence_reduction_rate=body.recurrence_reduction_rate,
            allow_assumed_flat_repair=body.allow_assumed_flat_repair,
            weights=body.weights,
            must_include=body.must_include,
            exclude=body.exclude,
            assumptions=assumptions if assumptions else None,
            complaint_statuses=complaint_statuses,
            complaint_repair_areas_m2=complaint_areas,
            complaint_received_dates=complaint_dates,
            engine_clusters=engine_clusters,
        )

    now = datetime.now(timezone.utc)
    seq = len(_plan_store) + 1
    plan_id = f"P-{seq:04d}"

    engine_status = result.get("status", "optimal")
    is_unknown_status = engine_status == "unknown"

    optimized_high_risk, optimized_risk_unknown = _count_high_risk(result["selected"])

    if engine.is_stub():
        by_received = sorted(
            [t for t in targets if t.get("cost") is not None],
            key=lambda t: t.get("received_at") or "",
        )
        baseline_selected = []
        baseline_running = 0
        for t in by_received:
            if baseline_running + t["cost"] <= body.budget:
                baseline_running += t["cost"]
                baseline_selected.append(t)
        baseline_high_risk, baseline_risk_unknown = _count_high_risk(baseline_selected)
        baseline_comparison = {
            "optimized_targets_count": len(result["selected"]),
            "optimized_complaints_resolved": sum(
                len(s.get("active_complaint_ids", s.get("complaint_ids", []))) for s in result["selected"]
            ),
            "optimized_cost": result["total_cost"],
            "optimized_high_risk_resolved": optimized_high_risk,
            "optimized_risk_unknown_count": optimized_risk_unknown,
            "baseline_targets_count": len(baseline_selected),
            "baseline_complaints_resolved": sum(
                len(t.get("active_complaint_ids", t.get("complaint_ids", []))) for t in baseline_selected
            ),
            "baseline_cost": baseline_running,
            "baseline_high_risk_resolved": baseline_high_risk,
            "baseline_risk_unknown_count": baseline_risk_unknown,
            "baseline_assumption": "접수순(received_at 오름차순) 선정 — 위험도 미고려, Mock 가정",
            "baseline_source": DataSource.MOCK.value,
        }
    else:
        engine_baseline = result.get("baseline_comparison")
        if engine_baseline is not None:
            baseline_comparison = engine_baseline
        elif not result["selected"] or is_unknown_status:
            baseline_comparison = {
                "optimized_targets_count": len(result["selected"]),
                "optimized_complaints_resolved": 0,
                "optimized_cost": result["total_cost"],
                "optimized_high_risk_resolved": 0,
                "optimized_risk_unknown_count": 0,
                "baseline_targets_count": 0,
                "baseline_complaints_resolved": 0,
                "baseline_cost": 0,
                "baseline_high_risk_resolved": 0,
                "baseline_risk_unknown_count": 0,
                "baseline_assumption": "후보 없음 — 기준선 비교 불가",
                "baseline_source": DataSource.MOCK.value,
                "status": engine_status,
                "no_candidates_reason": result.get("infeasible_reason", "유효한 후보 없음"),
            }
        else:
            baseline_comparison = {}

    plan = {
        "plan_id": plan_id,
        "status": engine_status,
        "analysis_id": body.analysis_id or "none",
        "budget": body.budget,
        "total_cost": result["total_cost"],
        "remaining_budget": result["remaining_budget"],
        "feasible": result["feasible"],
        "infeasible_reason": result["infeasible_reason"],
        "selected": result["selected"],
        "unselected": result["unselected"],
        "completed_targets": result.get("completed_targets", []),
        "safety_mandatory_cost": result["safety_mandatory_cost"],
        "safety_mandatory_count": result["safety_mandatory_count"],
        "baseline_comparison": baseline_comparison,
        "complaint_summary": result.get("complaint_summary"),
        "benefit_summary": result.get("benefit_summary"),
        "unresolved_must_include": result.get("unresolved_must_include"),
        "weights_used": result.get("weights_used"),
        "assumptions_used": assumptions if assumptions else None,
        "weights_source": result.get("weights_source"),
        "method_fallback_reason": result.get("method_fallback_reason"),
        "data_snapshot_time": now.isoformat(),
        "rule_version": result["rule_version"],
        "ai_generated": result["ai_generated"],
        "_stub": result.get("_stub", False),
        "_stub_note": result.get("_stub_note"),
        "_raw_optimize_result": result.get("_raw_optimize_result"),
        "created_at": now.isoformat(),
        "data_meta": _build_budget_data_meta(now).model_dump(),
    }

    _plan_store[plan_id] = plan

    if is_unknown_status:
        return JSONResponse(status_code=200, content=plan)
    return plan


def _build_budget_data_meta(now) -> DataMeta:
    _cleaned = mock_data.is_using_cleaned()
    input_src = DataSource.ACTUAL if _cleaned else DataSource.MOCK
    result_src = DataSource.MOCK if engine.is_stub() else DataSource.ESTIMATED
    return DataMeta(
        data_source=input_src,
        input_source=input_src,
        result_source=result_src,
        snapshot_time=now,
        updated_at=now,
        is_simulation=not _cleaned,
    )


def get_plan_from_store(plan_id: str) -> dict | None:
    return _plan_store.get(plan_id)
