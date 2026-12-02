from __future__ import annotations
"""팀장 AI/분석 엔진 stub — 실제 엔진 연결 전까지 Mock 결과를 반환한다.

모든 반환값은 임시(MOCK)이며, 실제 팀장 엔진 연결 시 이 파일 전체를 교체한다.
위험도·비용·최적화 로직은 팀장 담당이므로 여기서는 단순 정렬만 사용한다.
"""

from typing import Any

_STUB_NOTE = "stub 임시 결과 — 팀장 엔진 연결 전"


def assess_risk(complaint_data: dict[str, Any]) -> dict[str, Any]:
    return {
        "risk_score": complaint_data.get("risk_score", 50.0),
        "risk_level": complaint_data.get("risk_level", "MEDIUM"),
        "risk_factors": [
            {
                "factor_name": "파손 심각도",
                "value": complaint_data.get("damage_type", "OTHER"),
                "weight": 0.3,
                "description": f"Mock 평가 ({_STUB_NOTE})",
                "data_source": "MOCK",
            },
            {
                "factor_name": "미처리 기간",
                "value": "알 수 없음",
                "weight": 0.2,
                "description": f"Mock 평가 ({_STUB_NOTE})",
                "data_source": "MOCK",
            },
        ],
        "ai_generated": False,
        "rule_version": "v1.0-mock",
        "_stub": True,
        "_stub_note": _STUB_NOTE,
    }


def estimate_cost(target_data: dict[str, Any]) -> dict[str, Any]:
    return {
        "cost": target_data.get("cost"),
        "cost_source": target_data.get("cost_source", "MOCK"),
        "cost_unknown_reason": target_data.get("cost_unknown_reason"),
        "uncertainty": "Mock 추정으로 불확실성 높음",
        "_stub": True,
        "_stub_note": _STUB_NOTE,
    }


def optimize_budget(
    budget: int,
    targets: list[dict[str, Any]],
    include_safety_mandatory: bool = True,
) -> dict[str, Any]:
    selected = []
    unselected = []
    total_cost = 0
    safety_cost = 0
    safety_count = 0

    has_score = [t for t in targets if t.get("risk_score") is not None]
    no_score = [t for t in targets if t.get("risk_score") is None]
    sorted_targets = sorted(
        has_score, key=lambda t: t["risk_score"], reverse=True
    )

    for t in no_score:
        unselected.append(
            {
                "repair_target_id": t["repair_target_id"],
                "complaint_ids": t.get("complaint_ids", []),
                "active_complaint_ids": t.get("active_complaint_ids", t.get("complaint_ids", [])),
                "estimated_cost": t.get("cost"),
                "cost_source": t.get("cost_source"),
                "cost_unknown_reason": t.get("cost_unknown_reason"),
                "risk_score": None,
                "risk_score_source": None,
                "risk_score_unknown_reason": "위험 점수 없음, 현장 확인 필요",
                "risk_level": t.get("risk_level"),
                "risk_level_source": t.get("risk_level_source"),
                "reason": "위험 점수 미확인으로 자동 선정 불가 — 현장 확인 필요",
            }
        )

    for t in sorted_targets:
        cost = t.get("cost")
        is_critical = t.get("risk_level") in ("CRITICAL",)
        is_safety = is_critical and include_safety_mandatory

        if cost is None:
            unselected.append(
                {
                    "repair_target_id": t["repair_target_id"],
                    "complaint_ids": t.get("complaint_ids", []),
                    "active_complaint_ids": t.get("active_complaint_ids", t.get("complaint_ids", [])),
                    "estimated_cost": None,
                    "cost_source": None,
                    "cost_unknown_reason": t.get(
                        "cost_unknown_reason", "비용 미확인"
                    ),
                    "risk_score": t.get("risk_score"),
                    "risk_score_source": "MOCK",
                    "risk_score_unknown_reason": None,
                    "risk_level": t.get("risk_level"),
                    "risk_level_source": t.get("risk_level_source"),
                    "reason": "비용 미확인으로 계획 편입 불가",
                }
            )
            continue

        if total_cost + cost <= budget:
            total_cost += cost
            if is_safety:
                safety_cost += cost
                safety_count += 1
            selected.append(
                {
                    "repair_target_id": t["repair_target_id"],
                    "complaint_ids": t.get("complaint_ids", []),
                    "active_complaint_ids": t.get("active_complaint_ids", t.get("complaint_ids", [])),
                    "estimated_cost": cost,
                    "cost_source": t.get("cost_source", "MOCK"),
                    "cost_unknown_reason": None,
                    "risk_score": t.get("risk_score"),
                    "risk_score_source": "MOCK",
                    "risk_score_unknown_reason": None,
                    "risk_level": t.get("risk_level"),
                    "risk_level_source": t.get("risk_level_source"),
                    "reason": f"위험도 우선 선정 ({_STUB_NOTE})",
                    "is_safety_mandatory": is_safety,
                }
            )
        else:
            unselected.append(
                {
                    "repair_target_id": t["repair_target_id"],
                    "complaint_ids": t.get("complaint_ids", []),
                    "active_complaint_ids": t.get("active_complaint_ids", t.get("complaint_ids", [])),
                    "estimated_cost": cost,
                    "cost_source": t.get("cost_source", "MOCK"),
                    "cost_unknown_reason": None,
                    "risk_score": t.get("risk_score"),
                    "risk_score_source": "MOCK",
                    "risk_score_unknown_reason": None,
                    "risk_level": t.get("risk_level"),
                    "risk_level_source": t.get("risk_level_source"),
                    "reason": "예산 초과",
                }
            )

    all_targets_combined = has_score + no_score
    critical_no_cost = sum(
        1 for t in all_targets_combined
        if t.get("risk_level") == "CRITICAL" and t.get("cost") is None
    )
    mandatory_total = sum(
        t.get("cost", 0)
        for t in all_targets_combined
        if t.get("risk_level") == "CRITICAL" and t.get("cost") is not None
    )

    if critical_no_cost > 0:
        feasible = None
        infeasible_reason = (
            f"필수 안전조치 대상 중 비용 미상 {critical_no_cost}건 — "
            f"현장 확인 전 실행 가능 여부 판단 불가"
        )
    elif mandatory_total > budget:
        feasible = False
        infeasible_reason = (
            f"필수 안전조치 비용({mandatory_total:,}원)이 "
            f"예산({budget:,}원)을 초과합니다"
        )
    else:
        feasible = True
        infeasible_reason = None

    return {
        "selected": selected,
        "unselected": unselected,
        "total_cost": total_cost,
        "remaining_budget": budget - total_cost,
        "safety_mandatory_cost": safety_cost,
        "safety_mandatory_count": safety_count,
        "feasible": feasible,
        "infeasible_reason": infeasible_reason,
        "ai_generated": False,
        "rule_version": "v1.0-mock",
        "_stub": True,
        "_stub_note": _STUB_NOTE,
    }


def generate_evaluation(
    complaint_data: dict[str, Any], analysis_data: dict[str, Any]
) -> dict[str, Any]:
    return {
        "complaint_summary": {
            "complaint_id": complaint_data.get("complaint_id"),
            "damage_type": complaint_data.get("damage_type"),
            "description": complaint_data.get("description"),
            "status": complaint_data.get("status"),
        },
        "damage_assessment": {
            "type": complaint_data.get("damage_type"),
            "severity": analysis_data.get("risk_level", "UNKNOWN"),
        },
        "risk_assessment": {
            "score": analysis_data.get("risk_score"),
            "level": analysis_data.get("risk_level"),
            "factors": analysis_data.get("risk_factors", []),
        },
        "accident_history": {
            "nearby_incidents": complaint_data.get("accident_history_nearby", []),
            "note": "주변 사고 이력이며 해당 파손의 직접 원인이 아닙니다",
        },
        "vulnerable_exposure": {
            "nearby_facilities": complaint_data.get(
                "vulnerable_facilities_nearby", []
            ),
        },
        "unresolved_duration": {
            "days": complaint_data.get("days_unresolved"),
        },
        "factor_details": analysis_data.get("risk_factors", []),
        "missing_data": _find_missing(complaint_data),
        "recommendations": [f"현장 확인 후 최종 보수 방법 결정 필요 ({_STUB_NOTE})"],
        "ai_generated": False,
        "fallback_used": True,
        "fallback_reason": f"팀장 엔진 미연결 — Mock 서식 사용 ({_STUB_NOTE})",
        "_stub": True,
        "_stub_note": _STUB_NOTE,
    }


def generate_comprehensive_report(
    plan_data: dict[str, Any], analysis_id: str
) -> dict[str, Any]:
    return {
        "title": f"도로 파손 보수 계획 종합 보고서 ({_STUB_NOTE})",
        "purpose": "잔여 예산 내 도로 파손 보수 우선순위 계획 수립",
        "selected_summary": {
            "count": len(plan_data.get("selected", [])),
            "total_cost": plan_data.get("total_cost", 0),
        },
        "unselected_summary": {
            "count": len(plan_data.get("unselected", [])),
        },
        "cost_summary": {
            "budget": plan_data.get("budget", 0),
            "total_cost": plan_data.get("total_cost", 0),
            "remaining": plan_data.get("remaining_budget", 0),
        },
        "comparison_summary": {},
        "data_sources": [
            {
                "name": "민원 데이터",
                "source": "MOCK",
                "note": f"시연용 데이터 ({_STUB_NOTE})",
            }
        ],
        "limitations": [
            f"Mock 데이터 기반 — 실제 현장 조건과 다를 수 있음 ({_STUB_NOTE})",
            "비용은 추정치이며 실제 집행 가능 예산과 다를 수 있음",
        ],
        "reviewer_notes": [
            "담당자는 현장 확인 후 최종 판단 필요",
        ],
        "ai_generated": False,
        "fallback_used": True,
        "fallback_reason": f"팀장 엔진 미연결 — Mock 서식 사용 ({_STUB_NOTE})",
        "_stub": True,
        "_stub_note": _STUB_NOTE,
    }


def _find_missing(complaint_data: dict[str, Any]) -> list[str]:
    missing = []
    if complaint_data.get("location") is None:
        missing.append("위치 정보")
    if complaint_data.get("cost") is None:
        missing.append("비용 정보")
    if complaint_data.get("risk_score") is None:
        missing.append("위험 점수")
    if complaint_data.get("accident_history_nearby") is None:
        missing.append("주변 사고 이력")
    if complaint_data.get("vulnerable_facilities_nearby") is None:
        missing.append("교통약자 시설 정보")
    return missing
