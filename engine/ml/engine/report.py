"""Render stored CityFlow snapshots without recalculating figures."""

from __future__ import annotations

from copy import deepcopy
from decimal import Decimal
from html import escape
import json
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from ml.engine.types import EngineError, ValidationError

_TEMPLATE_DIR = Path(__file__).resolve().parents[1] / "templates"
_REPORT_TITLES = {
    "budget_summary": "잔여 예산 최적화 결과 보고서",
    "candidate_assessment": "보수 대상 개별 평가서",
}
_BASIS_LABELS = {
    "actual": "ACTUAL · 확인된 실제 기록",
    "estimated": "ESTIMATED · 추정",
    "official_estimated": "ESTIMATED · 공개 단가 기반 추정",
    "input": "INPUT · 담당자 입력",
    "mock": "MOCK · 시연용 가정",
    "unknown": "UNKNOWN · 미확인",
    "reference": "REFERENCE · 참조",
    "measured": "실측",
    "published": "발표치",
    "calculated": "계산값",
    "assumed": "예시 가정",
}
_STATUS_LABELS = {
    "optimal": "최적해 확인", "feasible": "실행 가능한 해 · 최적성 미확인",
    "infeasible": "조건을 만족하는 조합 없음", "unknown": "해결 여부 미확인 · 확정안 아님",
    "no_candidates": "계산 가능한 후보 없음", "not_available": "미확인",
    "completed": "완료", "partial": "일부 완료", "unresolved": "미처리",
}
_HOLD_LABELS = {
    "input_needed": "입력 필요", "period_unverified": "집계기간 확인 필요",
    "duplicate_possible": "중복 가능 · 현장 확인", "excluded": "요청에 따라 제외",
    "cost_invalid": "사업비 확인 필요", "benefit_unknown": "편익 미확인",
    "repair_completed": "보수 완료", "complaint_status_unknown": "민원 상태 미확인",
    "not_selected": "제약 내 최적화에서 미선정",
}
_METHOD_LABELS = {"rule": "규칙 기반 위험 평가", "model": "모델 기반 위험 평가"}
_COST_METHOD_LABELS = {
    "measured_area_rate": "기록 면적 × 비교 단가",
    "completed_record_area_proxy": "완료 민원 기록 기준 대리 면적 × 비교 단가",
    "flat_repair_work": "작업 건수 × 담당자 입력 단가",
    "flat_repair_assumption": "가정한 작업 건수 × 담당자 입력 단가",
}


def generate_report(
    *,
    optimize_result: dict[str, Any],
    comparison: dict[str, Any] | None = None,
    risk_assessment: dict[str, Any] | None = None,
    cost_estimation: dict[str, Any] | None = None,
    kind: str = "budget_summary",
    format: str = "html",
    template_mode: bool = True,
    candidate_snapshot: dict[str, Any] | None = None,
    cost_scenarios: dict[str, Any] | None = None,
    sensitivity: dict[str, Any] | None = None,
    generation_mode: str | None = None,
) -> dict[str, Any]:
    """Render one saved result, optionally with verified LLM narration."""
    if not template_mode:
        raise EngineError("template_mode=True를 유지하고 생성형 AI를 사용하려면 generation_mode='LLM'을 지정하십시오.")
    if generation_mode not in (None, "TEMPLATE", "LLM"):
        raise ValidationError("보고서 생성 모드는 TEMPLATE 또는 LLM이어야 한다", "generation_mode")
    if kind not in _REPORT_TITLES:
        raise EngineError(f"알 수 없는 보고서 종류: {kind}")
    if format not in ("dict", "html"):
        raise EngineError(f"지원하지 않는 형식: {format}")
    result = optimize_result or {}
    risk = risk_assessment or {}
    cost = cost_estimation or {}
    candidate = candidate_snapshot or {}
    scenario_snapshot = cost_scenarios if cost_scenarios is not None else result.get("cost_scenarios")
    sensitivity_snapshot = sensitivity if sensitivity is not None else result.get("sensitivity")
    if kind == "budget_summary":
        if comparison is None and isinstance(result.get("baseline_comparison"), dict):
            comparison = result["baseline_comparison"]
        body = _budget(result, comparison)
        body["cost_scenarios"] = scenario_snapshot or {}
        body["sensitivity"] = sensitivity_snapshot or {}
        snapshots = (result, risk, cost, comparison, scenario_snapshot, sensitivity_snapshot)
    else:
        body = _assessment(result, risk, cost, candidate)
        snapshots = (body, candidate, risk.get("metadata"), cost.get("metadata"))
    body["cost_parameters"] = cost.get("cost_params_used") or {}
    snapshots = (*snapshots, body["cost_parameters"])
    body = deepcopy({
        **body, "title": _REPORT_TITLES[kind], "sources": _collect_sources(snapshots),
        "data_as_of": result.get("data_as_of") or candidate.get("data_as_of") or risk.get("data_as_of") or {},
        "result_id": result.get("result_id"),
        "data_version": result.get("data_version") or candidate.get("data_version"),
        "validation_snapshot": result.get("validation_snapshot") or candidate.get("validation_snapshot") or {},
        "warnings": _warnings(result, risk.get("metadata"), cost.get("metadata"), candidate, comparison),
    })
    from ml.engine.report_llm import generate_report_narrative, template_generation

    if generation_mode == "LLM":
        grounding_body = body if kind == "budget_summary" else {**body, "scenario_mode": result.get("scenario_mode")}
        narrative, generation = generate_report_narrative(kind=kind, body=grounding_body)
        body["report_generation_mode"] = generation["mode"]
        if narrative is not None:
            body["ai_narrative"] = narrative
    else:
        generation = template_generation()
    is_ai = generation["mode"] == "LLM"
    return {"kind": kind, "format": format, "template_mode": not is_ai, "ai_generated": is_ai,
            "content": body if format == "dict" else _render(body, kind),
            "data_as_of": body["data_as_of"], "sources": body["sources"], "warnings": body["warnings"],
            "generation": generation}


def _budget(result: dict, comparison: dict | None) -> dict[str, Any]:
    budget = result.get("budget") or {}
    status = result.get("status")
    selected = result.get("selected") or []
    if status in {"unknown", "infeasible", "no_candidates"}:
        # A stale selected/comparison snapshot cannot turn a blocked run into an executable plan.
        selected, comparison = [], None
    held = result.get("held") or []
    request = result.get("request") or {}
    data = {
        "summary": {
            "status": status, "budget_input_won": budget.get("input_won"),
            "budget_spent_won": budget.get("spent_won"), "budget_remaining_won": budget.get("remaining_won"),
            "selected_count": len(selected) if result.get("selected") is not None else None,
            "held_count": len(held) if result.get("held") is not None else None,
            "complaint_summary": result.get("complaint_summary") or {},
            "complaint_overview": result.get("complaint_overview") or {},
            "benefit_summary": result.get("benefit_summary") or {},
        },
        "selected": [{**row, "rank": row.get("rank", rank)} for rank, row in enumerate(selected, 1)],
        "held": held, "unresolved_must_include": result.get("unresolved_must_include") or [],
        "assumptions": result.get("assumptions_used") or {}, "request": request,
        "weights": result.get("weights_used") or request.get("weights") or {},
        "by_sector": result.get("by_sector") or {}, "grant_review": result.get("grant_review") or {},
        "solver": result.get("solver") or {},
        "selection_objective": result.get("selection_objective"),
        "scenario_mode": result.get("scenario_mode"),
    }
    if comparison is not None:
        data["comparison"] = {"cityflow": comparison.get("cityflow") or {},
                              "baselines": comparison.get("baselines") or {},
                              "note": comparison.get("comparison_note"),
                              "warnings": comparison.get("warnings") or []}
    return data


def _assessment(result: dict, risk: dict, cost: dict, candidate: dict) -> dict[str, Any]:
    cid = candidate.get("id") or candidate.get("candidate_id")

    def items(snapshot: dict) -> list[dict]:
        return [row for row in snapshot.get("items") or []
                if not cid or row.get("cluster_id", row.get("candidate_id")) == cid]

    cost_items = items(cost)
    if not cost_items and cid and candidate.get("cost_estimation_method"):
        cost_items = [{
            "cluster_id": cid,
            "initial_repair_cost": {
                "value_won": candidate.get("total_project_cost_won"),
                "basis": candidate.get("cost_basis"),
                "estimation_method": candidate["cost_estimation_method"],
                "area_m2": candidate.get("cost_area_m2"),
                "area_basis": candidate.get("cost_area_basis"),
                "area_reference": candidate.get("cost_area_reference"),
                "repair_work_count": candidate.get("cost_repair_work_count"),
                "source_ids": candidate.get("source_ids") or [],
                "note": candidate.get("cost_note"),
            },
        }]
    return {
        "candidate": candidate, "risk": items(risk), "cost": cost_items,
        "risk_metadata": risk.get("metadata") or {},
        "optimize_status": result.get("status"), "assumptions": result.get("assumptions_used") or {},
        "selected": [row for row in result.get("selected") or [] if cid and row.get("candidate_id") == cid],
        "held": [row for row in result.get("held") or [] if cid and row.get("candidate_id") == cid],
        "sources": result.get("sources") or [],
    }


def _warnings(*snapshots: dict | None) -> list[str]:
    warnings = []
    for snapshot in snapshots:
        if snapshot:
            warnings.extend(snapshot.get("warnings") or [])
    return list(dict.fromkeys(warnings))


def _collect_sources(snapshots: tuple) -> list[dict]:
    sources: dict[str, dict] = {}
    references: dict[str, None] = {}

    def visit(value: Any) -> None:
        if isinstance(value, dict):
            for source in value.get("sources") or []:
                if isinstance(source, dict) and isinstance(source.get("id"), str) and source["id"]:
                    sources.setdefault(source["id"], source)
            source_id = value.get("source_id")
            if isinstance(source_id, str) and source_id:
                references.setdefault(source_id, None)
                if value.get("source_url"):
                    sources.setdefault(source_id, {"id": source_id, "url": value["source_url"],
                                                   "title": value.get("source_location")})
            for ref in value.get("source_ids") or []:
                if isinstance(ref, str) and ref:
                    references.setdefault(ref, None)
            for key, child in value.items():
                if key not in ("sources", "source_ids"):
                    visit(child)
        elif isinstance(value, (list, tuple)):
            for child in value:
                visit(child)

    visit(snapshots)
    for ref in references:
        sources.setdefault(ref, {"id": ref})
    return list(sources.values())


def _source_url(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    try:
        url = urlsplit(value)
    except ValueError:
        return None
    return value if url.scheme in ("http", "https") and url.hostname and url.username is None else None


def _render(body: dict, kind: str) -> str:
    try:
        from jinja2 import Environment, FileSystemLoader
    except ImportError:
        return f"<pre>{escape(json.dumps(body, ensure_ascii=False, indent=2))}</pre>"
    env = Environment(loader=FileSystemLoader(_TEMPLATE_DIR), autoescape=True, trim_blocks=True, lstrip_blocks=True)
    env.filters.update(
        shown=lambda value, missing="미확인": missing if value is None else value,
        won=lambda value, missing="미확인": missing if value is None else f"{value:,}원",
        qty=lambda value, unit="건": "미확인" if value is None else f"{value:,}{unit}",
        basis=lambda value: _BASIS_LABELS.get(str(value).lower(), value) if value is not None else "UNKNOWN · 미확인",
        percent=lambda value: "미확인" if value is None else f"{Decimal(str(value)) * 100:f}%",
        status=lambda value: _STATUS_LABELS.get(value, value or "미확인"),
        hold=lambda value: _HOLD_LABELS.get(value, value or "미확인"),
        method=lambda value: _METHOD_LABELS.get(value, value or "미확인"),
        cost_method=lambda value: _COST_METHOD_LABELS.get(str(value), "미확인"),
        source_url=_source_url,
    )
    return env.get_template(f"{kind}.html").render(
        data=body, source_index={source["id"]: index for index, source in enumerate(body["sources"], 1)}
    )
