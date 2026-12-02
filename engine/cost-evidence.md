# Phase 2.0 비용·예산 원본 검증

| 공식 원본 | 확인값과 적용 범위 |
|---|---|
| 공단 2023년 도로포장 공사감독 실명제 | 7개 노선. 공개 예산액 28억 9,400만 원, 계획 보수면적 80,116㎡. 예산액/면적 36,123원/㎡. |
| 공단 2024년 도로포장 공사감독 실명제 | 9개 노선. 공개 예산액 26억 5,300만 원, 계획 보수면적 94,600㎡. 예산액/면적 28,044원/㎡. |
| 나라장터 매천로 등 포장 변경공고 | `R26BK01565794-001` 기초금액 1억 4,198만 2,000원. 공개 공내역서에 B-Type 절삭 후 덧씌우기 10,478㎡. 지급액과 계약 품목 단가는 미확인. |
| 국토교통부 표준시장단가·표준품셈 | 2026년 상반기 단가 자료와 2026년 품셈 원문. 품셈 873~879쪽 공종·작업량은 추정 근거. 카탈로그의 계산·가정 단가는 별도로 표시. |
| 대구시의회 2024년 결산검사 | 시 전체 실제 결산의 공적 자료. 포트홀 개별 정산이나 이번 사업에 사용 가능한 잔여 예산은 확인되지 않음. |

공단 표의 금액 열은 예산액이다. 기초금액, 계약금액, 기성·준공 지급액, 담당자가 확인한 집행 가능액은 서로 다른 값이다. 계획 재포장 면적은 개별 포트홀 보수 면적과 공종 규모가 다르다. 운영 계산은 확인된 보수면적과 담당자가 제공한 단가 및 사용 가능 예산을 받는다.

지방재정365의 연도별 파일과 일별 세출현황 카탈로그를 확인했다. 대구 도로 보수 세부사업 원본 행과 대상별 실제 지급액은 확보하지 못했다. [연도별 세부사업별 세출현황](https://www.data.go.kr/data/15138684/fileData.do) · [일별 세부사업별 세출현황](https://www.data.go.kr/data/15138857/openapi.do).

## 로컬 원본 원장

아래 원본은 `data-raw/phase-2.0-local/`에 보관했다. 검색 스니펫 기반의 예전 분류와 구분한다. SHA-256과 원본 URL은 `ml/data/cost_references.json`에 기록했다.

- [daegu-council-2024-settlement.pdf](https://council.daegu.go.kr/attach/bbs/notice/8e9bf6564167150e6bbaae81cf98299f.pdf)
- [daegu-2026-maecheon-bid.pdf](https://www.g2b.go.kr/pn/pnp/pnpe/UntyAtchFile/downloadFile.do?bidPbancNo=R26BK01325868&bidPbancOrd=000&fileSeq=1&fileType=&prcmBsneSeCd=07)
- [daegu-2026-maecheon-spec.pdf](https://www.g2b.go.kr/pn/pnp/pnpe/UntyAtchFile/downloadFile.do?bidPbancNo=R26BK01325868&bidPbancOrd=000&fileSeq=3&fileType=&prcmBsneSeCd=07)
- [codil-2026-standard-prices.pdf](https://www.codil.or.kr/filebank/files/202601/helpdesk/BBS_202601021024178292.pdf?atchFileId=FILE_000000000011034&fileSn=2)
- [codil-2026-standard-spec.pdf](https://www.codil.or.kr/filebank/files/202601/helpdesk/FILE_000000000011032_3.PDF?atchFileId=FILE_000000000011032&fileSn=3)
- [dpfc-2024-works.zip](https://www.dgsisul.or.kr/board/adinfo_board/download.php?board_name=adinfo1&idx=809)
- [dpfc-2023-works.zip](https://www.dgsisul.or.kr/board/adinfo_board/download.php?board_name=adinfo1&idx=158)
- [daegu-2026-maecheon-rebid.pdf](https://www.g2b.go.kr/pn/pnp/pnpe/UntyAtchFile/downloadFile.do?bidPbancNo=R26BK01565794&bidPbancOrd=001&fileSeq=1&fileType=&prcmBsneSeCd=07)
- [daegu-2026-maecheon-blank-design.xlsx](https://www.g2b.go.kr/pn/pnp/pnpe/UntyAtchFile/downloadFile.do?bidPbancNo=R26BK01565794&bidPbancOrd=001&fileSeq=2&fileType=&prcmBsneSeCd=07)

추가 검증에 필요한 자료는 대구 도로 보수 세부사업별 지출과 원가내역, 현장별 완료·검측·지급 자료다. 현재 얻은 자료로 포트홀 한 건의 실제 지급액을 계산하지 않았다.
