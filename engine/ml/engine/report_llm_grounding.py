"""Allowlist the facts and narrative choices for the optional report provider."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


_FIELDS = ("summary", "actions", "limitations")
_Projection = tuple[dict[str, Any], tuple[str, ...], tuple[str, ...], tuple[str, ...]]
_STATUSES = ("optimal", "feasible", "infeasible", "no_candidates")
_RISK_LEVELS = ("critical", "high", "moderate", "low", "insufficient_data")
_BASIS = ("actual", "estimated", "input", "mock", "unknown", "reference", "measured",
          "published", "calculated", "assumed")
_COST_METHODS = ("measured_area_rate", "completed_record_area_proxy",
                 "flat_repair_work", "flat_repair_assumption")
_COST_FIELDS = ("initial_repair_cost", "annual_recurrence_cost", "historical_actual_repair_cost")
_INSTRUCTIONS = (
    "저장된 CityFlow 보고서의 행정 요약에 적합한 문장 코드를 고르세요. "
    "보고서 종류와 근거 신호에 맞춰 중요한 요약과 후속 조치를 먼저 배치하세요. "
    "summary, actions, limitations 배열에는 각각 허용된 코드를 중복 없이 넣고 "
    "required_limitations의 모든 코드를 포함하세요. "
    "개수 신호는 0(기록상 없음), 1(한 건 또는 한 항목), 2(둘 이상), null(미확인)입니다. "
    "위험 등급은 같은 평가 범위의 상대적 우선순위이며 과거 재발 건수 및 실제 사고 확률과 구별합니다. "
    "비교 단가 기반 추정, 담당자 입력, 시연 비용, 미확인 상태를 구별하세요. "
    "코드 외에 문장, 수치, 출처, 식별자 또는 설명을 추가하지 마세요."
)
_CLAUSES = {
    "optimization_optimal": "저장된 예산안은 입력 예산과 제약 안에서 최적해로 판정됐습니다.",
    "optimization_feasible": "저장된 예산안은 입력 조건을 충족했으며 최적성은 확인되지 않았습니다.",
    "optimization_infeasible": "저장된 입력과 제약을 모두 충족하는 사업 조합이 확인되지 않았습니다.",
    "optimization_no_candidates": "저장된 입력에는 예산 최적화를 진행할 수 있는 후보가 없습니다.",
    "optimization_status_unverified": "저장된 결과의 최적화 상태를 확인해야 합니다.",
    "recommendations_recorded": "저장된 예산안에 추천 보수 후보가 있습니다.",
    "no_recommendations_recorded": "저장된 예산안에 추천 보수 후보가 없습니다.",
    "holds_recorded": "저장된 예산안에 보류 또는 미선정 후보가 있습니다.",
    "mandatory_items_pending": "저장된 예산안에 해결하지 못한 필수 후보가 있습니다.",
    "unresolved_scope_recorded": "저장된 현황에서 미처리 민원이 확인됩니다.",
    "selected_unresolved_recorded": "선정 시설에 연결된 미처리 민원이 확인됩니다.",
    "risk_priority_objective": "저장된 계획의 후보 선정 기준은 상대 위험 우선순위입니다.",
    "monetary_benefit_objective": "저장된 계획의 후보 선정 기준은 가정에 따른 금전 편익입니다.",
    "remaining_budget_zero": "저장된 예산안에는 잔액이 남지 않습니다.",
    "remaining_budget_positive": "저장된 예산안에 잔액이 집계됐습니다.",
    "check_execution_budget": "예산 편성에 반영하기 전에 집행 가능액과 공사 범위를 확인하십시오.",
    "review_held_candidates": "보류 또는 미선정 후보는 사유를 확인한 후 재검토하십시오.",
    "resolve_mandatory_items": "필수 후보의 보류 사유와 해소에 필요한 조건을 먼저 확인하십시오.",
    "check_benefit_evidence": "미확인 편익 항목은 산정 근거를 보완한 후 결과를 검토하십시오.",
    "check_optimization_inputs": "입력 자료와 적용한 제약을 확인한 후 예산안을 재검토하십시오.",
    "optimization_unconfirmed": "최적화 완료 여부를 확인한 후 사업 확정에 활용하십시오.",
    "optimality_unconfirmed": "저장된 실행 가능 해의 최적성은 확인되지 않았습니다.",
    "no_feasible_plan": "저장된 입력에서는 조건을 충족하는 예산안을 확인할 수 없습니다.",
    "budget_unverified": "저장된 결과의 예산 입력액, 집행액 또는 잔액 중 미확인 항목이 있습니다.",
    "recurrence_benefit_estimate": "금전 편익은 관측 재발과 별도 재보수 단가를 사용한 시나리오 추정치입니다.",
    "benefit_incomplete": "선정안의 금전 편익에는 근거가 확인되지 않은 부분이 있습니다.",
    "benefit_coverage_unverified": "저장된 결과만으로 선정안의 금전 편익 산정 범위를 확인하기 어렵습니다.",
    "budget_costs_estimated": "비교 단가 기반 계획 비용은 추정치입니다. 현장 면적과 적용 단가를 확인하십시오.",
    "budget_costs_input": "담당자 입력 비용은 적용 범위와 단가의 근거를 확인해야 합니다.",
    "area_proxy_costs": "대리 면적은 과거 완료 민원 기록을 활용한 가정입니다. 현장 작업 범위와 면적을 확인하십시오.",
    "alternative_estimated_costs": "추정 비용 시나리오를 적용하기 전에 면적과 단가의 근거를 확인하십시오.",
    "alternative_input_costs": "담당자 입력 비용 시나리오를 적용하기 전에 단가와 작업 범위를 확인하십시오.",
    "alternative_mock_costs": "시연용 비용 비교는 가정에 따른 결과이며 집행에 적용하기 전에 비용 근거 확인이 필요합니다.",
    "mock_costs": "가상 비용이 포함된 시연 결과는 실제 집행 판단 전에 비용 근거 확인이 필요합니다.",
    "complaint_status_unverified": "상태 미확인 민원은 해당 민원의 처리 기록을 대조해야 합니다.",
    "complaint_coverage_unverified": "저장된 결과에 필요한 민원 집계가 없어 처리 범위를 확인하기 어렵습니다.",
    "completion_completed": "저장된 시설 스냅샷에는 보수 완료로 기록돼 있습니다.",
    "completion_partial": "저장된 시설 스냅샷에는 일부 완료로 기록돼 있습니다.",
    "completion_unresolved": "저장된 시설 스냅샷에는 미처리로 기록돼 있습니다.",
    "completion_unverified": "저장된 시설 스냅샷의 보수 완료 상태를 확인해야 합니다.",
    "risk_critical": "저장된 위험 평가에서 이 시설은 같은 범위의 대상 중 최상위 위험 등급으로 분류됐습니다.",
    "risk_high": "저장된 위험 평가에서 이 시설은 같은 범위의 대상 중 높은 위험 등급으로 분류됐습니다.",
    "risk_moderate": "저장된 위험 평가에서 이 시설은 중간 위험 등급으로 분류됐습니다.",
    "risk_low": "저장된 위험 평가에서 이 시설은 낮은 상대 위험 등급으로 분류됐습니다.",
    "risk_evidence_insufficient": "저장된 자료가 부족하여 이 시설의 상대 위험 등급을 확인하기 어렵습니다.",
    "risk_level_unverified": "이 시설의 위험 등급을 판단하려면 평가에 필요한 자료를 보완해야 합니다.",
    "recurrence_recorded": "이 시설의 과거 발생 이력에 재발 사례가 기록돼 있습니다.",
    "early_recurrence_recorded": "이 시설의 과거 발생 이력에 조기 재발 사례가 기록돼 있습니다.",
    "no_recorded_recurrence": "이 시설의 저장된 발생 이력에 재발 사례가 기록돼 있지 않습니다.",
    "repair_history_recorded": "이 시설의 과거 보수 완료 내역이 저장돼 있습니다.",
    "site_check_requested": "저장된 위험 평가에서 현장 확인 필요로 분류됐습니다.",
    "mandatory_review_flagged": "저장된 위험 평가에서 필수 조치 검토 대상으로 분류됐습니다.",
    "check_completion_records": "민원 처리 내역과 보수 이력을 대조해 현재 완료 상태를 확인하십시오.",
    "check_complaint_records": "최신 민원 처리 기록을 확인하여 미처리 작업 범위를 점검하십시오.",
    "check_site_conditions": "담당자는 포장 상태와 통행 안전을 현장에서 확인하십시오.",
    "prioritize_site_review": "높은 상대 위험 등급을 고려해 현장 점검의 우선순위를 검토하십시오.",
    "review_mandatory_action": "필수 조치 검토 표기와 실제 현장 상태를 대조해 조치 필요성을 판단하십시오.",
    "review_recurrence_history": "재발 이력과 기존 보수 구간을 대조해 현장 점검 범위를 정하십시오.",
    "verify_current_cost": "현재 보수에 필요한 공법, 면적과 견적의 근거를 확인하십시오.",
    "fill_risk_evidence": "위험 평가에 필요한 발생 이력과 현장 자료를 보완하십시오.",
    "relative_risk_scope": "위험 등급은 평가 범위 안의 상대적 우선순위입니다. 실제 사고 가능성과 현장 안전은 별도로 확인해야 합니다.",
    "completion_status_unverified": "저장된 완료 상태가 미확인이므로 최신 보수 기록을 확인해야 합니다.",
    "current_cost_unverified": "저장된 결과에서 현재 보수비의 금액 또는 산정 근거를 확인할 수 없습니다.",
    "current_cost_estimated": "현재 보수비는 추정 또는 입력에 따른 값이므로 견적과 적용 범위를 확인해야 합니다.",
    "current_cost_input": "현재 보수비는 담당자 입력에 따른 값입니다. 작업 건수와 단가의 근거를 확인해야 합니다.",
    "current_cost_measured_area": "기록 면적에 비교 단가를 적용한 추정치입니다. 현장 면적과 적용 단가를 확인해야 합니다.",
    "recurrence_cost_estimate": "연간 재발 비용은 가정에 따른 추정이며 과거 실제 지출은 별도로 확인해야 합니다.",
    "risk_inputs_limited": "일부 평가 자료가 제한돼 현장 확인과 추가 자료 수집이 필요합니다.",
    "no_source_records": "저장된 보고서에서 출처 기록을 확인할 수 없어 근거 자료를 별도로 확인해야 합니다.",
    "snapshot_scope": "저장 이후의 변동 사항은 최신 현장 및 처리 기록을 확인하십시오.",
}


@dataclass(frozen=True)
class Grounding:
    """External request data and independent local acceptance criteria."""

    facts: dict[str, Any]
    schema: dict[str, Any]
    instructions: str
    _choices: tuple[tuple[str, ...], ...]
    _required_limitations: tuple[str, ...]


def prepare_grounding(*, kind: str, body: dict[str, Any]) -> Grounding:
    """Reduce a rendered report snapshot to fixed codes and bounded signals."""
    if type(kind) is not str or kind not in ("budget_summary", "candidate_assessment"):
        raise ValueError("unsupported report kind")
    if type(body) is not dict:
        raise ValueError("invalid report snapshot")

    facts, summary, actions, required = (
        _budget_facts(body) if kind == "budget_summary" else _assessment_facts(body)
    )
    sources = _rows(body.get("sources"))
    source_count = _id_count_signal([row.get("id") for row in sources]) if sources is not None else None
    if source_count in (None, 0):
        required += ("no_source_records",)
    if required:
        limitations = required + ("snapshot_scope",)
    else:
        required = limitations = ("snapshot_scope",)
    choices = (summary, actions, limitations)
    schema = {
        "type": "object",
        "additionalProperties": False,
        "required": list(_FIELDS),
        "properties": {
            name: {
                "type": "array",
                "items": {"type": "string", "enum": list(allowed)},
                "minItems": len(required) if name == "limitations" else 1,
                "maxItems": _max_items(name, allowed),
            }
            for name, allowed in zip(_FIELDS, choices)
        },
    }
    return Grounding(
        facts={"kind": kind, **facts, "source_count_signal": source_count,
               "required_limitations": list(required)},
        schema=schema,
        instructions=_INSTRUCTIONS,
        _choices=choices,
        _required_limitations=required,
    )


def validate_selection(grounding: Grounding, output: dict[str, Any]) -> dict[str, list[str]]:
    """Accept only evidence-backed clause IDs, then render the approved prose."""
    if type(output) is not dict or output.keys() != set(_FIELDS):
        raise ValueError("invalid narrative fields")

    narrative: dict[str, list[str]] = {}
    for name, allowed in zip(_FIELDS, grounding._choices):
        codes = output[name]
        if type(codes) is not list or not 1 <= len(codes) <= _max_items(name, allowed):
            raise ValueError("invalid narrative list")
        if any(type(code) is not str or code not in allowed for code in codes):
            raise ValueError("unapproved narrative choice")
        if len(codes) != len(set(codes)):
            raise ValueError("duplicate narrative choice")
        if name == "limitations" and not set(grounding._required_limitations).issubset(codes):
            raise ValueError("required limitations missing")
        narrative[name] = [_CLAUSES[code] for code in codes]
    return narrative


def _max_items(name: str, allowed: tuple[str, ...]) -> int:
    return len(allowed) if name == "limitations" else min(3, len(allowed))


def _obj(value: Any) -> dict[str, Any]:
    return value if type(value) is dict else {}


def _enum(value: Any, allowed: tuple[str, ...]) -> str | None:
    return value if type(value) is str and value in allowed else None


def _rows(value: Any) -> list[dict[str, Any]] | None:
    if type(value) is list and all(type(row) is dict for row in value):
        return value
    return None


def _count_signal(value: Any) -> int | None:
    return min(value, 2) if type(value) is int and value >= 0 else None


def _id_count_signal(value: Any) -> int | None:
    if type(value) is list and all(type(item) is str and item for item in value):
        return _count_signal(len(set(value)))
    return None


def _positive(value: Any) -> bool:
    return value in (1, 2)


def _money_signal(value: Any) -> str | None:
    if type(value) is int and value >= 0:
        return "zero" if value == 0 else "positive"
    return None


def _flag(value: Any) -> bool | None:
    return value if type(value) is bool else None


def _codes(*options: tuple[str, bool]) -> tuple[str, ...]:
    return tuple(code for code, enabled in options if enabled)


def _basis(value: Any) -> str | None:
    return _enum(value.lower(), _BASIS) if type(value) is str else None


def _is_mock(value: Any) -> bool:
    return _enum(value, ("mock", "MOCK")) is not None


def _selected_mock(body: dict[str, Any]) -> bool:
    rows = body.get("selected")
    if type(rows) is not list:
        return False
    for row in rows:
        tags = _obj(row).get("basis_tags")
        if type(tags) is list and any(_is_mock(tag) for tag in tags):
            return True
    return False


def _budget_facts(body: dict[str, Any]) -> _Projection:
    summary = _obj(body.get("summary"))
    counts = _obj(summary.get("complaint_summary"))
    overview = _obj(summary.get("complaint_overview"))
    benefit = _obj(summary.get("benefit_summary"))
    status = _enum(summary.get("status"), _STATUSES)
    objective = _enum(body.get("selection_objective"), ("risk_priority", "monetary_benefit"))
    assumptions = _obj(body.get("assumptions"))
    benefit_simulation = (
        objective == "monetary_benefit"
        and type(assumptions.get("recurrence_reduction_rate")) in (int, float)
        and 0 <= assumptions["recurrence_reduction_rate"] <= 1
        and _money_signal(assumptions.get("recurrence_cost_per_repair_won")) == "positive"
    )
    selected = _count_signal(summary.get("selected_count"))
    held = _count_signal(summary.get("held_count"))
    pending_rows = _rows(body.get("unresolved_must_include"))
    pending = _count_signal(len(pending_rows)) if pending_rows is not None else None
    unresolved = _count_signal(overview.get("unresolved_complaint_count"))
    selected_unresolved = _count_signal(counts.get("selected_unresolved_complaint_count"))
    selected_unknown = _count_signal(counts.get("selected_unknown_complaint_count"))
    benefit_unknown = _count_signal(benefit.get("benefit_unknown_count"))
    benefit_incomplete = _positive(benefit_unknown) or benefit.get("benefit_complete") is False
    balances = {
        field: _money_signal(summary.get(f"budget_{field}_won"))
        for field in ("input", "spent", "remaining")
    }
    mock = _is_mock(body.get("scenario_mode")) or _selected_mock(body)
    selected_rows = _rows(body.get("selected")) or []
    selected_bases = {
        _basis(tag) for row in selected_rows
        for tag in (row["basis_tags"] if type(row.get("basis_tags")) is list else [])
    }
    mode = body.get("scenario_mode")
    estimated = _enum(mode, ("official_estimated", "estimated")) is not None or "estimated" in selected_bases
    input_costs = _basis(mode) == "input" or "input" in selected_bases
    uses_area_proxy = any(
        _enum(row.get("cost_estimation_method"), _COST_METHODS) == "completed_record_area_proxy"
        for row in selected_rows
    )
    scenarios = _obj(_obj(body.get("cost_scenarios")).get("scenarios"))
    alternative_bases = {_basis(row.get("basis")) for row in scenarios.values() if type(row) is dict}
    alternative_mock = any(
        _is_mock(key) or _is_mock(row.get("basis"))
        or (row.get("simulation") is True and _basis(row.get("basis")) is None)
        for key, row in scenarios.items() if type(row) is dict
    )
    facts = {
        "optimization_status": status or "unknown",
        "selection_objective": objective,
        "budget": balances,
        "selected_count_signal": selected,
        "held_count_signal": held,
        "unresolved_mandatory_count_signal": pending,
        "unresolved_count_signal": unresolved,
        "selected_unresolved_count_signal": selected_unresolved,
        "selected_unknown_count_signal": selected_unknown,
        "benefit_unknown_count_signal": benefit_unknown,
        "recurrence_benefit_simulation": benefit_simulation,
        "primary_mock_costs": mock,
        "primary_estimated_costs": estimated,
        "primary_input_costs": input_costs,
        "primary_proxy_area_costs": uses_area_proxy,
        "alternative_mock_costs": alternative_mock,
        "alternative_estimated_costs": "estimated" in alternative_bases,
        "alternative_input_costs": "input" in alternative_bases,
    }
    summaries = (f"optimization_{status or 'status_unverified'}",) + _codes(
        ("recommendations_recorded", _positive(selected)),
        ("no_recommendations_recorded", selected == 0),
        ("holds_recorded", _positive(held)),
        ("mandatory_items_pending", _positive(pending)),
        ("unresolved_scope_recorded", _positive(unresolved)),
        ("selected_unresolved_recorded", _positive(selected_unresolved)),
        ("risk_priority_objective", objective == "risk_priority"),
        ("monetary_benefit_objective", objective == "monetary_benefit"),
        ("remaining_budget_zero", balances["remaining"] == "zero"),
        ("remaining_budget_positive", balances["remaining"] == "positive"),
    )
    actions = ("check_execution_budget",) + _codes(
        ("review_held_candidates", _positive(held)),
        ("resolve_mandatory_items", _positive(pending)),
        ("check_benefit_evidence", benefit_incomplete),
        ("check_optimization_inputs", status not in ("optimal", "feasible")),
        ("check_complaint_records", _positive(selected_unknown) or selected_unknown is None),
    )
    required = _codes(
        ("optimization_unconfirmed", status is None),
        ("optimality_unconfirmed", status == "feasible"),
        ("no_feasible_plan", status in ("infeasible", "no_candidates")),
        ("budget_unverified", None in balances.values()),
        ("complaint_status_unverified", _positive(selected_unknown)),
        ("complaint_coverage_unverified", unresolved is None or selected_unresolved is None or selected_unknown is None),
        ("benefit_incomplete", benefit_incomplete),
        ("recurrence_benefit_estimate", benefit_simulation),
        ("benefit_coverage_unverified", selected != 0 and benefit_unknown is None and not benefit_incomplete),
        ("mock_costs", mock),
        ("budget_costs_estimated", estimated),
        ("budget_costs_input", input_costs),
        ("area_proxy_costs", uses_area_proxy),
        ("alternative_mock_costs", alternative_mock),
        ("alternative_estimated_costs", not estimated and "estimated" in alternative_bases),
        ("alternative_input_costs", not input_costs and "input" in alternative_bases),
    )
    return facts, summaries, actions, required


def _candidate_row(value: Any, candidate: dict[str, Any]) -> dict[str, Any]:
    rows = _rows(value)
    candidate_id = candidate.get("id") or candidate.get("candidate_id")
    if rows is not None and len(rows) == 1 and type(candidate_id) is str and candidate_id:
        row = rows[0]
        row_id = row.get("cluster_id", row.get("candidate_id"))
        if type(row_id) is str and row_id == candidate_id:
            return row
    return {}


def _assessment_facts(body: dict[str, Any]) -> _Projection:
    candidate = _obj(body.get("candidate"))
    risk = _candidate_row(body.get("risk"), candidate)
    cost = _candidate_row(body.get("cost"), candidate)
    completion = _enum(candidate.get("completion_status"), ("completed", "partial", "unresolved"))
    known_unresolved = _id_count_signal(candidate.get("unresolved_complaint_ids"))
    status_unknown = _id_count_signal(candidate.get("unknown_complaint_ids"))
    recurrence = _count_signal(candidate.get("recur_count"))
    early_recurrence = _count_signal(candidate.get("early_recur_count"))
    history_rows = _rows(candidate.get("repair_history"))
    repair_history = _count_signal(len(history_rows)) if history_rows is not None else None
    quality = _enum(risk.get("data_quality"), ("sufficient", "limited", "insufficient"))
    risk_level = ("insufficient_data" if quality == "insufficient"
                  else _enum(risk.get("risk_level"), _RISK_LEVELS))
    field_check = _flag(risk.get("needs_field_check"))
    mandatory = _flag(risk.get("must_include"))
    cost_items = {name: _obj(cost.get(name)) for name in _COST_FIELDS}
    cost_signals = {
        name: {
            "amount": _money_signal(item.get("value_won")),
            "basis": _basis(item.get("basis")),
            "estimation_method": _enum(item.get("estimation_method"), _COST_METHODS),
        }
        for name, item in cost_items.items()
    }
    current_cost = cost_signals["initial_repair_cost"]
    recurrence_cost = cost_signals["annual_recurrence_cost"]
    cost_unknown = current_cost["amount"] is None or current_cost["basis"] in (None, "unknown")
    method = current_cost["estimation_method"]
    mock = (_is_mock(body.get("scenario_mode")) or _selected_mock(body)
            or any(item["basis"] == "mock" for item in cost_signals.values()))
    facts = {
        "completion_status": completion or "unknown",
        "unresolved_count_signal": known_unresolved,
        "unknown_status_count_signal": status_unknown,
        "historical_recurrence_count_signal": recurrence,
        "historical_early_recurrence_count_signal": early_recurrence,
        "repair_history_count_signal": repair_history,
        "risk_level": risk_level or "unknown",
        "risk_method": _enum(risk.get("method"), ("rule", "model")),
        "risk_data_quality": quality,
        "field_check_requested": field_check,
        "mandatory_review_flagged": mandatory,
        "cost": cost_signals,
        "mock_costs": mock,
    }
    summaries = (f"completion_{completion or 'unverified'}",) + _codes(
        ("risk_critical", risk_level == "critical"),
        ("risk_high", risk_level == "high"),
        ("risk_moderate", risk_level == "moderate"),
        ("risk_low", risk_level == "low"),
        ("risk_evidence_insufficient", risk_level in (None, "insufficient_data")),
        ("recurrence_recorded", _positive(recurrence)),
        ("early_recurrence_recorded", _positive(early_recurrence)),
        ("no_recorded_recurrence", recurrence == 0 and not _positive(early_recurrence)),
        ("repair_history_recorded", _positive(repair_history)),
        ("site_check_requested", field_check is True),
        ("mandatory_review_flagged", mandatory is True),
        ("unresolved_scope_recorded", _positive(known_unresolved)),
    )
    actions = ("check_completion_records",) + _codes(
        ("check_site_conditions", field_check is True or risk_level in (None, "insufficient_data")),
        ("prioritize_site_review", risk_level in ("critical", "high")),
        ("review_mandatory_action", mandatory is True),
        ("review_recurrence_history", _positive(recurrence) or _positive(early_recurrence)),
        ("verify_current_cost", cost_unknown or current_cost["basis"] in ("estimated", "input", "mock")),
        ("fill_risk_evidence", risk_level in (None, "insufficient_data") or quality == "limited"),
        ("check_complaint_records", _positive(status_unknown) or _positive(known_unresolved)),
    )
    required = ("relative_risk_scope",) + _codes(
        ("completion_status_unverified", completion is None),
        ("complaint_status_unverified", _positive(status_unknown)),
        ("complaint_coverage_unverified", known_unresolved is None or status_unknown is None),
        ("risk_level_unverified", risk_level in (None, "insufficient_data")),
        ("risk_inputs_limited", quality == "limited"),
        ("current_cost_unverified", cost_unknown),
        ("current_cost_estimated", not cost_unknown and method is None
         and current_cost["basis"] in ("estimated", "input")),
        ("current_cost_input", not cost_unknown and current_cost["basis"] == "input" and method is not None),
        ("current_cost_measured_area", not cost_unknown and current_cost["basis"] == "estimated"
         and method == "measured_area_rate"),
        ("area_proxy_costs", not cost_unknown and current_cost["basis"] == "estimated"
         and method == "completed_record_area_proxy"),
        ("recurrence_cost_estimate", recurrence_cost["amount"] is not None
         and recurrence_cost["basis"] in ("calculated", "estimated", "assumed", "input")),
        ("mock_costs", mock),
    )
    return facts, summaries, actions, required
