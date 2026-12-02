# Phase 4.2 생성형 보고서 연동

Phase 3.0과 같은 `ml.engine.generate_report`를 사용한다. 기존 호출은 API 키 유무와 관계없이 네트워크 요청 없이 Jinja2 `TEMPLATE` 보고서를 반환한다. 보고서 작성에 AI를 사용하려는 백엔드 경로만 `generation_mode="LLM"`을 넘긴다. 기존 `template_mode` 인자는 기본값 `True`를 유지한다. `template_mode=False`는 기존과 같이 허용되지 않는다.

## 개인 API 환경

- 서버 프로세스에 `CITYFLOW_OPENAI_API_KEY`를 설정한다. 개발 중에는 Git에서 제외한 권한 `600`의 `.env`를 쓰거나 로컬 비밀 관리자를 사용한다. FE 빌드 변수와 HTTP 요청에는 키를 넣지 않는다.
- 선택 설정 `CITYFLOW_REPORT_LLM_MODEL`의 기본값과 승인된 값은 `gpt-6.2-sol`이다. OpenAI Responses API의 구조화 출력과 `low` 추론을 사용한다. ChatGPT 로그인과 API 프로젝트 인증·결제는 별도로 확인한다.
- 정식 Standard 공개 요율은 백만 토큰당 입력 $2.00, 캐시 읽기 $0.10, 출력 $10.00이다. 실제 비용은 사용량과 청구 조건에 따르며, 소프트웨어가 반환하는 비용은 USD 추정이다. [OpenAI 모델 및 요율](https://developers.openai.com/api/docs/models/gpt-6.2-sol)
- OpenAI에는 승인된 상태·범주와 작은 건수 구간만 보낸다. 시설 ID, 민원 ID, 분석 ID, 정확한 금액·좌표·날짜, 원본 문구, 작업자, 개인 정보, 출처 URL은 로컬 저장 결과와 렌더러에 남긴다. `store=false`로 응답의 API 저장을 끈다. API 데이터는 기본적으로 학습에 사용되지 않으며 서비스 운영 정책에 따라 기본 남용 모니터링 로그 보관이 적용될 수 있다. [OpenAI 데이터 처리 조건](https://developers.openai.com/api/docs/guides/your-data)

## BE1 호출

분석 당시와 같은 보수 범위에서 난 결과를 저장한 뒤 넘긴다. `analysis_id`는 BE1의 분석·권한·저장에 사용하고 보고서의 로컬 식별자는 `optimize_result.result_id`로 전달한다. `risk_assessment`와 `cost_estimation`에는 `candidate_snapshot.id`로 대조할 수 있는 시설 행이 필요하다. 종합 보고서는 저장된 계획 및 같은 `baseline_comparison`을 사용한다.

```python
from ml.engine import generate_report

evaluation = generate_report(
    kind="candidate_assessment", format="html", generation_mode="LLM",
    optimize_result=analysis_snapshot, candidate_snapshot=facility_snapshot,
    risk_assessment=analysis_risk, cost_estimation=analysis_cost,
)
summary = generate_report(
    kind="budget_summary", format="html", generation_mode="LLM",
    optimize_result=saved_plan, comparison=saved_plan.get("baseline_comparison"),
)
```

같은 옵션을 그대로 `format="dict"`로 바꾸면 수치와 출처를 포함한 연동용 구조가 반환된다. `content.ai_narrative`는 근거 검증을 통과한 요약, 후속 조치, 분석 한계의 문장 목록이다. 예산·비용·가중치·출처 표는 기존 저장 수치로 렌더링한다. 미확인 금액은 `null`, 기록된 0원은 `0`으로 유지한다.

요청 파라미터 예시다. BE1의 HTTP 계약은 기존 필드에 `generation_mode`를 선택적으로 추가하고 두 보고서에서 받은 `generation`을 전달하면 된다.

```json
{
  "analysis_id": "A-DEMO",
  "plan_id": "P-DEMO",
  "generation_mode": "LLM",
  "format": "dict"
}
```

키를 생략한 요청의 응답 예시다. 아래 내용은 형식을 설명하기 위한 예시다.

```json
{
  "kind": "budget_summary",
  "format": "dict",
  "template_mode": true,
  "ai_generated": false,
  "generation": {
    "mode": "FALLBACK",
    "requested_model": "gpt-6.2-sol",
    "model": null,
    "provider": "openai",
    "generated_at": "2026-11-29T00:00:00.000+00:00",
    "validation": "NOT_EVALUATED",
    "fallback_reason": "missing_api_key",
    "elapsed_ms": 0,
    "provider_elapsed_ms": null,
    "input_tokens": null,
    "output_tokens": null,
    "cached_input_tokens": null,
    "estimated_cost_usd": null,
    "attempts": 0,
    "cache_hit": false,
    "scope": null
  },
  "content": {"summary": {"status": "unknown", "budget_spent_won": 0, "budget_remaining_won": null}},
  "sources": [],
  "warnings": []
}
```

FE2는 `generation.mode`로 표기한다.

| mode | 표기 | 의미 |
|---|---|---|
| `LLM` | 생성형 AI 설명 포함 | 허용된 근거와 문장 검증을 통과한 설명이 포함됐다. 기존 사실과 표는 그대로 렌더링한다. |
| `TEMPLATE` | 템플릿 보고서 | 기존 템플릿을 사용했다. |
| `FALLBACK` | 템플릿 대체 보고서 | 생성 요청을 처리하지 못해 템플릿으로 제공했다. `fallback_reason`을 안전한 안내 문구에 매핑한다. |

BE1은 모드, 사용 모델, 결과 검증, 기간·토큰·예상 비용을 기록하고 키, 원문 입력, 모델의 원본 출력, 오류 원문은 기록하지 않는다. `missing_api_key`, `unsupported_model`, `api_error`, `rate_limit`, `timeout`, `output_invalid`, `invalid_input`, `busy`, `internal_error` 등은 안정적인 코드로 반환한다. API 장애는 보고서 생성 HTTP 오류로 변환할 필요가 없다. 사용자 요청 스키마 오류는 기존 요청 오류 처리 방식대로 반환한다.

외부 요청은 대기 포함 18초, 요청 전체 16KiB, 출력 1,800토큰을 제한한다. 짧은 `Retry-After`가 있는 429에 한해 1회 재시도한다. 동일 프로세스·키·스냅샷의 성공 응답은 최대 10분 동안 재사용하며 동시 동일 요청은 한 번만 외부 호출한다. 보고서 종류, 저장된 표시용 스냅샷, 근거 목록과 모델 설정이 바뀌면 다른 키가 된다. 캐시 적중의 `input_tokens`, `output_tokens`, `estimated_cost_usd`는 이번 요청의 추가 사용량 0을 뜻한다. 다중 프로세스 간 캐시는 공유하지 않는다.

`unknown`, `no_candidates`, `infeasible`에서는 추천 및 비교를 표시하지 않는다. 확인된 보수비가 없으면 확인 가능한 범위를 그대로 표시하고 MOCK 비용이 있는 화면은 시연용으로 표시한다. 배포 ZIP의 `smoke.py`는 네트워크 없이 두 기본 보고서를 확인한다. 장애 대체 동작은 저장소 회귀 테스트와 H11에서 확인한다.
