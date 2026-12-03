# CityFlow AI

<sub>Road Repair Priority Decision Tool</sub>

> **"남은 예산으로 어디부터 고칠지, 근거와 함께 답한다."**
>
> 도로 파손(포트홀) 보수 기록으로 재발 위험을 평가하고, 남은 예산 안에서 보수 순서를 정해
> 기존 방식(접수 순·발생 건수 순·위험도 순)과 비교한 뒤 보고서로 내보내는 지자체용 의사결정 도구.
> 2026 구름(goorm) AI 해커톤 하반기 **대상 수상작**.

<p align="center">
  <a href="docs/CityFlow-presentation.pdf"><b>발표 자료</b></a>
  &nbsp;·&nbsp;
  <a href="docs/api-contract.md">API 계약·판정 기준</a>
  &nbsp;·&nbsp;
  <a href="backend/">백엔드</a>
  &nbsp;·&nbsp;
  <a href="engine/">AI 엔진</a>
  &nbsp;·&nbsp;
  <a href="frontend/">프론트엔드</a>
</p>

| | |
|---|---|
| **프로젝트명** | CityFlow AI |
| **행사** | 2026 구름(goorm) AI 해커톤 하반기 · 행정혁신 분야 |
| **일자** | 2026년 11월 28일 ~ 29일 |
| **결과** | 🏆 **대상** |
| **팀** | 트러블메이커 · 5인 (팀장·AI 1 · 백엔드 2 · 프론트엔드 2) |
| **팀원** | 강0제 (팀장 · AI 모델·엔진) · 조0경 (BE2 · 데이터 정제) · 고0성 (FE1 · 지도 화면) · 김0연 (FE2 · 예산 화면) |
| **내 역할** | **BE1 백엔드 리드 · 발표** — API 계약 설계, FastAPI 서버, AI 엔진·정제 데이터 통합, QA, 발표 |
| **기술** | Python 3.12 · FastAPI · Pydantic · pytest · scikit-learn · OR-Tools · React(Vite) |
| **개발 방식** | 해커톤 MVP · 역할별 AI 코딩 도구(Claude Code) + 별도 AI 검토 · 로컬 시연 |

> ### ⚠️ 이 저장소에 대하여
>
> - 5인 팀 프로젝트이며, 팀원 동의를 받아 공개한다. 팀원 이름은 가운데 글자를 가렸고, 문서 안에서는 역할(팀장·BE2·FE1·FE2)로 표기했다.
> - 발표 자료는 팀원 실명이 적힌 장(팀 소개, 마지막 장)을 개인정보 때문에 뺀 8장이다.
> - `backend/`는 내가 맡은 BE1 서버(팀 백엔드 저장소 커밋 32개 중 31개)와 BE2의 정제 데이터, `engine/`은 팀장의 AI 엔진, `frontend/`는 FE1·FE2의 화면이다.
> - 포트홀 **원본 CSV는 작업자 실명이 있어 올리지 않았다.** 정제본만 포함하며, 원본은 [공공데이터포털 15162652](https://www.data.go.kr/data/15162652/fileData.do)에서 받을 수 있다.
> - 예산·단가·감소율은 **시연용 가정**이다. 실제 대구시 계약 단가나 집행 예산이 아니다.

---

## 1. 문제

대구의 2025년 포트홀 보수 기록 7,594건을 같은 위치(30m 이내)끼리 묶으면 **3,204곳**이다.
그중 **1,347곳(42%)은 두 번 이상 다시 고쳤고**, 기록의 **75.5%** 가 이렇게 반복 보수한 자리에서 나왔다.

연말 기준으로 아직 처리하지 못한 민원은 **350건**이다. 담당자는 남은 예산으로 이 중 어디부터 고칠지 정해야 하는데, 지금은 보통 **접수한 순서**로 처리한다.

<sub>출처: 대구공공시설관리공단 포트홀 발생 정보 2025(공공데이터포털 15162652), BE2 정제본 기준</sub>

## 2. 해결 흐름

```
① 민원 지도 → ② AI 재발 위험 평가 → ③ 잔여 예산 계획(기존 방식 3가지와 비교) → ④ 보고서
```

| 기능 | 내용 | API |
|---|---|---|
| 대시보드·지도 | 민원 7,594건, 위험 등급 색, 처리 상태 통계, 실제 도로 모양 표시 | `/dashboard/summary`, `/complaints`, `/map/*` |
| 민원 상세 | 접수일, 도로명·행정구역, 주변 사고다발지역 | `/complaints/{id}` |
| AI 위험 분석 | 재발 위험 ML 모델(LogisticRegression), 미처리 민원끼리 비교한 상대 우선순위 | `POST /analysis` |
| 잔여 예산 계획 | OR-Tools 최적화, 보수 완료 대상 자동 제외, 접수 순·발생 건수 순·위험도 순과 비교 | `POST /budget/optimize` |
| 보고서 | 개별 위험 평가서, 예산 종합 보고서. 생성형 AI 설명 선택 가능, 실패 시 서식 보고서로 대체 | `/reports/*` |
| 신뢰 장치 | 값마다 출처(실측·추정·시연용) 표시, 모르는 값은 0이 아니라 `null`("확인 필요"), 분석 기준 시점·만료 | `data_meta` |

## 3. 내가 맡은 것 — BE1 백엔드 리드

**API 계약을 먼저 정하고 그 위에서 다섯 명이 병렬로 개발했다.** ([docs/api-contract.md](docs/api-contract.md))
- 모든 키는 항상 존재, 모르는 값은 `null`(0과 구분), 금액은 원 단위 정수, 좌표는 `lat`/`lon` 분리
- 예산 엔진 경계 조건(예산 0·음수·상한 초과, 비용 미상 대상, 필수 조치 비용 부족)과 **판정 기준을 테스트 명세로** 먼저 작성
- 대회 전에는 문서만 쓰고 코드는 쓰지 않았다(사전 구현 금지 규정)

**FastAPI 서버와 통합**
- Mock API를 먼저 제공해 프론트가 서버 완성 전에 개발할 수 있게 했다
- BE2 정제 데이터와 팀장의 AI 엔진(위험 평가·비용·최적화·보고서)을 어댑터로 연결
- 분석 결과 스냅샷과 데이터 버전 변경에 따른 만료, `analysis_id` 충돌 409, 보고서 멱등 처리

### 문제 해결 사례

#### CASE 01 · 위험 점수가 전부 0.5로 나오던 문제
> **상황** 엔진을 연결하자 모든 민원의 위험 점수가 0.5로 같게 나오고, 통합 테스트 29개가 실패했다.

- 엔진 점수가 **미처리 민원끼리 비교한 상대 점수**라는 점을 확인했다. 한 건씩 넣으면 비교 대상이 없어 모두 같은 값이 나온다.
- 어댑터를 한 건씩 계산하던 방식에서 **후보 전체를 한 번에 평가**하도록 바꾸고, 엔진 없는 환경용 stub을 분리했다.

**결과** 통합 테스트 29개 해결, 상대 우선순위가 정상으로 나온다.

#### CASE 02 · 모르는 값을 0으로 만들지 않기
> **상황** 비용을 모르는 보수 대상이 0원으로 계산돼, 예산 최적화가 "공짜"로 보고 먼저 고르고 있었다.

- 비용 미상 대상은 `feasible = null`로 두고, 화면에는 **"확인 필요"**로 표시한다.
- 별도 AI 검토로 null이 0으로 바뀌는 곳을 찾아 고치고 회귀 테스트를 붙였다.

**결과** 18곳 수정. 숫자마다 출처(실측 · 추정 · 시연용)가 붙는다.

#### CASE 03 · 엔진에 없는 값을 지어내지 않기
> **상황** 어댑터가 엔진에 없는 값을 기본값으로 채워 넣어, 그 값이 보고서까지 그대로 퍼지고 있었다.

- 어댑터의 기본값을 모두 지웠다.
- **엔진이 계산한 값만 쓰는지 검사하는 통합 테스트**를 추가했다.

**결과** 보고서의 숫자는 모두 엔진 계산값이다.

**테스트:** `pytest` — 엔진 없이 179개 통과, 엔진 연결 시 193개 통과 (공개본 기준, 2026-12-03 확인)

## 4. 실행

Python 3.12가 필요하다(엔진 모델이 scikit-learn 1.8.0으로 저장됨).

```bash
cd backend
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt -r ../engine/requirements.txt

# 엔진 + 정제본
CITYFLOW_DATA_DIR=../engine CITYFLOW_ENGINE_DATA_DIR=../engine \
CITYFLOW_COMPLAINTS_PATH=data/cleaned/potholes_2025.json \
  uvicorn app.main:app --reload --port 8000
# API 문서: http://localhost:8000/docs

# 테스트
CITYFLOW_DATA_DIR=../engine CITYFLOW_ENGINE_DATA_DIR=../engine pytest
```

프론트엔드(FE1): `cd frontend/cityflow-fe1 && npm install && VITE_API_BASE=http://localhost:8000 npm run dev`
지도는 카카오맵 JavaScript 키(`VITE_KAKAO_APP_KEY`)를 각자 발급해 넣는다.

## 5. 저장소 구성

```
├── backend/      FastAPI 서버(BE1) · 정제 데이터와 정제 스크립트(BE2) · 테스트
├── engine/       AI 엔진 3.1 — 위험 모델·비용·최적화·보고서(팀장)
├── frontend/     cityflow-fe1(React 대시보드, FE1) · fe2(정적 상세·분석 화면, FE2)
└── docs/         API 계약·판정 기준, 발표 대본, 발표 자료
```

## 6. 한계

- 위험 점수는 **사고 확률이 아니라** 미처리 민원끼리 비교한 재발 우선순위다
- 기록이 시민 민원인지 순찰·보수 작업 기록인지 구분할 수 없는 경우가 있다
- 단가·예산·감소율은 가정이며, 결과는 서버 메모리에 저장된다(재시작 시 사라짐)

## 출처·라이선스

[backend/NOTICES.md](backend/NOTICES.md), [engine/NOTICES.md](engine/NOTICES.md) 참고. 행정동 경계 vuski/admdongkor(CC BY 4.0), 도로 형상 © OpenStreetMap contributors(ODbL).
