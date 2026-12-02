"""Offline acceptance checks for the opt-in narrative layer."""

from __future__ import annotations

from unittest.mock import patch

from ml.engine import generate_report
from ml.engine import report_llm
from ml.engine.report_llm_provider import ProviderError, ProviderResult


def evaluate(config_path: str | None = None) -> dict:
    checks = []
    failed = set()

    def record(name: str, passed: bool, critical: str | None = None) -> None:
        checks.append({"name": name, "passed": passed, "points": 2 if passed else 0})
        if not passed and critical:
            failed.add(critical)

    plan = {
        "status": "unknown", "budget": {"input_won": 5_000_000, "spent_won": 0, "remaining_won": None},
        "selected": [{"candidate_id": "QA-DO-NOT-EXPORT"}], "scenario_mode": "mock",
        "sources": [{"id": "SOURCE-ONLY-LOCAL", "url": "https://example.org/private-qa"}],
        "unresolved_must_include": [{"candidate_id": "QA-DO-NOT-EXPORT", "reason": "input_needed"}],
    }
    comparison = {"baselines": {"receipt_order": {"count": 1}}}
    request = {"optimize_result": plan, "comparison": comparison, "format": "dict"}
    with patch.dict("os.environ", {report_llm.KEY_ENV: ""}), patch.object(report_llm, "generate_structured") as call:
        template = generate_report(**request)
        missing = generate_report(**request, generation_mode="LLM")
        record("기존 호출 네트워크 없음", template["generation"]["mode"] == "TEMPLATE" and not call.called)
        record("키 없음 템플릿 대체", missing["generation"]["mode"] == "FALLBACK"
               and missing["generation"]["fallback_reason"] == "missing_api_key" and not missing["ai_generated"])

    captured = []

    def provider(**kwargs) -> ProviderResult:
        captured.append(kwargs["facts"])
        facts, props = kwargs["facts"], kwargs["schema"]["properties"]
        choices = {key: [props[key]["items"]["enum"][0]] for key in ("summary", "actions")}
        choices["limitations"] = facts["required_limitations"]
        return ProviderResult(choices, report_llm.DEFAULT_MODEL, 100, 50, 0.0007, 10, 1)

    report_llm.clear_report_llm_cache()
    overrides = {report_llm.KEY_ENV: "fixture-auth-not-an-api-token", report_llm.MODEL_ENV: report_llm.DEFAULT_MODEL}
    with patch.dict("os.environ", overrides):
        with patch.object(report_llm, "generate_structured", provider):
            accepted = generate_report(**request, generation_mode="LLM")
            cached = generate_report(**request, generation_mode="LLM")
        facts = repr(captured)
        record("외부 입력 개인정보·식별자·URL·정확한 금액 제외", len(captured) == 1 and all(
            value not in facts for value in ("QA-DO-NOT-EXPORT", "SOURCE-ONLY-LOCAL", "example.org", "5000000")
        ), "privacy_exposure")
        body = accepted["content"]
        record("계산 불가·가상 비용·원본 수치·출처 보존", accepted["generation"]["mode"] == "LLM"
               and not body["selected"] and "comparison" not in body and body["summary"]["budget_spent_won"] == 0
               and body["summary"]["budget_remaining_won"] is None and body["scenario_mode"] == "mock"
               and accepted["sources"] == template["sources"], "report_fabrication")
        record("동일 스냅샷 재요청은 추가 외부 비용 없음", cached["generation"]["cache_hit"]
               and cached["generation"]["input_tokens"] == 0 and cached["generation"]["estimated_cost_usd"] == 0)
        report_llm.clear_report_llm_cache()
        fabricated = ProviderResult({"summary": ["실제 예산을 절감했습니다"], "actions": [], "limitations": []},
                                    report_llm.DEFAULT_MODEL, 50, 30, 0.0004, 12, 1)
        with patch.object(report_llm, "generate_structured", return_value=fabricated):
            rejected = generate_report(**request, generation_mode="LLM")
        with patch.object(report_llm, "generate_structured", side_effect=ProviderError("timeout")):
            timeout = generate_report(**request, generation_mode="LLM")
        record("허위 응답 및 지연 시 템플릿 대체", rejected["generation"]["fallback_reason"] == "output_invalid"
               and rejected["generation"]["validation"] == "FAIL" and "ai_narrative" not in rejected["content"]
               and timeout["generation"]["fallback_reason"] == "timeout" and not timeout["ai_generated"],
               "report_fabrication")
    report_llm.clear_report_llm_cache()
    return {"score": sum(check["points"] for check in checks), "max_score": 12,
            "checks": checks, "mandatory_fails": sorted(failed), "not_verified": []}
