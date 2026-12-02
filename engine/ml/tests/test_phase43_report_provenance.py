import json

import pytest

from ml.engine import generate_report
from ml.engine.report_llm_grounding import prepare_grounding


@pytest.mark.parametrize(("method", "basis", "label", "limitation", "work_count"), [
    ("measured_area_rate", "estimated", "기록 면적 × 비교 단가", "current_cost_measured_area", None),
    ("completed_record_area_proxy", "estimated", "완료 민원 기록 기준 대리 면적", "area_proxy_costs", None),
    ("flat_repair_work", "input", "작업 건수 × 담당자 입력 단가", "current_cost_input", 2),
    ("flat_repair_assumption", "input", "가정한 작업 건수 × 담당자 입력 단가", "current_cost_input", 1),
])
def test_assessment_keeps_saved_cost_provenance_local(
    method: str, basis: str, label: str, limitation: str, work_count: int | None,
) -> None:
    private = "PRIVATE-COST"
    report_args = {
        "kind": "candidate_assessment",
        "optimize_result": {"sources": [{"id": private, "url": "https://private.example/cost"}]},
        "candidate_snapshot": {"id": "PRIVATE-FACILITY", "completion_status": "partial"},
        "cost_estimation": {"items": [{
            "cluster_id": "PRIVATE-FACILITY",
            "initial_repair_cost": {
                "value_won": 765_432,
                "basis": basis,
                "estimation_method": method,
                "repair_work_count": work_count,
                "source_ids": [private],
                "note": "<private-estimation-note>",
            },
        }]},
    }
    report = generate_report(**report_args)["content"]
    assert label in report and basis.upper() in report and "765,432원" in report
    assert "&lt;private-estimation-note&gt;" in report and "https://private.example/cost" in report
    if work_count is not None:
        assert f"보수 작업 {work_count}건" in report
    body = generate_report(**report_args, format="dict")["content"]
    grounding = prepare_grounding(kind="candidate_assessment", body=body)
    assert grounding.facts["cost"]["initial_repair_cost"]["estimation_method"] == method
    assert limitation in grounding.facts["required_limitations"]
    external = json.dumps((grounding.facts, grounding.schema))
    assert all(value not in external for value in ("PRIVATE", "765432", "private.example", "private-estimation-note"))


def test_budget_distinguishes_input_and_estimated_rows_in_html_and_provider_signals() -> None:
    rows = [
        {"candidate_id": "PRIVATE-A", "cost_won": 6_600, "basis_tags": ["INPUT"],
         "cost_estimation_method": "flat_repair_assumption", "cost_repair_work_count": 1,
         "cost_note": "private work evidence", "source_ids": ["PRIVATE-SOURCE-A"]},
        {"candidate_id": "PRIVATE-B", "cost_won": 9_900, "basis_tags": ["estimated"],
         "cost_estimation_method": "completed_record_area_proxy", "source_ids": ["PRIVATE-SOURCE-B"]},
    ]
    saved = {"status": "optimal", "selected": rows}
    html = generate_report(optimize_result=saved)["content"]
    assert all(value in html for value in (
        "6,600원", "9,900원", "INPUT · 담당자 입력", "ESTIMATED · 추정", "보수 작업 1건",
        "완료 민원 기록 기준 대리 면적", "PRIVATE-SOURCE-A", "PRIVATE-SOURCE-B",
    ))
    budget = generate_report(optimize_result=saved, format="dict")["content"]
    grounding = prepare_grounding(kind="budget_summary", body=budget)
    assert {"budget_costs_estimated", "budget_costs_input", "area_proxy_costs"} <= set(
        grounding.facts["required_limitations"]
    )
    external = json.dumps((grounding.facts, grounding.schema))
    assert all(value not in external for value in ("PRIVATE", "private work evidence", "6600", "9900"))


def test_assessment_reads_saved_candidate_cost_when_cost_snapshot_is_absent() -> None:
    report = generate_report(
        kind="candidate_assessment", optimize_result={},
        candidate_snapshot={
            "id": "D-SYNTHETIC", "completion_status": "unresolved",
            "cost_basis": "input", "total_project_cost_won": 6_600,
            "cost_estimation_method": "flat_repair_assumption", "cost_repair_work_count": 1,
            "source_ids": ["SYNTHETIC-SOURCE"],
        },
    )
    assert "6,600원" in report["content"]
    assert "INPUT · 담당자 입력" in report["content"]
    assert "가정한 작업 건수 × 담당자 입력 단가" in report["content"]


def test_narrative_keeps_estimated_and_input_scenarios_distinct_from_mock() -> None:
    grounding = prepare_grounding(kind="budget_summary", body={
        "cost_scenarios": {"scenarios": {
            "estimated_case": {"basis": "ESTIMATED", "simulation": True},
            "input_case": {"basis": "INPUT", "simulation": True},
        }},
    })
    assert not grounding.facts["alternative_mock_costs"]
    assert {"alternative_estimated_costs", "alternative_input_costs"} <= set(grounding.facts["required_limitations"])


def test_budget_uses_saved_baseline_comparison_with_explicit_precedence() -> None:
    embedded = {"cityflow": {"total_cost_won": 6_600}, "baselines": {"risk_order": {"total_cost_won": 3_300}}}
    stored = {"status": "optimal", "baseline_comparison": embedded}
    report = generate_report(optimize_result=stored, format="dict")["content"]
    assert report["comparison"]["cityflow"] == embedded["cityflow"]
    assert report["comparison"]["baselines"] == embedded["baselines"]
    explicit = {"cityflow": {"total_cost_won": 3_500}}
    overridden = generate_report(optimize_result=stored, comparison=explicit, format="dict")["content"]
    assert overridden["comparison"]["cityflow"] == explicit["cityflow"]
    blocked = generate_report(optimize_result={**stored, "status": "unknown"},
                              format="dict")["content"]
    assert "comparison" not in blocked
