# 포트홀 정제 품질 보고서

> 생성일: 2026-11-28
> 스크립트: `data/scripts/clean_potholes.py`
> 입력: `data/raw/대구_포트홀_2025_원본.csv`
> 출력: `data/cleaned/potholes_2025.json`

---

## 행 수 요약

| 단계 | 행 수 | 빠진 건수 | 비고 |
|------|-------|-----------|------|
| 원본 CSV | 7,601 | — | |
| 중복 제거 후 | 7,594 | −7 | 완전히 동일한 행, 첫 행만 보존 |
| **최종 출력** | **7,594** | | |

## 단계별 처리 건수

| 처리 | 건수 | 설명 |
|------|------|------|
| 중복 제거 | 7 | 완전 동일 행 |
| 실명 차단 | 8 | 작업자에 개인정보 의심값 → `미상` 처리, 원본값 미출력 |
| 미완료 완료일자 null 처리 | 350 | 상태≠COMPLETED인데 완료일자 있음 → `completed_at=null`, 원본은 `completed_at_raw`에 보존 |
| 면적=0 null 처리 | 404 | `repair_area_m2=null` + `area_zero_reason` 코드 부여 |
| 상태 매핑 불가 | 0 | 모든 원본 상태값이 매핑됨 |

## 상태 분포

| API status | status_source | 원본 상태 | 건수 |
|------------|---------------|-----------|------|
| COMPLETED | ACTUAL | 완료 | 7,244 |
| PENDING | ESTIMATED | 일반 | 301 |
| IN_PROGRESS | ESTIMATED | 접수 | 49 |
| **합계** | | | **7,594** |

> `status_source`: 완료만 `ACTUAL`, 접수·일반은 `ESTIMATED` (데이터 패턴 추정, 공단 정의 미확인).

## 작업조 분포

| worker_group | 건수 |
|--------------|------|
| 소파조 | 6,254 |
| 절삭조 | 1,031 |
| 미상 | 309 |
| **합계** | **7,594** |

## 면적=0 이유 코드 분포

| area_zero_reason | 건수 |
|------------------|------|
| NOT_STARTED | 301 |
| AREA_MISSING | 103 |
| **합계** | **404** |

## 컬럼별 null 수

| 필드 | null 수 | null률 | 사유 |
|------|---------|--------|------|
| `cost` | 7,594 | 100.0% | 원본에 비용 정보 없음 |
| `repair_area_m2` | 404 | 5.3% | 면적=0 → null 처리 |
| `completed_at` | 350 | 4.6% | 미완료 건 |
| `lane` | 56 | 0.7% | 원본 결측 |
| `complaint_id` | 0 | 0.0% | |
| `received_at` | 0 | 0.0% | |
| `status` | 0 | 0.0% | |
| `damage_type` | 0 | 0.0% | |
| `location` | 0 | 0.0% | |
| `worker_group` | 0 | 0.0% | |
| `direction` | 0 | 0.0% | |
| `repair_size` | 0 | 0.0% | |

## 테스트 결과 (6/6 PASS)

| 테스트 | 결과 |
|--------|------|
| 실명: worker_group 허용값만 존재 | PASS |
| 실명: worker 관련 미허용 필드 없음 | PASS |
| 실명: 원본 작업자 컬럼 미유출 | PASS |
| ID 중복: complaint_id 유일성 | PASS |
| 면적0 비용0: 면적 null인데 비용 0인 행 없음 | PASS |
| 상태 매핑: 일반→PENDING, status_source 검증 | PASS |
