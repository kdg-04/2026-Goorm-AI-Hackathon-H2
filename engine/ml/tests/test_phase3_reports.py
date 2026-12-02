from copy import deepcopy

from ml.engine import generate_report
from ml.harness.h05_report import _TableCells


def test_report_uses_stored_summary_and_distinguishes_null_zero_and_simulation():
    plan = {"budget": {"input_won": 10_000, "spent_won": 0, "remaining_won": None},
            "status": "unknown", "scenario_mode": "mock", "selected": [],
            "grant_review": {"subsidy_rate": None, "scenario_amount_won": 22_222},
            "unresolved_must_include": [{"candidate_id": "D-QA", "reason": "input_needed"}]}
    original = deepcopy(plan)
    report = generate_report(optimize_result=plan)
    cells = _TableCells()
    cells.feed(report["content"])
    assert ("집행액", "0원") in cells.rows and ("잔액", "미확인") in cells.rows
    assert "MOCK" in report["content"] and "D-QA" in report["content"]
    assert "22,222원" not in report["content"] and report["ai_generated"] is False
    assert plan == original


def test_budget_report_renders_saved_cost_coverage_and_stability_warning():
    warning = "미확인 비용을 확인한 뒤 추천안을 다시 계산하세요."
    plan = {"status": "unknown", "warnings": [warning]}
    cost_scenarios = {"scenarios": {
        "actual": {"basis": "actual", "applicability": {"cost_known_count": 0, "cost_unknown_count": 2}},
        "mock": {"basis": "mock", "simulation": True,
                 "applicability": {"cost_known_count": 2, "cost_unknown_count": 0}},
    }}
    report = generate_report(optimize_result=plan, cost_scenarios=cost_scenarios)

    assert report["warnings"] == [warning]
    assert warning in report["content"]
    assert "비용 확인 0건 · 비용 미확인 2건" in report["content"]
    assert "비용 확인 2건 · 비용 미확인 0건 · 시연용" in report["content"]
    assert report["template_mode"] is True and report["ai_generated"] is False


def test_assessment_scopes_related_records_and_escapes_source_and_title():
    candidate = {"id": "D-QA", "name": "<script>demo</script>",
                 "unresolved_complaint_ids": ["C-QA"], "repair_history": [],
                 "source_ids": ["SRC"]}
    result = generate_report(
        optimize_result={"sources": [{"id": "SRC", "title": "검증 기록", "url": "javascript:alert(1)"}]},
        kind="candidate_assessment", candidate_snapshot=candidate,
        risk_assessment={"items": [{"cluster_id": "D-QA", "risk_score": 0},
                                   {"cluster_id": "D-OTHER", "risk_score": 1}]},
        cost_estimation={"items": [{"cluster_id": "D-QA", "initial_repair_cost": {
            "value_won": None, "basis": "unknown", "source_ids": ["SRC"],
        }}]},
    )
    html = result["content"]
    assert "C-QA" in html and "UNKNOWN" in html and "검증 기록" in html
    assert "&lt;script&gt;" in html and "<script>" not in html
    assert "javascript:" not in html and "D-OTHER" not in html
    assert "기록된 완료 이력 0건" in html
