# QA 감사 보고서 — 포트홀 정제 데이터

> 감사일: 2026-11-28
> 감사 방법: 원본 CSV와 정제 JSON을 독립적으로 읽어 수치 대조
> 원본: `data/raw/대구_포트홀_2025_원본.csv`
> 정제본: `data/cleaned/potholes_2025.json`
> 메타데이터: `data/cleaned/metadata.json`

---

## 종합 결과: 8항목 전체 PASS

---

## 1. 행 수·컬럼 수·결측률 대조 — PASS

| 항목 | 원본 | 정제본 |
|------|------|--------|
| 행 수 | 7,601 | 7,594 (차이 7 = 중복 제거) |
| 컬럼 수 | 12 | — (JSON 필드 구조) |

### 원본 컬럼별 결측률 (독립 계산)

| 컬럼 | 결측 | 결측률 |
|------|------|--------|
| 접수일자 | 0 | 0.0% |
| 완료일자 | 0 | 0.0% |
| 유형1 | 0 | 0.0% |
| 유형2 | 75 | 1.0% |
| 방향 | 0 | 0.0% |
| 차선 | 57 | 0.7% |
| 상태 | 0 | 0.0% |
| 보수규모 | 0 | 0.0% |
| 보수면적 | 0 | 0.0% |
| 작업자 | 307 | 4.0% |
| 위도 | 0 | 0.0% |
| 경도 | 0 | 0.0% |

> source-ledger.md의 수치와 일치.

---

## 2. 중복 7건 검증 — PASS

| 항목 | 값 |
|------|-----|
| 완전 동일 중복 행 | 7건 |
| 고유 행 | 7,594건 |
| 검산 | 7,594 + 7 = 7,601 ✓ |

---

## 3. 실명 미포함 전수 검사 — PASS

| 검사 | 결과 |
|------|------|
| 허용 외 worker_group 값 | 0건 |
| 원본 '작업자'/'worker_raw'/'worker_name' 필드 유출 | 0건 |
| worker_group 고유값 | 소파조, 절삭조, 미상 (3개만) |

---

## 4. status_source 전수 확인 — PASS

| status | status_source | 건수 | 규칙 |
|--------|---------------|------|------|
| COMPLETED | ACTUAL | 7,244 | 완료 → ACTUAL ✓ |
| PENDING | ESTIMATED | 301 | 일반 → ESTIMATED ✓ |
| IN_PROGRESS | ESTIMATED | 49 | 접수 → ESTIMATED ✓ |
| **불일치** | | **0건** | |

---

## 5. 면적=0 → null + reason 코드 — PASS

| 항목 | 값 |
|------|-----|
| 원본 면적=0 | 410건 |
| 중복 제거로 빠진 면적=0 | 6건 |
| 정제본 repair_area_m2=null | 404건 (410 − 6 = 404 ✓) |
| area_zero_reason 있음 | 404건 (100%) |
| area_zero_reason 없음 | 0건 |
| 이유 코드 종류 | NOT_STARTED, AREA_MISSING |
| 정제본 repair_area_m2=0 (null 아닌 0) | 0건 ✓ |

---

## 6. complaint_id 순번 — PASS

| 항목 | 값 |
|------|-----|
| 범위 | C-0001 ~ C-7594 |
| 빠짐 없는 순번 | ✓ |

---

## 7. location null — PASS

| 항목 | 값 |
|------|-----|
| location=null | 0건 |

> 원본에 위도·경도 결측이 0건이므로 정제본에서도 모두 좌표 존재.

---

## 8. metadata.json 일치 — PASS

| 필드 | metadata.json | 실제 | 일치 |
|------|---------------|------|------|
| rows_original | 7,601 | 7,601 | ✓ |
| rows_cleaned | 7,594 | 7,594 | ✓ |
| data_version | potholes-2025-v1 | — | — |
| source.data_number | 15162652 | — | — |
| period.first_received | 2025-01-02 | — | — |
| period.last_received | 2025-12-31 | — | — |
