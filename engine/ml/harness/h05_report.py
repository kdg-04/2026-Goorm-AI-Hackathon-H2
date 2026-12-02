"""H05 — 행정 보고서 평가 (10점).

검사 항목:
- generate_report budget_summary 생성 (3점)
- generate_report candidate_assessment 생성 (3점)
- 보고서 수치 조작 검사 (4점)
"""
from __future__ import annotations

from html.parser import HTMLParser
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def _candidate(id_: str, cost: int = 1_000_000, benefit: int = 500_000, **kw):
    base = {
        "id": id_,
        "type": "D",
        "name": f"테스트 {id_}",
        "total_project_cost_won": cost,
        "weighted_benefit_won": benefit,
        "sector": "road",
        "risk_score": 0.5,
        "method": "rule",
        "earliest_receipt_date": "2025-02-01",
        "record_count": 5,
        "equity_index": 0.3,
    }
    base.update(kw)
    return base


class _TableCells(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.rows: list[tuple[str, ...]] = []
        self._row: list[str] | None = None
        self._cell: list[str] | None = None

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self._row = []
        elif tag in ("td", "th") and self._row is not None:
            self._cell = []

    def handle_data(self, data):
        if self._cell is not None:
            self._cell.append(data)

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self._row is not None and self._cell is not None:
            self._row.append("".join(self._cell).strip())
            self._cell = None
        elif tag == "tr" and self._row is not None:
            self.rows.append(tuple(self._row))
            self._row = None


def evaluate(config_path: str | None = None) -> dict[str, Any]:
    from ml.engine import assess_risk, estimate_cost, generate_report, optimize_budget

    checks: list[dict[str, Any]] = []
    mandatory_fails = []
    weights = {"safety": 0.6, "road": 0.4, "equity": 0.1}
    candidates = [_candidate("D-001", cost=300_000, benefit=200_000),
                  _candidate("D-002", cost=400_000, benefit=300_000)]
    plan = optimize_budget(candidates=candidates, budget_won=1_000_000, weights=weights)
    comparison = plan["baseline_comparison"]
    plan["data_as_of"] = {"potholes": "2025-12-31"}
    plan["sources"] = [{"id": "QA-source", "title": "검증 출처"}]

    def record(name: str, passed: bool, points: int) -> None:
        checks.append({"name": name, "passed": passed, "points": points if passed else 0})

    def render_budget(result: dict, *, output: str = "html") -> dict:
        return generate_report(optimize_result=result, comparison=result.get("baseline_comparison"), format=output)

    body = render_budget(plan, output="dict")
    rendered = render_budget(plan)
    record("budget_summary 생성", body["template_mode"] is True and body["kind"] == "budget_summary"
           and rendered["format"] == "html" and "<table>" in rendered["content"]
           and {"summary", "selected", "held", "assumptions", "comparison"} <= body["content"].keys(), 3)

    clusters = [{"id": "D-001", "record_count": 4, "recur_count": 0, "early_recur_count": 0,
                 "repair_area_m2": None}]
    risk = assess_risk(clusters=clusters, config_path=config_path)
    cost = estimate_cost(clusters=clusters, repave_cost_per_m2_won=100, unit_cost_source_ids=["QA-cost"],
                         recurrence_reduction_rate=0.1)
    assessment = generate_report(optimize_result=plan, risk_assessment=risk, cost_estimation=cost,
                                 kind="candidate_assessment", format="dict")
    assessment_html = generate_report(optimize_result=plan, risk_assessment=risk, cost_estimation=cost,
                                      kind="candidate_assessment", format="html")
    parsed = _TableCells()
    parsed.feed(assessment_html["content"])
    record("candidate_assessment 생성", assessment["content"]["risk"] == risk["items"]
           and assessment["content"]["cost"] == cost["items"]
           and any(row[:3] == ("D-001", "현재 보수비", "미확인") and "UNKNOWN" in row[3] for row in parsed.rows)
           and any(row[:3] == ("D-001", "연간 재발 비용 추정", "0원") and "ESTIMATED" in row[3] for row in parsed.rows), 3)

    structured = body["content"]
    budget = plan["budget"]
    cooked = _TableCells()
    cooked.feed(rendered["content"])
    labels = {"투입 예산": budget["input_won"], "집행액": budget["spent_won"], "잔액": budget["remaining_won"]}
    reports_match = all(
        [row for row in cooked.rows if row[:1] == (label,)] == [(label, f"{amount:,}원")]
        for label, amount in labels.items()
    )
    for label, row, overlap in [
        ("CityFlow", comparison["cityflow"], "-"),
        *((bl["sort_criterion"], bl, f"{bl['overlap_with_cityflow']}건") for bl in comparison["baselines"].values()),
    ]:
        expected = (label, str(row["count"]), f"{row['total_cost_won']:,}원",
                    f"{row['total_benefit_won']:,}원", overlap)
        reports_match &= any(actual[:5] == expected for actual in cooked.rows)
    reports_match &= structured["comparison"]["cityflow"] == comparison["cityflow"]
    reports_match &= structured["comparison"]["baselines"] == comparison["baselines"]
    reports_match &= structured["data_as_of"] == plan["data_as_of"] and body["sources"] == plan["sources"]
    reports_match &= all(
        {key: item[key] for key in ("candidate_id", "cost_won", "benefit_won")} ==
        {key: original[key] for key in ("candidate_id", "cost_won", "benefit_won")}
        for item, original in zip(structured["selected"], plan["selected"], strict=True)
    )
    for rank, original in enumerate(plan["selected"], 1):
        display_key = str(rank), f"{original['candidate_id']} · {original['candidate_name']}"
        rows = [row for row in cooked.rows if len(row) >= 7 and row[:2] == display_key]
        reports_match &= len(rows) == 1 and rows[0][3].partition("원")[0] == f"{original['cost_won']:,}"
        reports_match &= len(rows) == 1 and rows[0][4:7] == (
            f"{original['benefit_won']:,}원", str(original["bc_ratio"]), str(original["weighted_score"]),
        )
    unknown = _TableCells()
    unknown.feed(render_budget({"status": "unknown", "budget": {"remaining_won": 0}})["content"])
    reports_match &= ("집행액", "미확인") in unknown.rows and ("잔액", "0원") in unknown.rows
    record("보고서 수치 일치", reports_match, 4)
    if not reports_match:
        mandatory_fails.append("report_fabrication")
    return {"score": sum(check["points"] for check in checks), "max_score": 10, "checks": checks,
            "mandatory_fails": mandatory_fails, "not_verified": []}
