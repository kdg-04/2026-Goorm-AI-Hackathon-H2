# BE2 데이터 디렉토리

이 디렉토리는 BE2가 수집·정제한 데이터, 출처 원장, Mock 데이터를 관리한다.

## 구조 (계획)

```
data/
├── README.md
├── sources/          # 출처 원장·조사표
├── raw/              # 원본 데이터 (Git 미포함, .gitignore 대상)
├── cleaned/          # 정제 완료 데이터
├── mock/             # 공통 Mock 데이터
└── scripts/          # 정제·검증 스크립트
```

## 주의사항

- `raw/` 디렉토리의 원본 파일은 이용 조건·개인정보·용량 확인 전 Git에 올리지 않는다.
- 실제(ACTUAL) / 추정(ESTIMATED) / 시연용(MOCK) / 미확인(UNKNOWN)을 구분한다.
