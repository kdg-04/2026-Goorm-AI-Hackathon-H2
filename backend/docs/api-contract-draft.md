# CityFlow AI API 계약 초안

> **상태: 초안, 합의 전** — 경로·필드·상태 전이·단위 모두 확정 아님. 팀장·FE1·FE2·BE2 합의 후 단일 원문으로 갱신한다.

## 공통

- Base: `/api/v1`
- ID 형식: 민원 `C-NNNN`, 보수대상 `R-NNNN`, 분석 `A-NNNN`, 계획 `P-NNNN`, 평가서 `E-NNNN`, 보고서 `RPT-NNNN`
- 금액: 원(₩) 단위 정수
- 좌표: WGS84 (EPSG:4326), GeoJSON은 `[lng, lat]` 순서
- 값 출처 구분: `ACTUAL` / `ESTIMATED` / `MOCK` / `UNKNOWN` — 주요 값마다 `_source` 필드 부착
- null 처리: 값이 없으면 `null` + `_reason` 또는 `_unknown_reason` 필드. 0이나 정상으로 대체 금지
- 오류: `{"detail": "...", "code": "..."}` 형식, 표준 HTTP 상태 코드. code 값: `NOT_FOUND`(404), `CONFLICT`(409), `VALIDATION_ERROR`(422)
- 시뮬레이션 구분: 모든 단건·목록·생성·수정 응답에 `data_meta.is_simulation` 포함
- stub 표시: 팀장 엔진 연결 전 모든 엔진 결과에 `_stub: true`, `_stub_note` 포함
- null 위험 점수: `risk_score`가 null이면 `risk_score_unknown_reason` 사유 필드 제공. 예산 최적화에서 위험 점수 없는 대상은 자동 선정하지 않고 unselected에 사유와 함께 표시
- 예산 최적화 단가 옵션: `repair_cost_per_m2_won` (선택 필드) — 보내면 비용 미확인 대상에 `평균면적(10㎡) × 단가`로 추정, `cost_source=ESTIMATED`. 안 보내면 null + 사유 유지
- baseline 비교 기준: 접수 순서(`received_at` 오름차순)로 예산 닿는 데까지 선정 (위험도 미고려)
- 수리 완료 제외: 연결 민원 전부 COMPLETED → 후보 제외(`reason: "보수 완료"`). 일부만 COMPLETED → 후보 유지(`partially_completed: true`, `completed_count`). 처리 민원 수는 `active_complaint_ids`(COMPLETED 제외) 기준
- 고위험 집계: `risk_level`이 `HIGH` 또는 `CRITICAL`인 대상. `risk_level`이 null이면 `*_risk_unknown_count`에 별도 집계
- 보고서 조회: `GET /reports` 목록에 `expired: true/false` 표시. `GET /reports/{report_id}` 단건 조회 (E-NNNN=평가서, RPT-NNNN=종합)

## 엔드포인트

| 메서드 | 경로 | 소비자 | 설명 |
|--------|------|--------|------|
| GET | `/health` | 운영 | 서버 상태 |
| GET | `/dashboard/summary` | FE1 | 집계 (전체·미처리·처리중·완료·긴급) |
| GET | `/complaints` | FE1 | 민원 목록 (`?format=geojson`이면 GeoJSON) |
| GET | `/complaints/{id}` | FE1·FE2 | 민원 상세 |
| POST | `/complaints` | FE1 | 신규 접수 (시연용) |
| PATCH | `/complaints/{id}/status` | FE1 | 상태 변경 (시연용) |
| POST | `/analysis` | FE2 | 위험 평가 요청 |
| GET | `/analysis/{analysis_id}` | FE2 | 분석 결과 조회 |
| POST | `/budget/optimize` | FE2 | 예산 최적화 (baseline: 접수순 비교) |
| GET | `/reports` | FE2 | 보고서 목록 (page·size 페이지네이션, expired 표시) |
| GET | `/reports/{analysis_id}/evaluation` | FE2 | 개별 평가서 |
| GET | `/reports/{report_id}` | FE2 | 보고서 단건 조회 (RPT-NNNN 또는 E-NNNN, 없으면 404) |
| POST | `/reports/comprehensive` | FE2 | 종합 보고서 생성 |
| GET | `/map/config` | FE1·FE2 | 지도 설정 (인증 없음) |

## 상태 전이 (시연용)

```
PENDING → IN_PROGRESS → COMPLETED
```

역행 불가. 실제 기관 상태는 변경하지 않는다.

## GET /map/config

인증 없음. 지도 초기화에 필요한 설정을 반환한다.

```json
{
  "kakao_app_key": "abc123" | null,
  "kakao_app_key_missing_reason": null | "서버에 카카오 키 미설정",
  "center": {"lat": 35.8714, "lng": 128.6014},
  "zoom_level": 8,
  "boundary": [[[lat, lng], ...]],
  "boundary_source": "행정동 경계 vuski/admdongkor (CC BY 4.0), 대구 150동 합침"
}
```

- `kakao_app_key`: 환경변수 `KAKAO_JS_APP_KEY`에서 읽음. 없으면 `null` + `kakao_app_key_missing_reason` (HTTP 200 유지)
- `boundary` 좌표 순서: **`[lat, lng]`** (카카오맵 형식). GeoJSON `[lng, lat]`과 반대이므로 주의
- `boundary`는 대구시 외곽 경계 (행정동 150개 합침, 단순화 ~400점, 닫힌 ring)
- `center`, `zoom_level`은 `app/map_config.json`에서 읽음

## 분석 결과 유효성

- 서버 가동 중 만료된 결과 접근 → `409` + 재분석 안내
- 서버 재시작 후 소실된 결과 → `404` + 재분석 안내
- 계획·보고서는 동일 `analysis_id`·`data_snapshot_time` 참조 필수

## 합의 대기

- [ ] 상태 명칭·긴급 건 판정 기준
- [ ] 저장 방식 (JSON/SQLite)
- [ ] 팀장 엔진 함수 시그니처
- [ ] BE2 정제 데이터 스키마
- [ ] 0원 예산 처리 (422 vs 빈 계획)
- [ ] 예산 상한값
