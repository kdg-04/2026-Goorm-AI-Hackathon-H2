from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import json
from threading import Barrier, Event
from typing import Any

import pytest

from ml.engine import generate_report
from ml.engine import report_llm
from ml.engine.report_llm_provider import ProviderError, ProviderResult
from ml.harness.h05_report import _TableCells


@pytest.fixture(autouse=True)
def offline_llm(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    def unexpected_provider_call(**kwargs: Any) -> None:
        pytest.fail("Unexpected report provider call")

    report_llm.clear_report_llm_cache()
    monkeypatch.delenv("CITYFLOW_OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("CITYFLOW_REPORT_LLM_MODEL", raising=False)
    monkeypatch.setattr(report_llm, "generate_structured", unexpected_provider_call)
    yield
    report_llm.clear_report_llm_cache()


@pytest.fixture
def saved_result() -> dict[str, Any]:
    return {
        "result_id": "PLAN-QA",
        "data_version": "qa-snapshot",
        "data_as_of": {"포트홀": "2025-10-31"},
        "status": "optimal",
        "scenario_mode": "mock",
        "budget": {"input_won": 10_000, "spent_won": 7_500, "remaining_won": 2_500},
        "complaint_overview": {"facility_count": 4, "unresolved_complaint_count": 7},
        "complaint_summary": {"selected_unresolved_complaint_count": 2},
        "selected": [{
            "candidate_id": "D-QA",
            "treatment_name": "부분 보수",
            "cost_won": 7_500,
            "benefit_won": None,
            "basis_tags": ["mock"],
            "source_ids": ["SRC-QA"],
        }],
        "held": [],
        "sources": [{"id": "SRC-QA", "title": "검증용 가상 비용", "basis": "mock",
                     "url": "https://example.org/cost"}],
        "warnings": ["현장 견적을 확인하세요."],
    }


def test_default_remains_offline_even_with_credential(monkeypatch: pytest.MonkeyPatch, saved_result: dict) -> None:
    monkeypatch.setenv("CITYFLOW_OPENAI_API_KEY", "fixture-credential")
    original = deepcopy(saved_result)
    default = generate_report(optimize_result=saved_result, format="dict")
    assert default.keys() >= {"kind", "format", "template_mode", "ai_generated", "content", "data_as_of",
                               "sources", "warnings", "generation"}
    assert default["generation"]["mode"] == "TEMPLATE"
    assert default["template_mode"] is True and default["ai_generated"] is False
    assert "ai_narrative" not in default["content"]
    assert default["content"]["summary"]["budget_spent_won"] == 7_500
    for key in ("sources", "warnings", "data_as_of"):
        assert default[key] == original[key]
    assert saved_result == original


def test_missing_credential_fallback_keeps_unknown_plan(saved_result: dict) -> None:
    saved_result.update(
        status="unknown", held=[],
        budget={"input_won": 10_000, "spent_won": 0, "remaining_won": None},
        unresolved_must_include=[{"candidate_id": "D-QA", "reason": "input_needed"}],
        grant_review={"subsidy_rate": None, "scenario_amount_won": 22_222},
    )
    inputs = {"optimize_result": saved_result, "comparison": {"cityflow": {"total_cost_won": 7_500}}}
    template = generate_report(**inputs, format="dict")
    fallback = generate_report(**inputs, format="dict", generation_mode="LLM")
    html = generate_report(**inputs, generation_mode="LLM")["content"]
    assert fallback["generation"]["mode"] == "FALLBACK"
    assert fallback["generation"]["fallback_reason"] == "missing_api_key"
    assert fallback["template_mode"] is True and fallback["ai_generated"] is False
    assert {key: value for key, value in fallback["content"].items() if key != "report_generation_mode"} == template["content"]
    assert fallback["content"]["selected"] == [] and "comparison" not in fallback["content"]
    assert fallback["sources"] == template["sources"]
    assert fallback["warnings"] == template["warnings"]
    assert "해결 여부 미확인" in html and "D-QA" in html and "MOCK" in html
    assert all(value not in html for value in ("22,222원", "7,500원", "기존 방식 비교"))
    cells = _TableCells()
    cells.feed(html)
    assert ("집행액", "0원") in cells.rows and ("잔액", "미확인") in cells.rows


def test_provider_timeout_falls_back_in_public_api(monkeypatch: pytest.MonkeyPatch, saved_result: dict) -> None:
    def timeout(**kwargs: Any) -> ProviderResult:
        raise ProviderError("timeout", attempts=1, elapsed_ms=17)

    monkeypatch.setenv("CITYFLOW_OPENAI_API_KEY", "fixture-credential")
    monkeypatch.setattr(report_llm, "generate_structured", timeout)
    template = generate_report(optimize_result=saved_result, format="dict")
    fallback = generate_report(optimize_result=saved_result, format="dict", generation_mode="LLM")
    generation = fallback["generation"]
    assert generation["mode"] == "FALLBACK" and generation["fallback_reason"] == "timeout"
    assert generation["attempts"] == 1 and generation["provider_elapsed_ms"] == 17
    assert {key: value for key, value in fallback["content"].items() if key != "report_generation_mode"} == template["content"]
    assert fallback["template_mode"] is True and fallback["ai_generated"] is False


@pytest.mark.parametrize("kind", ["budget_summary", "candidate_assessment"])
def test_accepted_narrative_preserves_report_facts_and_is_cached(
    monkeypatch: pytest.MonkeyPatch, saved_result: dict, kind: str,
) -> None:
    requests = []

    def select_grounded_clauses(*, facts: dict, schema: dict, model: str, **kwargs: Any) -> ProviderResult:
        requests.append(deepcopy(facts))
        properties = schema["properties"]
        output = {
            "summary": [properties["summary"]["items"]["enum"][0]],
            "actions": [properties["actions"]["items"]["enum"][0]],
            "limitations": facts["required_limitations"],
        }
        return ProviderResult(output=output, model=model, input_tokens=83, output_tokens=35,
                              cached_input_tokens=0, estimated_cost_usd=0.0001, elapsed_ms=23, attempts=1)

    monkeypatch.setenv("CITYFLOW_OPENAI_API_KEY", "fixture-credential")
    monkeypatch.setattr(report_llm, "generate_structured", select_grounded_clauses)
    inputs: dict[str, Any] = {"optimize_result": saved_result, "kind": kind}
    if kind == "budget_summary":
        inputs["comparison"] = {
            "cityflow": {"count": 1, "total_cost_won": 7_500, "total_benefit_won": None},
            "baselines": {"receipt_order": {"count": 1, "total_cost_won": 8_000}},
        }
    else:
        inputs.update(
            candidate_snapshot={"id": "D-QA", "name": "샘플 시설", "completion_status": "unresolved",
                                "unresolved_complaint_ids": ["C-QA"], "source_ids": ["SRC-QA"]},
            risk_assessment={"items": [{"cluster_id": "D-QA", "risk_level": "high", "risk_score": 0.84,
                                        "method": "model"}]},
            cost_estimation={"items": [{"cluster_id": "D-QA", "initial_repair_cost": {
                "value_won": None, "basis": "unknown", "source_ids": ["SRC-QA"],
            }}]},
        )
    template = generate_report(**inputs, format="dict")
    template_html = generate_report(**inputs)["content"]
    accepted = generate_report(**inputs, format="dict", generation_mode="LLM")
    accepted_html = generate_report(**inputs, generation_mode="LLM")

    assert accepted["generation"]["mode"] == accepted_html["generation"]["mode"] == "LLM"
    assert accepted["generation"]["validation"] == "PASS"
    assert accepted["generation"]["cache_hit"] is False and accepted_html["generation"]["cache_hit"] is True
    assert accepted["generation"]["input_tokens"] == 83 and accepted["generation"]["output_tokens"] == 35
    assert accepted["generation"]["estimated_cost_usd"] == 0.0001
    assert accepted["template_mode"] is False and accepted["ai_generated"] is True
    body = dict(accepted["content"])
    narrative = body.pop("ai_narrative")
    body.pop("report_generation_mode", None)
    assert body == template["content"]
    assert accepted["sources"] == template["sources"]
    assert accepted["warnings"] == template["warnings"]
    assert set(narrative) == {"summary", "actions", "limitations"}
    assert all(sentence in accepted_html["content"] for clauses in narrative.values() for sentence in clauses)
    template_cells, accepted_cells = _TableCells(), _TableCells()
    template_cells.feed(template_html)
    accepted_cells.feed(accepted_html["content"])
    assert template_cells.rows and accepted_cells.rows == template_cells.rows
    assert 'href="https://example.org/cost"' in accepted_html["content"]
    assert len(requests) == 1
    serialized_facts = json.dumps(requests[0], ensure_ascii=False)
    assert all(value not in serialized_facts for value in
               ("PLAN-QA", "SRC-QA", "D-QA", "C-QA", "7500", "fixture-credential", "현장 견적을 확인하세요."))

    if kind == "budget_summary":
        saved_result["budget"].update(input_won=10_001, remaining_won=2_501)
    else:
        inputs["candidate_snapshot"]["name"] = "변경한 샘플 시설"
    refreshed = generate_report(**inputs, format="dict", generation_mode="LLM")
    assert refreshed["generation"]["cache_hit"] is False and len(requests) == 2
    assert requests[0] == requests[1]

    monkeypatch.setenv("CITYFLOW_OPENAI_API_KEY", "fixture-credential-rotated")
    refreshed = generate_report(**inputs, format="dict", generation_mode="LLM")
    assert refreshed["generation"]["cache_hit"] is False and len(requests) == 3


def test_rejected_provider_selection_does_not_render_provider_text(
    monkeypatch: pytest.MonkeyPatch, saved_result: dict,
) -> None:
    def return_invalid_clause(*, model: str, **kwargs: Any) -> ProviderResult:
        return ProviderResult(output={"summary": ["<script>invented amount: 90,000 won</script>"],
                                      "actions": [], "limitations": []}, model=model, input_tokens=83,
                              output_tokens=35, estimated_cost_usd=None, elapsed_ms=23, attempts=1)

    monkeypatch.setenv("CITYFLOW_OPENAI_API_KEY", "fixture-credential")
    monkeypatch.setattr(report_llm, "generate_structured", return_invalid_clause)
    report = generate_report(optimize_result=saved_result, generation_mode="LLM")
    assert report["generation"]["mode"] == "FALLBACK"
    assert report["generation"]["fallback_reason"] == "output_invalid"
    assert report["template_mode"] is True and report["ai_generated"] is False
    assert "invented amount" not in report["content"] and "90,000" not in report["content"]
    assert "7,500원" in report["content"]


def test_multiple_threads_share_one_provider_call(monkeypatch: pytest.MonkeyPatch, saved_result: dict) -> None:
    worker_count = 4
    start = Barrier(worker_count)
    provider_started = Event()
    provider_may_finish = Event()
    sent = []

    def provider(*, facts: dict, schema: dict, model: str, **kwargs: Any) -> ProviderResult:
        sent.append(1)
        provider_started.set()
        assert provider_may_finish.wait(timeout=3)
        props = schema["properties"]
        output = {name: [props[name]["items"]["enum"][0]] for name in ("summary", "actions")}
        output["limitations"] = facts["required_limitations"]
        return ProviderResult(output, model, 80, 40, 0.001, 20, 1)

    def request() -> dict:
        start.wait(timeout=3)
        return generate_report(optimize_result=saved_result, generation_mode="LLM", format="dict")

    monkeypatch.setenv("CITYFLOW_OPENAI_API_KEY", "fixture-credential")
    monkeypatch.setattr(report_llm, "generate_structured", provider)
    with ThreadPoolExecutor(max_workers=worker_count) as pool:
        pending = [pool.submit(request) for _ in range(worker_count)]
        assert provider_started.wait(timeout=3)
        provider_may_finish.set()
        results = [future.result(timeout=3) for future in pending]

    assert len(sent) == 1
    assert all(row["generation"]["mode"] == "LLM" for row in results)
    assert sum(row["generation"]["cache_hit"] for row in results) == worker_count - 1
