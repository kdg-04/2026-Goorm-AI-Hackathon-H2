# CityFlow AI 엔진 연동 계약 (AI → BE1)

> 작성: 2026-11-28, Phase 0.3  
> 작성자: 팀장(AI) (AI·LLM)  
> 대상: 강대경 (BE1)  
> 상태: 초안 — BE1 검토 후 확정

---

## 0. 개요

| 항목 | 내용 |
|---|---|
| 모듈 위치 | `ml/engine/` (DATA 저장소) |
| 호출 방식 | Python `import` — 별도 ML API 서버 없음 |
| 범위 | v2 (D유형 포트홀/도로 파손 집중, A/C 보류) |
| 함수 6개 | `assess_risk`, `estimate_cost`, `build_candidates`, `optimize_budget`, `compare_baselines`, `generate_report` |
| 의존성 | Python 3.12+, numpy, pandas, PyYAML, ortools, jinja2, scikit-learn (모델 추론 시) |
| 결정론 | 같은 입력 + 설정 버전 + 모델 버전 → 동일 결과 |
| 오류 | `EngineError` → 500, `ValidationError` → 422, status `"unknown"` → 200 |

---

## 1. 호출 방법

```python
# BE1 FastAPI 서버에서
import sys
sys.path.insert(0, "/path/to/DATA")  # 또는 pip install -e 등

from ml.engine import (
    assess_risk,
    estimate_cost,
    build_candidates,
    optimize_budget,
    compare_baselines,
    generate_report,
)
from ml.engine.types import EngineError, ValidationError
```

모든 함수는 **keyword-only 인자**를 받고 **dict를 반환**한다 (JSON 직렬화 가능).

---

## 2. 함수별 명세

### 2.1 `assess_risk()` — 위험도 평가

포트홀 군집의 재발 위험도를 산출한다. 모델이 없으면 규칙 기반으로 동작한다.

#### 호출 주의사항

> **반드시 동일한 분석 범위의 전체 군집을 한 번에 입력해야 한다.**
>
> 규칙 기반 모드(`model_path=None`)는 min-max 정규화로 상대 점수를 산출한다.
> 군집 1개만 입력하면 min=max이므로 모든 컴포넌트가 0.5가 되어 risk_score=0.5로
> 고정된다. 이는 오류가 아닌 상대 정규화의 수학적 특성이다.
>
> **상대 점수 ≠ 물리적 위험도**: `risk_score`는 입력된 후보 집합 내에서의
> 상대적 보수 우선순위이다. 0.0은 위험이 없다는 의미가 아니고, 0.8 이상이라고
> 해서 법적 필수 보수 대상이라고 단정할 수 없다. 필수 안전조치 판단은
> `must_include=true`와 `must_include_reason`을 참조하되, 이는 CityFlow 시연용
> 규칙이며 실제 공공기관의 법적 기준과는 다르다.
>
> **재발 확률 ≠ 교통사고 확률**: 모델이 예측하는 것은 포트홀 재발 확률이다.
> 교통사고 발생 확률과 혼동하지 않도록 한다.

#### 입력

```python
result = assess_risk(
    clusters=[...],           # list[dict] — 전체 군집 목록 (부분 입력 금지)
    model_path=None,          # str | None — 학습된 모델 파일, None=규칙 기반
    config_path=None,         # str | None — 설정 YAML, None=기본
    prediction_date="2025-06-30",  # str | None
)
```

**clusters 필수 필드:**

| 필드 | 타입 | 설명 |
|---|---|---|
| `id` | str | 군집 ID (예: `D-20250630-0042`) |
| `record_count` | int | 기간 내 발생 건수 (≥1) |
| `recur_count` | int | 재발 건수 (≥0) |
| `early_recur_count` | int | 30일 이내 조기 재발 (≥0) |
| `repair_area_m2` | float \| None | 보수면적 합 (m²) |
| `lat`, `lon` | float | WGS84 좌표 |

**clusters 선택 필드:**

| 필드 | 타입 | 설명 |
|---|---|---|
| `earliest_receipt_date` | str \| None | 가장 오래된 접수일 (YYYY-MM-DD) |
| `last_completion_date` | str \| None | 마지막 완료일 |
| `crew_cutting_ratio` | float \| None | 절삭조 비율 (0~1) |
| `nearby_cluster_count` | int \| None | 200m 반경 다른 군집 수 |
| `lane_count` | int \| None | 차선 수 |
| `direction` | str \| None | 방향 |

#### 출력

```json
{
  "items": [
    {
      "cluster_id": "D-20250630-0003",
      "risk_score": 1.0,
      "risk_rank": 1,
      "risk_level": "critical",
      "must_include": true,
      "must_include_reason": "CityFlow 시연용 규칙: 상대 위험 점수 0.8 이상. 실제 공공기관의 법적 필수 보수 대상이라고 단정하지 않는다.",
      "needs_field_check": true,
      "needs_field_check_reason": "위험 등급 critical, 현장 상태 확인 권고",
      "risk_basis": "주요 요인: count 1.00, recur 1.00",
      "data_quality": "sufficient",
      "method": "rule",
      "components": {
        "count_score": 1.0,
        "recur_score": 1.0,
        "area_score": 1.0,
        "early_recur_score": 1.0
      },
      "warnings": []
    }
  ],
  "metadata": {
    "prediction_date": "2025-06-30",
    "method": "rule",
    "model_version": null,
    "config_hash": "a1b2c3d4e5f6",
    "cluster_count": 3,
    "source_ids": ["S-01"],
    "score_type": "relative_priority",
    "score_description": "0~1 범위의 상대적 보수 우선순위. 0.0은 위험이 없다는 의미가 아니라 평가 대상 중 상대적으로 낮은 우선순위를 나타낸다.",
    "level_criteria": {
      "critical": "score >= 0.8",
      "high": "score >= 0.6",
      "moderate": "score >= 0.3",
      "low": "score < 0.3",
      "insufficient_data": "핵심 입력 데이터 부족"
    },
    "level_criteria_source": "cityflow_demo_rule",
    "level_criteria_note": "CityFlow 시연용 평가 규칙이다. 공식 지침이 아니며 실제 공공기관의 법적 필수 보수 기준이라고 단정하지 않는다."
  }
}
```

#### 위험 등급 기준

| 등급 | 조건 | must_include | needs_field_check | 설명 |
|---|---|---|---|---|
| `critical` | score ≥ 0.8 | `true` | `true` | 필수 안전조치 대상 (시연용 규칙) |
| `high` | score ≥ 0.6 | `false` | `true` | 현장 확인 권고 |
| `moderate` | score ≥ 0.3 | `false` | `false` | 일반 보수 대상 |
| `low` | score < 0.3 | `false` | `false` | 낮은 우선순위 |
| `insufficient_data` | 데이터 부족 | `false` | `true` | 평가 불가, 현장 확인 필요 |

> CityFlow 시연용 평가 규칙이다. 공식 지침이 아니며 실제 공공기관의 법적 필수 보수 기준이라고 단정하지 않는다.

#### 항목별 신규 필드

| 필드 | 타입 | 설명 |
|---|---|---|
| `risk_level` | str | `"critical"` \| `"high"` \| `"moderate"` \| `"low"` \| `"insufficient_data"` |
| `must_include` | bool | 필수 안전조치 대상 여부 |
| `must_include_reason` | str \| null | 판단 근거 (critical일 때만 값 있음) |
| `needs_field_check` | bool | 현장 확인 필요 여부 |
| `needs_field_check_reason` | str \| null | 현장 확인 사유 |
| `risk_basis` | str | 위험 평가 근거 (주요 요인 설명) |
| `data_quality` | str | `"sufficient"` \| `"limited"` \| `"insufficient"` |

---

### 2.2 `estimate_cost()` — 예상 보수 비용 산정

현재 보수 예상 공사비(initial)와 향후 재발 예상 보수비(annual_recurrence)를 분리 산정.

#### 입력

```python
result = estimate_cost(
    clusters=[...],                    # assess_risk 입력과 동일 형식
    repave_cost_per_m2_won=45000,      # int | None — ㎡당 단가
    per_repair_cost_won=None,          # int | None — 건당 보수비 (우선)
    damage_claim_probability=0.02,     # float | None — 배상 확률
    damage_claim_avg_won=1_990_000,    # int — 배상 평균 (기본 199만)
)
```

| 파라미터 | BE1 OptimizeRequest 대응 | 비고 |
|---|---|---|
| `repave_cost_per_m2_won` | `overrides.repave_cost_per_m2_won` | None이면 비용 미산정 |
| `per_repair_cost_won` | (신규 필드 검토) | 동시 입력 시 이쪽 우선 |
| `damage_claim_probability` | `assumptions.damage_claim_probability` | None이면 배상 미반영 |

**비용 구분:**
- `actual`: 실측 데이터
- `estimated`: 근거 있는 추정 (면적 × 단가)
- `input`: 사용자 직접 입력
- `mock`: 시연용
- `unknown`: 미확인 (value_won = null)

#### 출력

```json
{
  "items": [
    {
      "cluster_id": "D-20250630-0001",
      "initial_repair_cost": {
        "value_won": 562500,
        "area_m2": 12.5,
        "cost_per_m2_won": 45000,
        "basis": "estimated",
        "source_ids": [],
        "note": "보수면적 12.5㎡ × 45,000원/㎡"
      },
      "annual_recurrence_cost": {
        "value_won": 1806900,
        "recur_count": 3,
        "per_repair_won": 562500,
        "claim_cost_won": 119400,
        "basis": "estimated",
        "source_ids": ["S-03"],
        "note": null
      },
      "total_project_cost_won": 562500,
      "warnings": []
    }
  ],
  "cost_params_used": {
    "repave_cost_per_m2_won": 45000,
    "per_repair_cost_won": null,
    "damage_claim_probability": 0.02,
    "damage_claim_avg_won": 1990000
  }
}
```

**주의:**
- `total_project_cost_won` = 현재 보수 공사비 (optimize_budget의 사업비)
- `annual_recurrence_cost` = 미처리 시 연간 예상 비용 (편익 계산의 기초)
- 두 값은 별개의 개념이며 합산하지 않음

---

### 2.3 `build_candidates()` — 후보 목록 생성

군집에서 위험 평가 → 비용 산정 → 편익 계산 → 위험 등급 → 최적화 후보를 일괄 생성한다.
BE1이 단가를 변경하여 재호출하면 편익이 재계산된다.

#### 입력

```python
result = build_candidates(
    clusters=[...],                    # list[dict] — assess_risk 입력과 동일
    repave_cost_per_m2_won=45000,      # int | None
    per_repair_cost_won=None,          # int | None (우선)
    damage_claim_probability=0.02,     # float | None
    damage_claim_avg_won=1_990_000,    # int
    weights=None,  # 엔진 기본값
    model_path=None,                   # str | None
    config_path=None,                  # str | None
    prediction_date="2025-06-30",      # str | None
)
```

#### 출력

```json
{
  "candidates": [
    {
      "id": "D-20250630-0003",
      "type": "D",
      "name": "포트홀 군집 D-20250630-0003",
      "total_project_cost_won": 1260000,
      "weighted_benefit_won": 7152043,
      "benefit_detail": {
        "weighted_benefit_won": 7152043,
        "benefit_type": "recurrence_cost_saving",
        "reason": "연간 재발 비용 1,626,900원의 5년 NPV",
        "components": {
          "annual_recurrence_cost_won": 1626900,
          "analysis_years": 5,
          "discount_rate": 0.045,
          "npv_won": 7152043
        },
        "basis": "estimated",
        "warnings": []
      },
      "sector": "road",
      "risk_score": 1.0,
      "risk_level": "critical",
      "risk_basis": "주요 요인: count 1.00, recur 1.00",
      "must_include": true,
      "must_include_reason": "CityFlow 시연용 규칙: 상대 위험 점수 0.8 이상...",
      "needs_field_check": true,
      "needs_field_check_reason": "위험 등급 critical, 현장 상태 확인 권고",
      "data_quality": "sufficient",
      "method": "rule",
      "earliest_receipt_date": "2025-01-02",
      "record_count": 15,
      "equity_index": 0,
      "lat": 35.8801,
      "lon": 128.625,
      "complaint_ids": ["C-0001", "C-0023", "..."],
      "source_channel": null,
      "cost_basis": "estimated",
      "warnings": []
    }
  ],
  "risk_assessment": { "...assess_risk() 전체 반환값..." },
  "cost_estimation": { "...estimate_cost() 전체 반환값..." },
  "metadata": {
    "total_clusters": 3,
    "candidates_generated": 3,
    "candidates_held": 0,
    "cost_params_used": {
      "repave_cost_per_m2_won": 45000,
      "per_repair_cost_won": null,
      "damage_claim_probability": 0.02,
      "damage_claim_avg_won": 1990000
    },
    "benefit_method": "recurrence_cost_saving"
  }
}
```

#### 편익 계산 원칙

- **금전적 편익 (recurrence_cost_saving)**: 재발 비용 절감 효과의 NPV (할인율 적용)
- **편익 미산정**: 비용 미확인 또는 재발 없음 → `weighted_benefit_won: null`, 사유 반환
- 위험 점수를 근거 없이 원 단위 금액으로 변환하지 않음
- 실제 확인된 금전적 편익, 추정한 재발 비용 절감 효과, 단순 위험 개선 점수를 구분

#### BE1 사용 방법

```python
# 1. 후보 생성 (배치 또는 단가 변경 시 재호출)
cand_result = build_candidates(
    clusters=loaded_clusters,
    repave_cost_per_m2_won=new_unit_cost,
    damage_claim_probability=0.02,
    weights=None,  # 엔진 기본값
)

# 2. 후보를 optimize_budget에 그대로 전달
opt_result = optimize_budget(
    candidates=cand_result["candidates"],
    budget_won=50_000_000,
    weights=None,  # 엔진 기본값 safety=0.5, road=0.5, equity=0.1
)
```

---

### 2.4 `optimize_budget()` — 잔여 예산 최적화

0-1 배낭 문제로 가중 편익을 최대화한다.

#### 입력

```python
result = optimize_budget(
    candidates=[...],      # list[dict] — 아래 필드 참조
    budget_won=50_000_000, # int (≥1)
    weights=None,  # 엔진 기본값 safety=0.5, road=0.5, equity=0.1
    must_include=[],       # list[str] — 필수 포함 ID
    exclude=[],            # list[str] — 제외 ID
    overrides=None,        # dict | None
    assumptions=None,      # dict | None
    include_baselines=True,  # bool — 기준선 비교 포함 여부
    baselines=None,          # list[str] | None — 비교할 기준선 (기본 3개)
)
```

**candidates 필수 필드:**

| 필드 | 타입 | 설명 |
|---|---|---|
| `id` | str | 후보 ID |
| `type` | str | "D" |
| `name` | str | 표시 이름 |
| `total_project_cost_won` | int \| None | 사업비 (None이면 보류) |
| `weighted_benefit_won` | int \| None | 가중 편익 (원) |
| `sector` | str | "safety" \| "road" |
| `risk_score` | float | 0~1 |
| `method` | str | "model" \| "rule" |

**candidates 선택 필드:**

| 필드 | 타입 | 설명 |
|---|---|---|
| `earliest_receipt_date` | str \| None | 접수일 (비교 기준선용) |
| `record_count` | int | 발생 건수 |
| `equity_index` | float | 형평 지수 (0~1) |
| `treatment_id` | str | 처방 ID (기본: T-REPAVE) |
| `treatment_name` | str | 처방 이름 |

#### 출력 (OptimizeResult 호환)

```json
{
  "status": "optimal",
  "budget": {
    "input_won": 50000000,
    "spent_won": 2011500,
    "remaining_won": 47988500
  },
  "by_sector": {
    "safety_won": 0,
    "road_won": 2011500
  },
  "weights_used": {"safety": 0.5, "road": 0.5, "equity": 0.1},
  "selected": [
    {
      "candidate_id": "D-20250630-0003",
      "candidate_name": "포트홀 군집 D-20250630-0003",
      "treatment_id": "T-REPAVE",
      "treatment_name": "절삭 재포장",
      "sector": "road",
      "cost_won": 1260000,
      "benefit_won": 7798800,
      "weighted_score": 4016382,
      "equity_index": 0.3,
      "bc_ratio": 6.19,
      "must_include": false,
      "score_method": "rule",
      "basis_tags": ["estimated"],
      "source_ids": [],
      "warnings": []
    }
  ],
  "held": [],
  "assumptions_used": {
    "analysis_years": 5,
    "discount_rate": 0.045,
    "price_base_year": 2025,
    "basis": "assumed"
  },
  "solver": {
    "name": "CP-SAT",
    "time_ms": 15,
    "optimal_proven": true,
    "seed": 42,
    "tie_break": "score_desc, cost_asc, id_asc"
  },
  "warnings": [],
  "baseline_comparison": {
    "cityflow": {
      "selected_ids": ["D-20250630-0003", "D-20250630-0001"],
      "total_cost_won": 2011500,
      "total_benefit_won": 10198800,
      "benefit_known_count": 2,
      "benefit_unknown_count": 0,
      "count": 2,
      "warnings": []
    },
    "baselines": {
      "receipt_order": {
        "selected_ids": ["..."],
        "total_cost_won": 2011500,
        "total_benefit_won": 10198800,
        "benefit_known_count": 2,
        "benefit_unknown_count": 0,
        "count": 2,
        "sort_criterion": "가장 오래된 접수일 → ID 순",
        "overlap_with_cityflow": 2,
        "warnings": []
      }
    },
    "comparison_note": "가정된 비교 기준선이다. 실제 공공기관의 기존 처리 방식이라고 단정하지 않는다."
  }
}
```

> `baseline_comparison`은 `include_baselines=True`(기본값)일 때만 포함된다.
> `include_baselines=False`로 호출하면 이 필드가 없다.
> BE1은 기존 호출 방식 그대로 사용하면 비교 결과가 자동 포함된다.

#### status 값 정의

| status | 의미 | BE1 HTTP | BE1 처리 |
|---|---|---|---|
| `"optimal"` | 최적화 정상 완료 | 200 | 결과 사용 |
| `"feasible"` | 시간 내 최적 미증명 | 200 | 결과 사용 가능 |
| `"infeasible"` | 필수 후보 비용 > 예산 | 200 | 사용자에게 예산 부족 안내 |
| `"unknown"` | 필수 후보 비용 미확인, 최적화 불가 | 200 | 사용자에게 비용 입력 안내 |
| `"no_candidates"` | 유효 후보 없음 | 200 | 사용자에게 후보 없음 안내 |

#### held 보류 사유

| reason | 의미 |
|---|---|
| `"input_needed"` | 비용 null |
| `"cost_invalid"` | 비용 ≤ 0 |
| `"benefit_unknown"` | 편익 null (비용은 확인됨) |
| `"excluded"` | 제외 지정 |

#### status "unknown" 응답 예시 (필수 후보 비용 미확인)

```json
{
  "status": "unknown",
  "budget": {
    "input_won": 50000000,
    "spent_won": 0,
    "remaining_won": 50000000
  },
  "by_sector": {"safety_won": 0, "road_won": 0},
  "weights_used": {"safety": 0.5, "road": 0.5, "equity": 0.1},
  "selected": [],
  "held": [
    {
      "candidate_id": "D-20250630-0003",
      "reason": "input_needed",
      "detail": "비용 미입력"
    }
  ],
  "unresolved_must_include": [
    {
      "candidate_id": "D-20250630-0003",
      "reason": "비용 미확인"
    }
  ],
  "assumptions_used": {"analysis_years": 5, "discount_rate": 0.045, "price_base_year": 2025, "basis": "assumed"},
  "solver": {"name": "none", "time_ms": 0, "optimal_proven": false, "seed": 42, "tie_break": "score_desc, cost_asc, id_asc"},
  "warnings": ["필수 포함 후보 D-20250630-0003의 비용이 확인되지 않아 최적화를 수행할 수 없다"]
}
```

> `unresolved_must_include`는 `status: "unknown"`일 때만 존재한다.
> BE1은 이 필드를 확인하고 사용자에게 해당 후보의 비용 입력을 안내한다.

---

### 2.4 `compare_baselines()` — 기존 방식 비교

#### 입력

```python
result = compare_baselines(
    optimize_result=opt_result,     # optimize_budget() 반환값
    candidates=candidates,          # 동일 후보 목록
    baselines=["receipt_order", "count_order", "risk_order"],
)
```

| 기준선 | 정렬 기준 | 비고 |
|---|---|---|
| `receipt_order` | 가장 오래된 접수일 → ID 순 | **기본 비교 기준선**. 접수일 없으면 최하위 |
| `count_order` | 발생 건수 내림 → ID 순 | |
| `risk_order` | 위험도 점수 내림 → ID 순 | |

모든 기준선은 필수 안전조치를 먼저 포함하고 나머지를 순서대로 탐욕 선택.

#### 출력

```json
{
  "cityflow": {
    "selected_ids": ["D-20250630-0003", "D-20250630-0001", "D-20250630-0002"],
    "total_cost_won": 2011500,
    "total_benefit_won": 9834500,
    "benefit_known_count": 3,
    "benefit_unknown_count": 0,
    "count": 3,
    "warnings": []
  },
  "baselines": {
    "receipt_order": {
      "selected_ids": ["D-20250630-0003", "D-20250630-0001", "D-20250630-0002"],
      "total_cost_won": 2011500,
      "total_benefit_won": 9834500,
      "benefit_known_count": 3,
      "benefit_unknown_count": 0,
      "count": 3,
      "sort_criterion": "가장 오래된 접수일 → ID 순",
      "overlap_with_cityflow": 3,
      "warnings": []
    }
  },
  "comparison_note": "가정된 비교 기준선이다. 실제 공공기관의 기존 처리 방식이라고 단정하지 않는다."
}
```

> `benefit_unknown_count > 0`이면 `total_benefit_won`은 편익 확인된 항목만의 합계이며, 경고 메시지가 포함된다.
> 편익이 null인 것(미확인)과 0인 것(실제 편익 없음)은 구분된다.

---

### 2.5 `generate_report()` — 보고서 생성

#### 입력

```python
result = generate_report(
    optimize_result=opt_result,
    comparison=cmp_result,           # None이면 비교 섹션 생략
    risk_assessment=risk_result,     # None이면 위험 상세 생략
    cost_estimation=cost_result,     # None이면 비용 상세 생략
    kind="budget_summary",           # "budget_summary" | "candidate_assessment"
    format="html",                   # "html" | "dict"
    template_mode=True,              # True=템플릿, False=생성형AI(미구현)
)
```

#### 출력

```json
{
  "kind": "budget_summary",
  "format": "html",
  "template_mode": true,
  "content": "<!DOCTYPE html>...",
  "data_as_of": {},
  "sources": [],
  "warnings": []
}
```

- `format="dict"`: content가 구조화된 dict (JSON 가능)
- `format="html"`: content가 HTML 문자열
- DOCX 변환은 BE1에서 HTML→DOCX로 처리

---

## 3. 오류 처리

### 3.1 예외 → HTTP 변환

```python
from ml.engine.types import EngineError, ValidationError

try:
    result = optimize_budget(...)
    # status 확인 — "unknown", "infeasible" 등은 예외가 아닌 정상 응답
    return JSONResponse(status_code=200, content=result)
except ValidationError as e:
    # e.field: 문제 필드 (예: "budget_won", "weights")
    return JSONResponse(status_code=422, content={
        "detail": {"code": "INVALID_INPUT", "message": str(e), "fields": [e.field] if e.field else []}
    })
except EngineError as e:
    return JSONResponse(status_code=500, content={
        "detail": {"code": "ENGINE_ERROR", "message": str(e)}
    })
```

### 3.2 변환 규칙 테이블

| 엔진 상태 | BE1 HTTP | 조건 | BE1 처리 |
|---|---|---|---|
| `ValidationError(message, field)` | **422** | 잘못된 사용자 입력 (음수 예산, weights 오류 등) | 오류 메시지 표시 |
| `EngineError(message)` | **500** | 엔진 내부 오류 (모델 파일 없음 등) | 시스템 오류 처리 |
| `status: "optimal"` | **200** | 정상적으로 최적화 완료 | 결과 사용 |
| `status: "feasible"` | **200** | 시간 내 최적 미증명 | 결과 사용 가능 |
| `status: "unknown"` | **200** | 필수 후보 비용 미확인으로 계산 불가 | `unresolved_must_include` 확인, 비용 입력 안내 |
| `status: "infeasible"` | **200** | 필수 후보 비용이 실제 예산을 초과 | 예산 부족 안내 |
| `status: "no_candidates"` | **200** | 유효 후보 없음 | 후보 없음 안내 |
| `held[].reason: "input_needed"` | — | 일반 후보 비용 미확인으로 해당 후보 평가 보류 | 보류 목록 표시 |
| `held[].reason: "benefit_unknown"` | — | 편익 미확인으로 해당 후보 평가 보류 | 보류 목록 표시 |

### 3.3 BE1 API 오류 응답 형식

```json
// ValidationError → HTTP 422
{
  "detail": {
    "code": "INVALID_INPUT",
    "message": "budget_won은 1 이상 정수여야 한다",
    "fields": ["budget_won"]
  }
}

// EngineError → HTTP 500
{
  "detail": {
    "code": "ENGINE_ERROR",
    "message": "모델 파일 없음: /path/to/model.pkl"
  }
}
```

> **변경사항 (v0.3.1):** 필수 후보 비용 null은 더 이상 `ValidationError`를 발생시키지 않는다.
> 대신 `status: "unknown"` + `unresolved_must_include`로 HTTP 200을 반환한다.
> 이는 사용자 입력 오류가 아니라 데이터 부족 문제이므로 정상 응답으로 처리한다.

---

## 4. 데이터 흐름

```
[원본 데이터]  → [전처리/군집화]  → [위험 평가]  → [비용 산정]  → [후보 목록]
 data-raw/       AI 배치             assess_risk     estimate_cost    JSON/GeoJSON
                                                                         ↓
                                                              [BE1 저장/API 제공]
                                                                         ↓
                                                              [사용자 요청]
                                                                         ↓
                                                              optimize_budget
                                                              compare_baselines
                                                              generate_report
                                                                         ↓
                                                              [BE1 결과 저장]
```

### 4.1 배치 처리 (AI → BE1)

| 단계 | 함수 | 타이밍 | 출력 |
|---|---|---|---|
| 군집화 + 위험 평가 | `assess_risk` | 데이터 갱신 시 | PotholeCluster + 위험 점수 |
| 비용 산정 | `estimate_cost` | 위험 평가 후 | 비용 추정 |
| 후보 생성 | (조합) | 비용 산정 후 | Candidate JSON |

배치 결과를 `ml/output/candidates.json`, `ml/output/clusters.geojson` 등에 저장.
BE1은 이 파일을 읽어서 서비스 제공.

### 4.2 온라인 처리 (BE1 → 엔진)

| API 경로 | 엔진 함수 | 호출 시점 |
|---|---|---|
| `POST /api/optimize` | `optimize_budget` | 사용자 예산 요청 |
| `GET /api/report/{id}` | `generate_report` | 보고서 조회 |
| (내부) | `compare_baselines` | 최적화 후 자동 |

---

## 5. 데이터 저장 및 형식

### 5.1 AI(DATA) 저장소에서 관리

| 경로 | 내용 | 형식 |
|---|---|---|
| `data-raw/` | 원본 데이터 (수정 안 함) | CSV, GeoJSON 등 |
| `ml/output/candidates.json` | 서비스용 후보 목록 | JSON |
| `ml/output/clusters.geojson` | 군집 좌표 | GeoJSON |
| `ml/output/metadata.json` | 데이터 버전, 생성 시점, 출처 | JSON |
| `ml/models/` | 학습된 모델 파일 | pickle/joblib |

### 5.2 BE1(Backend) 저장소에서 관리

| 대상 | BE1 담당 |
|---|---|
| 민원 상태 | BE1 |
| 예산 요청 이력 | BE1 |
| 최적화 실행 결과 | BE1 (엔진 반환값 저장) |
| 보고서 이력 | BE1 |

**원칙:**
- 엔진은 BE1 DB에 직접 접근하지 않음
- 엔진이 결과를 반환하면 BE1이 저장
- 절대 경로 의존 없음 (설정 파일 또는 환경변수)

### 5.3 데이터 버전 관리

```json
{
  "data_version": "2025-06-30-v1",
  "generated_at": "2026-11-28T15:00:00+09:00",
  "pothole_source": {
    "file": "대구_포트홀_2025.csv",
    "rows_original": 7601,
    "rows_valid": 7229,
    "period": "2025-01-02 ~ 2025-12-31",
    "basis": "actual",
    "source_id": "S-01"
  },
  "model_version": null,
  "config_hash": "a1b2c3d4e5f6",
  "engine_version": "0.3.1"
}
```

---

## 6. 모델 미완성 시 동작

| 상황 | 동작 | 표시 |
|---|---|---|
| `model_path=None` | 규칙 기반 (발생건수·재발·면적 가중합) | `method: "rule"` |
| `repave_cost_per_m2_won=None` | 비용 미산정, 보류 | `basis: "unknown"`, `value_won: null` |
| 비용 null인 후보 | 최적화에서 보류 | `held: [{reason: "input_needed"}]` |
| 모델 파일 없음 | `EngineError` | BE1 → 500 또는 규칙 기반 fallback |

---

## 7. BE1 기존 API와의 차이점

기존 `docs/phase-0.2/data-model-api-draft.md` (v0.4) 대비:

| 항목 | v0.4 | v2 엔진 | 변경 사유 |
|---|---|---|---|
| 후보 유형 | A, CE, CC, CS, D | **D만** (A/C 보류) | v2 범위 축소 |
| 처방 | T-ACC-SPOT, T-ROUNDABOUT, T-SZ-CAM 등 | **T-REPAVE만** (D용) | v2 범위 |
| `per_repair_cost_won` | 없음 | **추가 검토** | 건당 보수비 입력 |
| 비교 기준선 | 없음 | `compare_baselines` 함수 | 신규 |
| 위험 격자 | RiskCell 500m 격자 | **보류** | MVP 2 |
| AccidentHotspot, ProtectedZone | 별도 엔티티 | **보류** (보조 데이터로만) | v2 범위 |
| 보고서 | HTML/DOCX | HTML (DOCX는 BE1 변환) | 역할 분리 |

**BE1에 변경 요청이 필요한 항목:**
1. `OptimizeRequest.overrides`에 `per_repair_cost_won` 필드 추가 검토
2. 비교 기준선 결과를 `OptimizeResult`에 포함할지 별도 endpoint로 할지
3. 후보 목록 API에서 D유형만 반환하는 필터

**AI 쪽에서 임의 변경하지 않는 항목:**
- API 경로, HTTP 상태 코드, 오류 형식
- BE1 저장 방식, DB 스키마
- 공통 ID 규칙, 좌표계, 금액 단위

---

## 8. BE1 연동용 Mock

`ml/engine/sample/run_sample.py`를 실행하면 5개 함수 전체를 순서대로 호출한다.

```bash
cd /path/to/DATA
python3 -I ml/engine/sample/run_sample.py
```

입력: `ml/engine/sample/sample_input.json`  
출력: `ml/engine/sample/sample_output.json`

BE1은 엔진 완성 전에도 `sample_output.json`의 형식으로 Mock 응답을 만들 수 있다.

---

## 9. 현재 상태 및 일정

| 기능 | 상태 | 비고 |
|---|---|---|
| `assess_risk` (규칙) | **동작** | model_path=None |
| `assess_risk` (모델) | **동작** | LR P@20=1.0, AUROC=0.672 (spatial block CV) |
| `estimate_cost` | **동작** | 단가 근거 추가 조사 중 |
| `optimize_budget` | **동작** | OR-Tools CP-SAT |
| `compare_baselines` | **동작** | 3개 기준선 |
| `generate_report` (템플릿) | **동작** | 상세 템플릿 개선 예정 |
| `generate_report` (생성형) | 미구현 | 서비스 LLM 확정 후 |
| 배치 전처리 (군집화) | **동작** | 30m Union-Find, Playbook spatial_components |
| 데이터 추가 확보 | 진행 중 | 보수비, 예산 자료 |
