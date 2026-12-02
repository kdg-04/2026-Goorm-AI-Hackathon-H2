# BE2 최종 보고서 — 공공 데이터 수집·정제·품질 검증

> 담당: BE2 (cyg)
> 브랜치: `cyg`
> 작성일: 2026-11-28

---

## 1. 담당 역할

공공 데이터 확보, 정제, 품질 검증. 원본에서 개인정보를 제거하고, API 계약(kdg 브랜치)에 맞는 정제 JSON을 생성하여 BE1·팀장에게 전달.

---

## 2. 구현 기능

| 기능 | 설명 |
|------|------|
| 출처 원장 | 4건 데이터 소스의 이용 조건·기관·수집일·행수·결측률 기록 |
| 필드 대응표 | 원본 12컬럼 → API 모델(complaint.py) 필드 매핑 + `_source` 필드 |
| 정제 스크립트 | 원본 CSV → JSON 변환 (중복 제거, 상태 매핑, 실명 제거, 면적=0 null 처리) |
| 행정동 경계 추출 | 전국 GeoJSON에서 대구 150동 추출 (33MB → 0.62MB) |
| 비용 근거 조사 | 표준시장단가(LC40·DC221), 광주 재포장 역산, 영조물 배상 사례 |
| 품질 보고서 | 행 수·처리 건수·상태 분포·null 수 |
| QA 감사 | 별도 세션에서 10항목 독립 검증 |
| 테스트 | 실명(3) + ID 중복 + 면적0비용0 + 상태 매핑 = 6개 |

---

## 3. 변경 파일 목록 (18개)

| 경로 | 용도 |
|------|------|
| `data/scripts/clean_potholes.py` | 정제 스크립트 |
| `data/cleaned/potholes_2025.json` | 정제 결과 (7,594건) |
| `data/cleaned/metadata.json` | 정제 메타데이터 (버전·출처·행수·기간) |
| `data/processed/daegu_dong.geojson` | 대구 행정동 경계 150동 |
| `data/raw/.gitignore` | 원본 CSV 커밋 차단 (실명 포함) |
| `data/raw/.gitkeep` | 디렉토리 유지 |
| `data/cleaned/.gitkeep` | 디렉토리 유지 |
| `data/mock/.gitkeep` | 디렉토리 유지 |
| `data/scripts/.gitkeep` | 디렉토리 유지 |
| `data/README.md` | data/ 디렉토리 구조 설명 |
| `data/sources/data-survey.md` | 자료별 조사표 |
| `data/sources/cleaning-plan.md` | 정제 및 품질 검증 계획 |
| `docs/data/source-ledger.md` | 출처 원장 (4건 데이터) |
| `docs/data/field-mapping.md` | 원본→API 필드 대응표 + 상태 매핑 + _source |
| `docs/data/cost-basis.md` | 보수 비용 근거 |
| `docs/data/quality-report.md` | 정제 품질 보고서 |
| `docs/data/qa-audit.md` | QA 독립 감사 보고서 |
| `tests/test_no_real_names.py` | 정제본 검증 테스트 (6개) |

---

## 4. 실행 명령과 결과

### 정제 스크립트

```
python data/scripts/clean_potholes.py
```

| 항목 | 값 |
|------|-----|
| 원본 행 수 | 7,601 |
| 정제 후 행 수 | 7,594 |
| 중복 제거 | 7건 |
| 실명 차단 (→미상) | 8건 |
| 미완료 완료일자 null | 350건 |
| 면적=0 null | 404건 |

### 테스트

```
python tests/test_no_real_names.py
```

| 테스트 | 결과 |
|--------|------|
| worker_group 허용값만 존재 | **PASS** |
| worker 미허용 필드 없음 | **PASS** |
| 원본 작업자 컬럼 미유출 | **PASS** |
| complaint_id 중복 없음 | **PASS** |
| 면적 null인데 비용 0인 행 없음 | **PASS** |
| 일반→PENDING + status_source 전수 검증 | **PASS** |

### QA 독립 감사 (10항목)

| # | 항목 | 결과 |
|---|------|------|
| 1 | 행 수 대조 | **PASS** |
| 2 | 컬럼별 결측률 | **PASS** |
| 3 | 중복 7건 검증 | **PASS** |
| 4 | 좌표계 범위 | **PASS** |
| 5 | complaint_id 순번 | **PASS** |
| 6 | 실명 미포함 전수 검사 | **PASS** |
| 7 | 비용 출처 (cost=null, UNKNOWN) | **PASS** |
| 8 | 상태 매핑 교차표 근거 | **PASS** |
| 9 | metadata.json 수치 | **PASS** |
| 10 | 면적=0 처리 | **PASS** |

### NOT_VERIFIED (외부 확인 필요)

| 항목 | 사유 |
|------|------|
| 좌표계 WGS84 | 원본 메타데이터에서 공식 확인 안 됨 (값 범위로 추정) |
| 보수면적 단위 m² | 원본 명세 미확인 (추정) |
| 상태 매핑 (일반/접수/완료 의미) | 공단 내부 용어 정의 미확인 (데이터 패턴 추정) |

---

## 5. 미완료와 제약

### 미완료

| 항목 | 상태 | 비고 |
|------|------|------|
| 공간 조인 (좌표 → 구·동 이름) | 미구현 | daegu_dong.geojson 준비 완료, 스크립트 미작성 |
| Mock 데이터 생성 | 미구현 | cleaning-plan Phase 3 |
| TAAS 교통사고 데이터 | 미조사 | 지시서에 명시된 보조 데이터 |
| 소파보수·덧씌우기 총 단가 (재료비 포함) | UNKNOWN | 표준시장단가에 노무비+장비비만 있음, 재료비 별도 필요 |
| 대구시 도로 유지보수 세출 예산 | UNKNOWN | 지방재정365 접근 불가 |

### 제약

- 원본 CSV에 실명 포함 → Git 커밋 불가 (공공데이터포털 15162652에서 재다운로드)
- 행정동 GeoJSON 전국판 33MB → Git 커밋 불가 (GitHub vuski/admdongkor에서 재다운로드)
- 비용 단가 출처 대부분 접근 불가 (로그인·SSL·timeout)

---

## 6. 데이터 출처

| # | 데이터명 | 기관 | URL | 이용 조건 | 비고 |
|---|----------|------|-----|-----------|------|
| 1 | 대구 포트홀 발생 정보 2025 | 대구공공시설관리공단 | data.go.kr/data/15162652 | 제한 없음 | 원본 7,601행, 실명 포함으로 미커밋 |
| 2 | 행정동 경계 (전국) | vuski/admdongkor | github.com/vuski/admdongkor | CC BY 4.0 | 33MB, 미커밋. 대구 150동 추출본만 커밋 |
| 3 | 대구서구 교통개선사업 | 대구광역시 서구 | data.go.kr/data/15110568 | 미확인 (페이지 404) | 17행, 비용 참고용 |
| 4 | 건설공사 표준시장단가 2025 상반기 | 국토교통부·KICT | PDF (네이버 호스팅) | — | LC40·DC221 단가, 재료비 미포함 |

---

## 7. 연동 요청

### BE1 (kdg)에게

- `data/cleaned/potholes_2025.json` — 7,594건 정제본. `complaint_id`, `status`, `location`, `damage_type` 등 API 계약 필드 준수.
- `data/cleaned/metadata.json` — 버전·행수·기간. 서버 로딩 시 `data_meta.snapshot_time`에 `generated_at` 사용 가능.
- `status_source`가 `ESTIMATED`인 건(PENDING 301 + IN_PROGRESS 49)은 공단 정의 확인 후 변경 가능성 있음.
- `cost`는 전부 null — 예산 최적화 시 `repair_cost_per_m2_won` 옵션 사용 또는 null 유지.

### 팀장에게

- 상태 매핑 (일반→PENDING, 접수→IN_PROGRESS) 공단 정의와 대조 필요.
- 비용 계산식(건당 고정비 + 면적×단가) 합의 필요. 면적 분포: 소파조 중앙값 0.10㎡, 절삭조 중앙값 0.24㎡.
- 위험도 엔진 연결 시 `risk_score`, `risk_level` 필드 채워주면 정제본에 반영 가능.
- 공간 조인(좌표→구·동) 스크립트는 daegu_dong.geojson 준비 완료, 필요 시 바로 구현.

### FE에게

- GeoJSON 응답 시 좌표 순서 `[lng, lat]` (CSV 원본은 lat, lng).
- `location_missing_reason` 필드는 현재 전부 null (좌표 결측 0건).
- `area_zero_reason` 필드: `NOT_STARTED` / `AREA_MISSING` — UI에서 "면적 미확정" 표시 참고.
