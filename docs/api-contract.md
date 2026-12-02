# CityFlow AI API·JSON 계약 + 예산 엔진 경계 조건 + 판정 기준(테스트 명세) — 제안

2026-11-28 · 작성: 강대경(BE1, Claude Code) · 확인 요청: 팀장(AI)(팀장·AI·LLM), BE2(BE2), FE1(FE1), FE2(FE2)

근거: 팀장 `team-lead/기능명세-추가-수정-의견.md`의 6(API·JSON 계약)·7(예산 엔진 경계)·8(중복 후보)·11(화면 표시)·12(조건부 보고서)·13(장애)번, `spec.md` 4·5·6·7절.

> **v0.4 — 당일 시작 기준으로 고정 (2026-11-28):** 팀장 v0.3 의견(`team-lead/API-계약-v0.3-추가-수정-의견.md`) 1~3번 반영 — 집계기간 입력에 근거(`basis_note`) 필수, 필수 후보의 기간 미확인은 400 중단, 보고서용 후보·처방 이름·근거·경고·출처를 결과에 고정. **이 버전을 대회 당일 시작 기준으로 쓴다. 이후 변경은 당일 테스트에서 드러난 문제를 PR로 고치고, 영향받는 담당자가 확인한다.** 대회 전에 남은 일은 팀장의 포트홀 평가 세부 규칙(4-4절 L-05 이후)뿐이다.
>
> **v0.3 (2026-11-28):** 팀장 v0.2 추가 의견(`team-lead/API-계약-v0.2-추가-수정-의견.md`) 1~5번 반영 — 집계기간 미확인 사상자는 기본 보류(담당자가 기간을 입력할 때만 계산), 결과에 선정 방식·검증 스냅샷 고정, 결과 ID는 404로 통일, O-06 비교 범위 한정, O-12 상태 테스트 분리.
>
> **v0.2 (2026-11-28):** 팀장 검토(`team-lead/API-계약-검토-수정-의견.md`) 1~7·9번 반영 — 원 단위 정수 계산(E12), `unknown` 상태(E13), 예산 충분 시에도 제약 유지(E14), 결과 예시 합계 일치, 보고서는 결과 ID 기준, TAAS 기간 `null`+`query_year`, 모델 실패 시 규칙 기반 진행, 사람의 테스트 수정 규칙.

**이 문서는 제안이다.** 각 절 끝의 "확인" 칸에 동의/수정/반대를 적어 PR로 올린다. 합의되면 `spec.md` 6절을 이 문서로 대체하고, 대회 당일 0:30에 이 문서 그대로 `shared/schemas/`의 예시 JSON과 테스트를 만든다. 지금은 문서만 쓰고 코드는 쓰지 않는다(사전 구현 금지).

---

## 0. 공통 규칙

| 항목 | 규칙 | 이유 |
|---|---|---|
| 형식 | 요청·응답 모두 JSON(UTF-8). 보고서 내려받기만 파일 | 프론트가 예시 JSON으로 먼저 개발 |
| 필드 | **모든 키는 항상 존재**한다. 값을 모르면 키를 빼지 않고 `null` | 키가 있다 없다 하면 프론트 분기가 늘어난다 |
| `null`의 뜻 | "모름·입력 필요·산출하지 않음". 0과 다르다 | 0원과 모름을 구분(팀장 12번) |
| 금액 | **원 단위 정수**(`int`). 소수 금지. 화면에서 억·만 원으로 바꾼다 | 반올림 오차·단위 혼동 방지 |
| 비율 | 0~1 소수(예: 28% 감소 = `0.28`), 소수 4자리 반올림 | 퍼센트와 소수 혼동 방지 |
| 좌표 | WGS84(EPSG:4326). **`lat`, `lon`을 따로 둔다**. GeoJSON을 줄 때만 `[lon, lat]` 순서 | 위도·경도 순서 혼동 방지(팀장 6번) |
| 날짜 | `YYYY-MM-DD` 문자열. 기간은 `{ "from": ..., "to": ... }` | |
| ID | 아래 1-1절 규칙. 대소문자 구분, 바뀌지 않는다 | 후보·처방 연결 |
| 출처 | 숫자를 내는 객체는 `source_ids`(출처 목록 키)와 `basis`(근거 구분)를 가진다 | 근거 카드·보고서 출처 |
| `basis` 값 | `measured`(대구 기록 실측) / `published`(발표치) / `calculated`(계산값) / `input`(담당자 입력) / `assumed`(예시 기본값) | spec 3-2절 "실측/발표치/계산값/입력값" + 예시 |
| 오류 응답 | 2절 형식 하나로 통일 | |
| 버전 | 응답 최상위에 `schema_version: "0.4"`, `data_as_of`(데이터 기준일 묶음) | 기준일 추적(팀장 9번) |

확인: 팀장 ☐ BE2 ☐ FE1 ☐ FE2 ☐

---

## 1. 데이터 객체

### 1-1. ID 규칙

| 대상 | 형식 | 예 | 만드는 사람 |
|---|---|---|---|
| 사고다발지 후보 | `{유형}-{afos_fid}` (TAAS 원본 고유키 `afos_fid`). 당일 `afos_fid`가 연도마다 같은 지점을 가리키는지 확인하고, 아니면 `{유형}-{조회연도}-{spot_cd}` | `A-1234567`, `CC-1234567` | BE2 BE2 |
| 포트홀 지점 | `D-{예측기준일}-{군집번호 4자리}`. **예측 기준일까지의 기록으로 만든 군집**에만 번호를 준다(팀장 2번) | `D-20250630-0042` | AI 팀장(AI) |
| 처방 | `T-{영문 약어}` | `T-ACC-SPOT`(사고 잦은 곳 개선), `T-ROUNDABOUT`, `T-SZ-CAM`, `T-ELDER-ZONE`, `T-REPAVE` | BE2 BE2 |
| 위험 격자 | `G-{500m 격자 행}-{열}` | `G-031-047` | AI 팀장(AI) |
| 출처 | `S-{번호 2자리}` | `S-01` | BE2 BE2 |

유형 코드: `A`(지자체별 다발지) · `CE`(보행노인) · `CC`(보행어린이) · `CS`(스쿨존어린이) · `D`(포트홀 반복 지점)

### 1-2. 후보 `Candidate`

```json
{
  "id": "A-1234567",
  "type": "A",
  "name": "○○네거리 부근",
  "lat": 35.871234,
  "lon": 128.601234,
  "gu_code": "27110",
  "adm_code": null,
  "query_year": 2024,
  "period": null,
  "period_note": "TAAS 조회연도 2024. 실제 사고 집계기간은 확인 전",
  "metrics": {
    "casualties": { "death": 0, "serious": 2, "minor": 5, "report": 1 },
    "casualties_scope": "query_year_unverified",
    "recur_count": null,
    "early_recur_count": null,
    "basis": "measured",
    "source_ids": ["S-01"]
  },
  "treatment_ids": ["T-ACC-SPOT", "T-ROUNDABOUT"],
  "grant_review": { "is_candidate": true, "reason": "연 5건 이상(참고 기준, 시기 미확인)" },
  "protected_zone": "not_applicable",
  "duplicate_group": "DUP-003",
  "duplicate_relation": "unknown",
  "score": { "value": 0.73, "method": "rule", "components": { "casualty": 0.6, "recur": null, "exposure": 0.13 } },
  "warnings": ["폴리곤이 보행노인 다발지 CE-7654321과 겹침"]
}
```

| 필드 | 규칙 |
|---|---|
| `type` | 1-1절 유형 코드 |
| `adm_code` | 행정동 10자리. 공간 결합 전이면 `null` |
| `query_year`, `period`, `period_note` | `query_year`는 TAAS 조회연도. `period`는 **실제 관측 시작·종료일을 확인한 경우에만** 채우고, 확인 전에는 `null`(팀장 API 6번). 포트홀처럼 기간이 분명하면 바로 채운다 |
| `metrics.casualties`, `casualties_scope` | A·C 유형만, 등급별 정수(D는 `null`). `casualties_scope`는 `annual_verified`(연간 집계 확인) / `query_year_unverified`(조회연도 1회분, 기간 미확인). **미확인 후보는 기본적으로 편익을 계산하지 않고 `held: period_unverified`("집계기간 확인 필요")로 보류한다.** 담당자가 `overrides.casualty_period_years`에 집계기간(`years`)과 근거(`basis_note`)를 넣은 후보만 `사상자 ÷ years`로 연간 환산해 계산하고, 그 숫자는 `basis: "input"`과 근거 설명을 결과의 `period_assumption`에 담아 화면·보고서에 함께 보여 준다. 실제 집계기간이 확인되면 `casualties_scope: "annual_verified"`와 출처로 바꾼다. 확인된 실측 연간 편익처럼 표현하지 않는다(팀장 v0.2-1) |
| `metrics.recur_count` | D 유형만. 예측 기준일 이전 기간의 재발 건수 |
| `grant_review.is_candidate` | `true`/`false`/`null`(판정 못 함). 이름은 "국비 검토 후보"이지 자격 확정이 아니다 |
| `protected_zone` | `confirmed`(보호구역 데이터와 겹치고 지정 확인) / `needs_check`(겹치거나 보행 다발지지만 확인 전) / `none` / `not_applicable` |
| `duplicate_group` | 다른 후보와 같은 사고·사업일 수 있으면 같은 그룹 키(예: `DUP-003`). 없으면 `null` |
| `duplicate_relation` | `likely_same`(같다고 볼 근거 있음 → 엔진이 상호배타로 처리) / `unknown`(근거 부족 → 엔진이 보류) / `null`. 지점명·폴리곤 겹침만으로는 `likely_same`이 아니다(팀장 8번) |
| `score.method` | `model`(검증 통과한 모델) / `rule`(건수 순 등 규칙). 화면·보고서에 그대로 표시(팀장 3번) |

### 1-3. 처방 `Treatment`

```json
{
  "id": "T-ACC-SPOT",
  "name": "교통사고 잦은 곳 종합 개선",
  "applies_to": ["A"],
  "effect": {
    "value": 0.28,
    "target": "casualties",
    "region": "국내",
    "facility": "교차로",
    "basis": "published",
    "source_ids": ["S-05"]
  },
  "unit_cost_won": 100000000,
  "cost_basis": "calculated",
  "cost_source_ids": ["S-07"],
  "mutually_exclusive_with": ["T-ROUNDABOUT"],
  "notes": "대구 2026 곳당 평균(계산값)"
}
```

| 필드 | 규칙 |
|---|---|
| `effect.target` | `casualties`(사상자) / `crashes`(사고 건수) / `recurrence`(포트홀 재발). **편익식은 A·C에 `casualties`만, D에 `recurrence`만 쓴다.** `crashes` 계수는 자동 변환하지 않고 그 처방은 "입력 필요"(팀장 B10·5번) |
| `effect.value` | 감소율 0~1. 근거가 없으면 `null` → 담당자 입력 전까지 편익 계산 안 함 |
| `unit_cost_won` | 처방 1건 단가. D는 면적 비례라 `null`이고 엔진이 `보수면적 합 × overrides.repave_cost_per_m2_won`으로 계산(입력이 없으면 `held: input_needed`) |
| `mutually_exclusive_with` | 같은 지점에 함께 고를 수 없는 처방 |

### 1-4. 최적화 요청 `OptimizeRequest` (FE2 → BE1)

```json
{
  "budget_won": 500000000,
  "weights": { "safety": 0.7, "road": 0.3, "equity": 0.2 },
  "preset": "safety_first",
  "must_include": ["A-1234567"],
  "exclude": [],
  "overrides": {
    "effect": { "T-SZ-CAM": 0.20 },
    "unit_cost_won": {},
    "repave_cost_per_m2_won": 45000,
    "casualty_period_years": {}
  },
  "assumptions": {
    "analysis_years": 5,
    "discount_rate": 0.045,
    "price_base_year": 2022,
    "grant_subsidy_rate": null,
    "damage_claim_probability": null
  }
}
```

| 필드 | 허용 범위 | 비고 |
|---|---|---|
| `budget_won` | 1 이상 정수 | |
| `weights.*` | 각각 0~1, **합 제약 없음** | 안전·도로는 편익에 곱하고, 형평은 `가중 편익 × (1 + equity × 60세 이상 비율 지수)` (spec 4-1) |
| `preset` | `safety_first` / `road_first` / `equity_first` / `null` | 프리셋은 화면이 가중치를 채우는 용도. 서버는 `weights`만 쓴다 |
| `must_include`, `exclude` | 후보 ID 목록 | |
| `overrides` | `effect`(처방 ID → 감소율), `unit_cost_won`(처방 ID → 단가), `repave_cost_per_m2_won`(D 재포장 ㎡당 단가, 정수 또는 `null`), `casualty_period_years`(후보 ID → `{ "years": 1 이상 정수, "basis_note": 근거·가정 설명 }`, `basis_note`는 필수이고 빈 문자열·공백만이면 422 `INVALID_ASSUMPTION`). 네 키는 항상 존재 | 이 값이 쓰인 숫자는 `basis: "input"` |
| `assumptions.damage_claim_probability` | 0~1 또는 `null`. `null`이면 도로 편익에서 배상 기대값 항목을 빼고 보수비 절감만 계산하며 "배상 미반영" 경고를 붙인다(0으로 채우지 않는다) | |
| `assumptions` | `analysis_years` 1~30 정수, `discount_rate` 0~0.2, `grant_subsidy_rate` 0~1 또는 `null` | 기본값 5년·4.5%는 **예시 기본값**(`assumed`). 4.5%는 국내 사회적 할인율로 알려진 값이지만 당일 출처 확인 |

### 1-5. 최적화 결과 `OptimizeResult` (BE1 → FE2)

```json
{
  "schema_version": "0.4",
  "result_id": "R-20261128-0007",
  "status": "optimal",
  "request": { "budget_won": 500000000, "weights": { "safety": 0.7, "road": 0.3, "equity": 0.2 }, "preset": "safety_first", "must_include": ["A-1234567"], "exclude": [], "overrides": { "effect": { "T-REPAVE": 0.30 }, "unit_cost_won": {}, "repave_cost_per_m2_won": 45000, "casualty_period_years": { "A-1234567": { "years": 1, "basis_note": "1년으로 가정한 시연값(TAAS 집계기간 확인 전)" }, "A-3456789": { "years": 1, "basis_note": "1년으로 가정한 시연값(TAAS 집계기간 확인 전)" } } }, "assumptions": { "analysis_years": 5, "discount_rate": 0.045, "price_base_year": 2022, "grant_subsidy_rate": null, "damage_claim_probability": null } },
  "data_version": "candidates-20261128a|treatments-20261128a|validation-20261128a",
  "validation_snapshot": { "version": "validation-20261128a", "metric1": { "status": "not_available", "k": 20, "model_hits": null, "baseline_hits": null, "candidates": null, "positives": null, "train_period": null, "eval_period": null, "note": "모델 검증 전. 선정은 규칙 기반(건수 순)" }, "metric2": { "status": "not_available", "k": 30, "model_hits": null, "baseline_hits": null, "candidates": null, "positives": null, "train_period": null, "eval_period": null, "note": "MVP 2" } },
  "budget": { "input_won": 500000000, "spent_won": 487000000, "remaining_won": 13000000 },
  "selected": [
    { "candidate_id": "A-1234567", "candidate_name": "○○네거리 부근", "treatment_name": "교통사고 잦은 곳 종합 개선", "period_assumption": { "years": 1, "basis_note": "1년으로 가정한 시연값(TAAS 집계기간 확인 전)", "annual_casualties_basis": "input" }, "warnings": ["CE-7654321과 같은 사고일 수 있음(보류 처리)"], "treatment_id": "T-ACC-SPOT", "sector": "safety", "cost_won": 100000000, "benefit_won": 204636132, "equity_index": 0.0, "weighted_score": 143245292, "bc_ratio": 2.05, "must_include": true, "basis_tags": ["measured", "published", "calculated", "input", "assumed"], "score_method": "rule", "source_ids": ["S-01", "S-05", "S-07"] },
    { "candidate_id": "A-3456789", "candidate_name": "△△교차로", "treatment_name": "회전교차로(소형/1차로형)", "period_assumption": { "years": 1, "basis_note": "1년으로 가정한 시연값(TAAS 집계기간 확인 전)", "annual_casualties_basis": "input" }, "warnings": ["현장 적용 가능 여부는 판단 못 함(검토 후보)"], "treatment_id": "T-ROUNDABOUT", "sector": "safety", "cost_won": 300000000, "benefit_won": 900000000, "equity_index": 0.0, "weighted_score": 630000000, "bc_ratio": 3.0, "must_include": false, "basis_tags": ["measured", "published", "calculated", "input", "assumed"], "score_method": "rule", "source_ids": ["S-01", "S-06", "S-07"] },
    { "candidate_id": "D-20250630-0042", "candidate_name": "□□로 반복 파손 지점", "treatment_name": "절삭 재포장", "period_assumption": null, "warnings": ["재포장 효과 0.30은 담당자 입력값", "배상 기대값 미반영"], "treatment_id": "T-REPAVE", "sector": "road", "cost_won": 87000000, "benefit_won": 120000000, "equity_index": 0.0, "weighted_score": 36000000, "bc_ratio": 1.38, "must_include": false, "basis_tags": ["measured", "input", "assumed"], "score_method": "rule", "source_ids": ["S-02", "S-08"] }
  ],
  "held": [
    { "candidate_id": "CC-2233445", "reason": "input_needed", "detail": "T-SZ-CAM 효과가 사고 건수 기준이라 사상자 편익에 쓸 수 없음" },
    { "candidate_id": "CE-7654321", "reason": "duplicate_possible", "detail": "DUP-003(unknown): A-1234567과 같은 사고인지 확인 필요" }
  ],
  "by_sector": { "safety_won": 400000000, "road_won": 87000000 },
  "grant_review": { "candidate_cost_won": 400000000, "subsidy_rate": null, "scenario_amount_won": null },
  "assumptions_used": { "analysis_years": 5, "discount_rate": 0.045, "price_base_year": 2022, "basis": "assumed" },
  "solver": { "name": "OR-Tools CP-SAT", "time_ms": 412, "optimal_proven": true, "seed": 0, "tie_break": "cost_asc_then_id_asc" },
  "warnings": ["편익은 예시 기본값(5년, 4.5%)으로 계산", "A-1234567·A-3456789 사상자 집계기간은 담당자 입력값(1년) 가정", "도로 편익에 배상 기대값 미반영(배상 확률 미입력)"],
  "data_as_of": { "taas": "조회 2019~2025", "pothole": "2025-01-01~2025-12-31", "population": "2026-10" },
  "sources": [
    { "id": "S-01", "title": "TAAS 사고다발지(지자체별)", "url": "https://www.data.go.kr/", "retrieved": "2026-11-28", "note": null },
    { "id": "S-02", "title": "대구공공시설관리공단 포트홀 발생 정보(15162652)", "url": "https://www.data.go.kr/data/15162652/fileData.do", "retrieved": "2026-11-28", "note": null },
    { "id": "S-05", "title": "교통사고 잦은 곳 개선 효과(국내 발표치)", "url": null, "retrieved": null, "note": "research-coefficients.md 표의 원문 링크" },
    { "id": "S-06", "title": "회전교차로 사상자 감소 효과(국내 발표치)", "url": null, "retrieved": null, "note": "research-coefficients.md 표의 원문 링크" },
    { "id": "S-07", "title": "대구 2026 교통안전 개선사업 곳당 평균 단가(계산값)", "url": null, "retrieved": null, "note": "research-coefficients.md" },
    { "id": "S-08", "title": "재포장 ㎡당 단가(담당자 입력, 참고값)", "url": null, "retrieved": null, "note": "입력값" }
  ]
}
```

(예시 검산: 사업비 1억+3억+0.87억 = 4.87억 ≤ 5억, 잔액 0.13억. 안전 4억·도로 0.87억. A-1234567 편익 = 1-2절 사상자(중상 2·경상 5·부상신고 1) × 등급별 사고비용 × 효과 0.28 = 연 46,614,400원, 5년·4.5% 할인 합계 = 204,636,132원. 가중 점수 = 편익 × 분야 가중치(안전 0.7·도로 0.3) × (1 + 0.2 × 0). A-3456789·D 지점의 편익은 후보 데이터를 지면에 싣지 않은 가상값이다. `sources`는 선택 항목의 `source_ids`를 모두 담는다. CE-7654321은 A-1234567(필수 포함)과 같은 중복 그룹(`unknown`)이라 E10에 따라 보류됐다.)

| 필드 | 규칙 |
|---|---|
| `status` | `optimal`(최적해, 최적성 증명) / `feasible`(실행 가능한 해는 찾았으나 최적성 미증명) / `infeasible`(조건을 만족하는 해가 없음을 확인 — 필수 사업 예산 초과 등) / `unknown`(제한 시간 안에 해도 못 찾고 불가능도 증명 못 함 — `selected`는 빈 목록, 확정 결과로 표시 금지) / `no_candidates`(계산 가능한 후보 없음). 입력 오류는 결과가 아니라 2절 오류 응답 |
| `benefit_won` vs `weighted_score` | **둘을 따로 준다.** `benefit_won`은 가정에 따른 예상 금전 편익, `weighted_score`는 정책 가중치·형평을 적용한 선정 점수. 화면·보고서도 따로 표시(팀장 11번) |
| `held` | 최적화에서 뺀 후보와 이유: `input_needed` / `period_unverified` / `duplicate_possible` / `excluded` / `cost_invalid`. 화면에 "입력 필요" 등으로 보인다(팀장 5번) |
| `grant_review.candidate_cost_won` | **선택된 사업 중** `grant_review.is_candidate`가 `true`인 후보의 사업비 합계 |
| `grant_review.scenario_amount_won` | 보조율을 입력했을 때만 `candidate_cost_won × subsidy_rate`. 실제 국비가 아닌 가정 시나리오 |
| `solver.optimal_proven` | `optimal`일 때만 `true` |
| `result_id`, `request`, `data_version` | 결과마다 ID를 주고 쓴 요청 전체와 데이터 버전을 함께 돌려준다. 보고서는 이 ID로 만든다(5번 지적: 화면과 보고서 일치) |
| `candidate_name`, `treatment_name`, `period_assumption`, `warnings` | 보고서가 쓰는 후보·처방 이름, 집계기간 가정과 근거, 경고를 **결과를 만든 시점 그대로** 선택 항목에 담는다(출처는 `sources`). 보고서는 현재 후보 데이터를 다시 읽지 않고 이 값만 쓴다. 데이터 버전이 바뀌면 결과가 지워지므로(2절) 남아 있는 결과의 보고서는 항상 화면과 같다(팀장 v0.3-3) |
| `score_method`, `validation_snapshot` | 선택 항목마다 선정 방식(`model`/`rule`)을 담고, 결과를 만든 순간의 검증 상태·지표·기간·기준선을 버전과 함께 고정해 담는다. 검증 자료가 없으면 `status: "not_available"`이고 보고서는 지표 대신 "검증 결과 없음"을 쓴다. 이후 검증 자료가 바뀌어도 기존 `result_id`의 보고서는 바뀌지 않는다(팀장 v0.2-2) |
| `sector` | `safety`(A·C 후보) / `road`(D 후보). 분야별 합계와 가중치 적용에 쓴다 |
| `equity_index` | 선택 항목마다 형평 지수(0~1). `weighted_score = benefit_won × (해당 분야 가중치) × (1 + weights.equity × equity_index)` |

### 1-6. 그 밖의 응답

| 엔드포인트 응답 | 핵심 필드 |
|---|---|
| 위험 격자 `RiskCell` | `id`, `polygon`(GeoJSON), `score`, `method`(`model`/`rule`), `target_note`("다음 해 공개 다발지 목록 포함 가능성"), `components` |
| 검증 `Validation` | `metric1`: `{ "status": "done"/"not_available", "k": 20, "model_hits": int\|null, "baseline_hits": int\|null, "candidates": int, "positives": int, "train_period", "eval_period", "note" }`, `metric2` 같은 구조 |
| 메타 `Meta` | `schema_version`, `data_as_of`, `sources`, `presets`(프리셋별 가중치) |

확인: 팀장(D·격자·검증 필드) ☐ BE2(A·C·처방 필드) ☐ FE1(지도에 필요한 필드) ☐ FE2(예산 화면에 필요한 필드) ☐

---

## 2. 엔드포인트

| 방식 | 경로 | 응답 | 담당 | MVP |
|---|---|---|---|---|
| GET | `/api/health` | `{ "ok": true }` | BE1 | 1 |
| GET | `/api/meta` | `Meta` | BE1 | 1 |
| GET | `/api/candidates?type=A,CC,D` | `{ "items": [Candidate], "count": int }` | BE2(A·C), AI(D) 데이터 → BE1 | 1 |
| GET | `/api/candidates/{id}` | `Candidate` + 근거 카드용 `evidence`(작업조별 재발률 등 **관찰 통계**) | BE1 | 1 |
| GET | `/api/treatments` | `{ "items": [Treatment] }` | BE2 | 1 |
| POST | `/api/optimize` | `OptimizeResult` | BE1 | 1 |
| GET | `/api/report/{result_id}` | 보고서 HTML(`text/html`). 화면에서 본 결과 그대로 만든다(다시 계산하지 않음) | BE1 | 1 |
| GET | `/api/report/{result_id}/docx` | docx 파일(`{result_id}.docx` 형태는 앞 경로와 겹쳐 쓰지 않는다) | BE1 | 2 |
| GET | `/api/validation` | `Validation` | AI → BE1 | 1(지표①)·2(지표②) |
| GET | `/api/risk-grid` | `{ "items": [RiskCell] }` | AI → BE1 | 2 |

오류 응답(모든 엔드포인트 공통):

```json
{ "error": { "code": "INVALID_WEIGHTS", "message": "안전·도로 가중치가 모두 0이면 계산할 수 없습니다.", "fields": ["weights.safety", "weights.road"], "details": [] } }
```

| HTTP | 언제 | `code` 예 |
|---|---|---|
| 400 | 형식은 맞으나 조합이 모순(`details` 예: `[{"candidate_id": "A-1234567", "reason": "period_unverified"}]`) | `MUST_AND_EXCLUDE_CONFLICT`, `MUST_INCLUDE_INPUT_MISSING` |
| 404 | 없는 ID, 또는 결과가 만료됨(구분하지 않음) | `CANDIDATE_NOT_FOUND`, `RESULT_NOT_FOUND`("결과가 없거나 만료됨. 다시 계산 필요") |
| 422 | 범위·자료형 오류 | `INVALID_BUDGET`, `INVALID_WEIGHTS`, `INVALID_ASSUMPTION` |
| 500 | 서버 내부 오류 | `INTERNAL` (메시지에 원인 요약, 재시도 안내) |

- 최적화 결과는 로컬 서버 메모리에 최근 50개를 `result_id`로 보관한다(로컬 시연 기준, DB 없음). 51번째 결과가 생기면 가장 오래된 것을 지우고, 데이터 버전이 바뀌거나 서버를 재시작하면 모두 지운다. 지워진 ID와 원래 없던 ID는 구분하지 않고 모두 404 `RESULT_NOT_FOUND`로 답한다(팀장 v0.2-3, B안).

확인: 팀장 ☐ FE1 ☐ FE2 ☐

---

## 3. 예산 엔진 경계 조건 (팀장 7·8번에 대한 기본값 제안)

| # | 상황 | 제안하는 동작 | 결과 |
|---|---|---|---|
| E1 | 가중치 합 | 합 제약 없음. 안전·도로 각각 편익에 곱함. 형평은 곱하는 가산 | — |
| E2 | 안전·도로 가중치가 모두 0, 또는 범위 밖 | 계산 안 함 | 422 `INVALID_WEIGHTS` |
| E3 | 사업비 0·음수·`null`, 효과 `null`, 효과 단위 불일치 | 그 후보만 최적화에서 빼고 `held`에 이유 | `held: input_needed` 또는 `cost_invalid` |
| E3b | A·C 후보의 사상자 집계기간 미확인이고 `casualty_period_years` 입력 없음 | 편익을 계산하지 않고 보류 | `held: period_unverified` |
| E4 | 필수 포함 후보의 비용·효과가 비어 있음, **또는 집계기간 미확인인데 `casualty_period_years` 입력이 없음** | 임의 값을 채우지 않고 계산 안 함. 오류 `details`에 후보 ID와 사유(`input_needed`/`period_unverified`)를 담아 화면이 입력 위치를 안내한다. 기간을 넣어도 비용·효과 누락이나 다른 충돌은 따로 검사 | 400 `MUST_INCLUDE_INPUT_MISSING` |
| E5 | 필수 포함 합계 > 예산 | 계산 안 함, 필수 합계와 예산을 함께 알림 | `status: "infeasible"` |
| E6 | 같은 후보가 필수 포함과 제외에 동시에 있음 | 계산 안 함 | 400 `MUST_AND_EXCLUDE_CONFLICT` |
| E7 | 계산 가능한 후보가 0개 | 이유별 개수와 입력 필요 항목 안내 | `status: "no_candidates"` |
| E8 | 한 지점에 처방 여러 개 | 지점당 최대 1개(상호배타) | 제약 |
| E9 | `duplicate_relation: likely_same` | 같은 그룹에서 최대 1개(상호배타) | 제약 |
| E10 | `duplicate_relation: unknown` | 그룹 전체를 자동 최적화에서 보류한다. 단, 그룹 안에 필수 포함 후보가 있으면 그 후보만 남기고 나머지를 보류한다(사람이 고른 것을 존중) | `held: duplicate_possible` |
| E11 | 동점 | 2단계: ① 가중 점수 최대화 ② 그 값을 고정하고 사업비 최소 ③ 남으면 (후보 ID, 처방 ID) 사전순(같은 후보의 여러 처방에도 적용). CP-SAT `num_workers=1`, `random_seed=0`으로 같은 입력에 같은 결과 | 재현 |
| E12 | 정수 변환 | **사업비·예산은 원 단위 정수 그대로** 쓴다(CP-SAT는 64비트 정수라 수천억 원도 문제없음). 점수만 원 단위 반올림 정수. 혹시 단위를 줄여야 하면 사업비는 올림·예산은 내림. 풀이 후 **실제 원 단위 사업비 합계 ≤ 입력 예산을 다시 확인**하고, 넘으면 오류로 처리 | — |
| E13 | 시간 제한 | 10초. 최적 증명 → `optimal`. 해는 찾았으나 증명 못 함 → `feasible`(화면에 "최적 미보장"). 해가 없음을 증명 → `infeasible`. 해도 못 찾고 증명도 못 함 → `unknown`(선택 목록 없음, "시간 초과, 다시 시도") | — |
| E14 | 예산이 충분함 | 예산이 충분해도 필수·제외, 지점별 처방 1개, 중복 후보 제약(E8~E10)은 그대로 지킨다. 그 안에서 목적함수를 최대화하고 남은 예산을 표시 | `optimal` |

확인: 팀장 ☐ (E9·E10은 BE2 BE2 ☐ — 중복 그룹 판단 근거를 데이터에 넣는 사람)

---

## 4. 판정 기준(테스트 명세) — 루프 엔지니어링용

원칙: **사람이 판정 기준을 먼저 정하고, AI는 테스트가 통과할 때까지 구현만 고친다. 테스트 파일은 AI가 고치지 않는다.** 테스트가 요구사항과 맞지 않거나 테스트 자체에 오류가 있으면, **사람이 이유를 `docs/devlog/<이름>.md`에 적고** 테스트를 고친다(PR에서 다른 한 명이 확인). PASS/FAIL 이력이 Git에 남아 "오류 → 수정 → 재검증"의 증거가 된다.

**모델 성능에는 쓰지 않는다.** "지표 ①을 이길 때까지 반복"은 평가 데이터(7~12월)에 맞춰 모델을 고치는 것이라 금지. 모델에는 누수·절차 규칙 테스트만 붙인다.

### 4-1. 계약 (BE1·BE2·AI, `tests/test_contract.py`)

| ID | 판정 기준 |
|---|---|
| C-01 | 모든 응답이 1절 스키마를 통과한다(키 누락 없음, 자료형 일치) |
| C-02 | 금액 필드는 모두 정수, 비율은 0~1 |
| C-03 | 좌표가 대구 범위 안(위도 35.6~36.3, 경도 128.3~129.0 — 군위군 포함 범위는 당일 확인) |
| C-04 | 모든 `source_ids`가 `sources` 목록에 있다 |
| C-05 | `treatment_ids`가 모두 처방 목록에 있고 `applies_to`에 후보 유형이 포함된다 |
| C-06 | 잘못된 요청은 2절 오류 형식과 HTTP 코드로 답한다 |

### 4-2. 예산 엔진 (BE1, `tests/test_optimizer.py`)

| ID | 입력 | 기대 |
|---|---|---|
| O-01 | 가짜 후보 10개, 예산 5억 | `spent_won` = 선택 항목 `cost_won`의 합 ≤ `budget.input_won`, `remaining = input − spent`, `by_sector` 합 = `spent_won` |
| O-02 | 필수 포함 1개 | 결과에 포함 |
| O-03 | E2~E7 각각 | 3절 표의 HTTP 코드·`status`·`held` 이유 |
| O-04 | 한 지점에 처방 2개 후보 | 최대 1개 선택(E8) |
| O-05 | `likely_same` 2개 / `unknown` 2개 / `unknown` 2개 중 1개 필수 포함 | 최대 1개 선택 / 둘 다 `held` / 필수만 선택되고 나머지 `held`(E9·E10) |
| O-06 | 같은 입력·데이터 버전·계산 설정으로 3번 | 선택 사업과 처방, 사업비, 편익, 가중 점수, 합계, `status`가 같다. `result_id`·생성 시각·`solver.time_ms`는 비교에서 뺀다(E11, 팀장 v0.2-4) |
| O-07 | 손으로 풀 수 있는 후보 4개 | 정답 조합과 일치 |
| O-08 | 예산 > 전체 합, 상호배타·중복 없음, 모든 점수 양수 | 전부 선택(E14 기본 사례) |
| O-08b | 예산 > 전체 합, 같은 지점 처방 2개·`likely_same` 쌍 포함 | 각각 최대 1개만 선택(E14가 E8·E9를 어기지 않음) |
| O-09 | `benefit_won`과 `weighted_score` | 형평 가중치 0이고 안전·도로 1이면 같고, 아니면 각각 정의대로 계산 |
| O-10 | 할인율 0, 기간 1년 | 사업 편익 = 연간 편익 |
| O-11 | 사업비 10,001원짜리 후보들과 예산 경계(합계가 예산을 1원 넘는 조합 존재) | 그 조합을 고르지 않는다(E12) |
| O-12 | 계산기 결과를 흉내 낸 단위 테스트로 OPTIMAL·FEASIBLE·INFEASIBLE·UNKNOWN 각각 | `status`가 `optimal`·`feasible`·`infeasible`·`unknown`으로 바뀌고 `optimal_proven`이 맞다. `unknown`이면 `selected`가 빈 목록(E13, 팀장 v0.2-5) |
| O-12b | 실제 시간 제한을 짧게 건 통합 테스트 | 특정 상태를 기대하지 않는다. 반환된 `status`와 `selected`·`optimal_proven`이 서로 일관되는지만 확인 |
| O-13 | 집계기간 미확인 후보 / 같은 후보에 `years`+`basis_note` 입력 / `basis_note` 빈 문자열 / 기간 확인된 후보 | 보류(`period_unverified`) / 입력값으로 계산하고 `period_assumption`에 근거 / 422 `INVALID_ASSUMPTION` / 바로 계산(팀장 v0.2-1, v0.3-1) |
| O-14 | 같은 미확인 후보를 일반 후보로 / 필수 포함으로 | 보류 / 400 `MUST_INCLUDE_INPUT_MISSING` + `details.reason: period_unverified`(E4, 팀장 v0.3-2) |

### 4-3. 데이터 정제 (BE2·AI, `tests/test_data.py`)

| ID | 판정 기준 |
|---|---|
| D-01 | 포트홀 원본 7,601행 → 완전 중복 7행 제거 후 7,594행. 제거 전후 건수가 로그에 남는다 |
| D-02 | 유효 기록(도로포장·완료) 필터 후 건수가 기록된다 |
| D-03 | 근접 신고(같은 날 10m)는 합치지 않고 `중복 가능` 표시만 된다 |
| D-04 | TAAS 후보 수를 "행"과 "지점"으로 각각 보고한다 |
| D-05 | 범주 겹침 후보에 `duplicate_group`이 붙는다 |
| D-06 | 행정동 경계는 대구만 남는다 |

### 4-4. 모델 절차 (AI, `tests/test_leakage.py`) — 성능이 아니라 규칙만

| ID | 판정 기준 |
|---|---|
| L-01 | 예측 기준일 이후 기록이 지점 만들기·특징 계산에 쓰이지 않는다(팀장 2번) |
| L-02 | 모델과 건수 순 기준선이 같은 후보·같은 정답으로 평가된다(팀장 10번) |
| L-03 | 7~12월 데이터는 최종 평가 함수에서만 읽힌다 |
| L-04 | 학습(3개월 예측)과 평가(6개월 예측) 기간이 `Validation.note`에 기록된다 |

세부 규칙(미완료 기록 포함 여부, 상반기 첫 등장 지점, 후속 신고가 여러 지점에 걸릴 때)은 **팀장가 정한다.** 정해지면 L-05 이후로 추가한다.

### 4-5. 보고서 (BE1, `tests/test_report.py`)

| ID | 판정 기준 |
|---|---|
| R-01 | 보고서의 금액·비율·건수·가중치가 모두 `OptimizeResult` 안의 값과 같다(날짜·연도·쪽 번호·출처 번호는 제외) |
| R-02 | 결과의 `score_method`가 `rule`이면 "규칙 기반 선정" 문장, `model`이고 `validation_snapshot.metric1.status`가 `done`이면 지표①·기준선 문장, 검증 자료가 없으면 "검증 결과 없음"(팀장 12번, v0.2-2) |
| R-03 | `null` 값은 "입력 필요" 또는 "산출하지 않음"으로 나온다 |
| R-04 | 할인율·기간·기준연도는 실제 계산에 쓴 값이 나온다 |
| R-05 | 국비 금액은 보조율 입력 시에만, "가정 시나리오" 문구와 함께 나온다 |
| R-06 | 출처 목록이 마지막에 있고 본문 출처 번호와 맞다 |
| R-07 | `/api/report/{result_id}`의 선택 사업·후보명·처방명·금액·가중치·기간·할인율·집계기간 가정과 근거·경고·선정 방식·검증 스냅샷·출처가 같은 ID의 `OptimizeResult`와 같다. 결과를 만든 뒤 후보명·근거·검증 자료를 바꿔도 기존 ID 보고서는 그대로다(팀장 v0.3-3) |
| R-08 | 없는 ID·51개 초과로 지워진 ID·데이터 버전 변경 후 ID·서버 재시작 후 ID 모두 404와 "결과가 없거나 만료됨. 다시 계산 필요" |

### 4-6. 화면 (FE1·FE2, playwright·webapp-testing 스킬, `tests/e2e/`)

| ID | 판정 기준 |
|---|---|
| U-01 | 첫 화면이 열리고 콘솔 오류가 없다 |
| U-02 | 지도에 후보 마커가 `count`만큼 그려진다 |
| U-03 | 배경지도 연결이 실패해도 후보 목록·결과 표는 보인다(팀장 13번) |
| U-04 | 예산 입력 → "다시 계산" → 추천 표 행이 나온다 |
| U-05 | `held` 후보가 "입력 필요"·"중복 가능"으로 표시된다 |
| U-06 | API 실패 시 오류 메시지와 재시도 버튼이 보인다 |
| U-07 | 지도 하단에 "© OpenStreetMap contributors · OpenFreeMap" 표기 |

확인: 팀장 ☐ BE2 ☐ FE1 ☐ FE2 ☐

---

## 5. Claude Code 루프 설정 (당일 설치 예시)

### 5-1. 지시 문구 (팀원별 시작 프롬프트 끝에 붙인다)

```text
tests/의 판정 기준을 통과하도록 구현하라. tests/ 아래 파일은 고치지 마라.
pytest를 돌려 실패하면 원인을 한 줄로 말하고 구현을 고친 뒤 다시 돌려라. 모두 통과하면 멈추고 결과를 보고하라.
같은 테스트가 3번 연속 실패하면 멈추고 무엇이 막혔는지 나에게 물어라.
```

### 5-2. Stop 훅 (선택, AI가 끝내려 할 때 자동으로 테스트)

`.claude/settings.json`에 추가(당일 동작 확인 후 쓴다):

```json
{
  "hooks": {
    "Stop": [
      { "hooks": [ { "type": "command", "command": "bash \"$CLAUDE_PROJECT_DIR/.claude/hooks/run-tests.sh\"" } ] }
    ]
  }
}
```

`.claude/hooks/run-tests.sh`:

```bash
#!/bin/bash
# 테스트가 실패하면 exit 2로 Claude에게 계속 고치라고 알린다. 최대 5번까지만 되돌린다.
cd "$CLAUDE_PROJECT_DIR" || exit 0
count_file=".claude/.stop_retries"
n=$(cat "$count_file" 2>/dev/null || echo 0)
if out=$(python -m pytest -q tests 2>&1); then
  rm -f "$count_file"; exit 0
fi
if [ "$n" -ge 5 ]; then
  rm -f "$count_file"; echo "테스트 실패가 5번 반복됨. 사람에게 확인 요청." >&2; exit 0
fi
echo $((n+1)) > "$count_file"
echo "$out" | tail -30 >&2
exit 2
```

- 5번 넘게 실패하면 멈추고 사람에게 넘긴다(무한 반복 방지).
- 테스트가 하나도 없을 때 pytest는 실패 코드(5)를 내므로, 테스트를 만들기 전에는 훅을 켜지 않는다.
- `.claude/.stop_retries`는 `.gitignore`에 넣는다.
- 테스트 파일 보호: PR 리뷰에서 `tests/` 변경은 작성자 외 한 명이 확인한다.
- 화면 테스트(4-6)는 느리므로 훅에서는 빼고, 3·6·9시간 점검 때 따로 돌린다.

확인: 팀장 ☐ (훅을 팀 전체에 켤지, 2학년만 켤지)

---

## 6. 당일 순서

1. 0:00~0:30 — 이 문서로 `shared/schemas/`에 예시 JSON 4개(Candidate 목록, Treatment 목록, OptimizeRequest, OptimizeResult)를 만들고 다섯 명이 확인
2. 0:30~ — 각자 4절의 자기 판정 기준으로 테스트를 먼저 쓰고(사람이 확인), 그다음 구현 루프
3. 3·6·9시간 점검 — 전체 테스트 + 화면 테스트 결과를 점검 기록에 남긴다

## 팀장에게 특히 확인받을 것

1. D 지점 ID와 "예측 기준일까지의 군집"(1-1절) — 팀장 2번 의견과 맞는지
2. `Validation` 필드와 L-01~L-04 — 모델 평가 규칙(팀장 10번)의 세부는 팀장가 정해 L-05 이후로 추가
3. 3절 E1~E14 기본값, 특히 가중치 합 제약 없음(E1)과 동점 처리(E11)
4. Stop 훅을 팀 전체에 켤지
