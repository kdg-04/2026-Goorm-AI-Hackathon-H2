# 포트홀 원본 → API 필드 대응표

> 작성일: 2026-11-28
> 기준: `app/models/complaint.py`, `app/models/common.py` (kdg 브랜치)
> 계약: `docs/api-contract-draft.md` (kdg 브랜치, 초안 — 합의 전)
> 원본: `data/raw/대구_포트홀_2025_원본.csv` (12컬럼, 7,601행)

---

## 민원 ID 생성 규칙

원본에 ID 컬럼이 없으므로 아래 규칙으로 부여한다:
1. 접수일자 오름차순 정렬
2. 같은 접수일자 내에서 원본 행 번호 순
3. `C-0001`부터 순번 부여

---

## 필드 대응표

| # | 원본 컬럼 | API 필드 | 변환 방법 | 값 구분 |
|---|----------|----------|-----------|---------|
| 1 | (없음 — 생성) | `complaint_id` | 접수일자 순 정렬 → C-0001부터 순번 | ACTUAL |
| 2 | 접수일자 | `received_at` | 그대로 사용 (YYYY-MM-DD) | ACTUAL |
| 3 | 완료일자 | `completed_at` | 상태≠COMPLETED이면 null, 원본값은 `completed_at_raw`에 보존 | ACTUAL |
| 4 | 유형1+유형2 | `damage_type` | 포트홀 데이터이므로 전체 `POTHOLE`. 원본 유형1·유형2는 `damage_type_detail`에 보존 | ESTIMATED |
| 5 | 유형1 | `damage_type_detail.category` | 그대로 (예: 도로포장) | ACTUAL |
| 6 | 유형2 | `damage_type_detail.subcategory` | 그대로 (예: 포트홀신고). 결측 75건 → null | ACTUAL |
| 7 | 방향 | `direction` | 그대로 (예: → / 동) | ACTUAL |
| 8 | 차선 | `lane` | 그대로 (예: 4 차선). 결측 57건 → null | ACTUAL |
| 9 | 상태 | `status` | 완료→`COMPLETED`(ACTUAL), 접수→`IN_PROGRESS`(ESTIMATED), 일반→`PENDING`(ESTIMATED) | — |
| 10 | 보수규모 | `repair_size` | 문자열 그대로 (예: "0.3 X 0.3"). 합의 후 파싱 가능 | ACTUAL |
| 11 | 보수면적 | `repair_area_m2` | 면적>0: 숫자 그대로 (m² 추정). 면적=0 (410건): null + `area_zero_reason` | ACTUAL |
| 12 | 작업자 | `worker_group` | 소파→`소파조`, 절삭→`절삭조`, 그 외/빈값→`미상` (개인정보 제거) | ACTUAL |
| 13 | 위도 | `location.lat` | 그대로 (WGS84 추정) | ACTUAL |
| 14 | 경도 | `location.lng` | 그대로 (WGS84 추정) | ACTUAL |

## `_source` 필드 목록

> API 계약: "주요 값마다 `_source` 필드 부착" (`ACTUAL`/`ESTIMATED`/`MOCK`/`UNKNOWN`)

| 값 필드 | 출처 필드 | 기본값 | 비고 |
|---------|-----------|--------|------|
| `status` | `status_source` | 완료 → `ACTUAL`, 접수·일반 → `ESTIMATED` | 완료만 원본 의미 그대로, 접수·일반은 패턴 추정 |
| `damage_type` | `damage_type_source` | `ESTIMATED` | 원본 유형1≠DamageType enum, 일괄 POTHOLE 처리 |
| `location` | `location_source` | `ACTUAL` | 원본 좌표 그대로 |
| `cost` | `cost_source` | `UNKNOWN` | 원본에 비용 없음 |
| `repair_area_m2` | `repair_area_m2_source` | `ACTUAL` (면적>0) / `UNKNOWN` (면적=0) | |
| `worker_group` | `worker_group_source` | `ACTUAL` | 3분류 매핑이지만 원본 기반 |
| `data_source` | — | `ACTUAL` | 전체 레코드 출처 (Complaint 모델 필드) |

## API에 있지만 원본에 없는 필드

| API 필드 | 설명 | 값 구분 | 비고 |
|----------|------|---------|------|
| `repair_target_id` | 보수대상 ID (R-NNNN) | — | 1:1 가정, complaint_id 순번과 동일하게 부여 |
| `risk_level` | 위험 등급 | — | 팀장 엔진에서 산출, BE2 범위 아님 |
| `risk_score` | 위험 점수 | — | 팀장 엔진에서 산출, BE2 범위 아님 |
| `cost` | 보수 비용 | UNKNOWN | 원본에 비용 없음. null + `cost_unknown_reason` |
| `dong_name` | 행정동 이름 | ACTUAL (예정) | daegu_dong.geojson 공간 조인으로 생성 |
| `gu_name` | 구 이름 | ACTUAL (예정) | daegu_dong.geojson 공간 조인으로 생성 |
| `location.address` | 주소 | — | 원본에 없음, 역지오코딩 시 추가 가능 |

## GeoJSON 좌표 순서 주의

- 원본 CSV: 위도(lat), 경도(lng) 순서
- API GeoJSON 응답: `[lng, lat]` 순서 (GeoJSON 표준)
- 변환 시 순서 뒤집기 필요

## 상태 매핑

> ⚠️ 데이터 패턴 추정, 공단 정의 미확인. 완료만 `status_source = ACTUAL`, 나머지 `ESTIMATED`.

| 원본 상태 | API status | status_source | 건수 | 근거 |
|-----------|------------|---------------|------|------|
| 완료 | `COMPLETED` | ACTUAL | 7,244 | 보수 완료 |
| 접수 | `IN_PROGRESS` | ESTIMATED | 49 | 작업자 배정됨, 작업 진행 중 추정 |
| 일반 | `PENDING` | ESTIMATED | 301 | 작업자 빈값 + 면적 0 → 미착수 추정 |

> 공단 내부 용어 정의와 다를 수 있으므로 반드시 확인 필요.

## 면적 = 0 이유 코드

| 이유 코드 | 조건 | 건수 | 의미 | 비용 처리 |
|-----------|------|------|------|-----------|
| `NOT_STARTED` | 상태 "일반" (→`PENDING`) + 면적 0 | 301 | 미착수, 면적 미확정 | null (UNKNOWN) |
| `AREA_MISSING` | 상태 "완료"/"접수" + 면적 0 | 103 | 기록 누락 | null (UNKNOWN) |

> 면적 0 ≠ "보수면적 0㎡". 정제 시 `repair_area_m2 = null`, `area_zero_reason` 필드에 위 코드 기록.

## 합의 필요 사항

- [ ] 상태 매핑 확정: 위 매핑(완료→COMPLETED, 접수→IN_PROGRESS, 일반→PENDING)이 공단 정의와 맞는지 확인
- [ ] 보수규모 파싱 방법 (문자열 유지 vs 가로·세로 분리)
- [ ] 보수면적 단위 확정 (m²)
- [ ] 미완료 건의 완료일자 처리 (상태 "일반"인 307건은 접수일=완료일로 기록됨 — completed_at을 null로 처리)
- [ ] 비용 추정 방법·단가 기준
- [ ] 중복 행 7건 처리 기준
