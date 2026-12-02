const MOCK_COMPLAINTS = [
  {
    id: "CMP-2026-001",
    location: "부산광역시 해운대구 우동 1234",
    riskScore: 87,
    riskGrade: "high",
    complaints: {
      total: 5,
      resolved: 2,
      unresolved: 3,
      items: [
        { id: "REQ-001", date: "2026-10-15", type: "도로 파손", status: "처리 완료" },
        { id: "REQ-002", date: "2026-10-20", type: "포트홀", status: "처리 중" },
        { id: "REQ-003", date: "2026-11-01", type: "포트홀", status: "미처리" },
        { id: "REQ-004", date: "2026-11-05", type: "노면 균열", status: "미처리" },
        { id: "REQ-005", date: "2026-11-10", type: "도로 파손", status: "처리 완료" }
      ]
    },
    damage: {
      type: "포트홀",
      severity: "심각",
      discoveredDate: "2026-10-10",
      currentStatus: "보수 대기",
      size: "폭 45cm × 깊이 12cm",
      description: "차도 2차선 중앙부에 발생한 대형 포트홀. 주변 노면 균열 동반."
    },
    accidents: [
      {
        date: "2026-09-28",
        type: "차량 파손",
        description: "승용차 타이어 및 휠 파손",
        injuries: 0
      },
      {
        date: "2026-10-05",
        type: "차량 파손",
        description: "택시 하부 손상",
        injuries: 0
      }
    ],
    dataSource: "MOCK",
    analysisDate: "2026-11-25"
  },
  {
    id: "CMP-2026-002",
    location: "부산광역시 수영구 광안동 567",
    riskScore: 62,
    riskGrade: "medium",
    complaints: {
      total: 3,
      resolved: 1,
      unresolved: 2,
      items: [
        { id: "REQ-010", date: "2026-10-25", type: "노면 균열", status: "처리 완료" },
        { id: "REQ-011", date: "2026-11-08", type: "노면 균열", status: "처리 중" },
        { id: "REQ-012", date: "2026-11-15", type: "도로 침하", status: "미처리" }
      ]
    },
    damage: {
      type: "노면 균열",
      severity: "보통",
      discoveredDate: "2026-10-20",
      currentStatus: "점검 중",
      size: "길이 약 3m × 폭 2cm",
      description: "도로 가장자리를 따라 종방향 균열 진행 중."
    },
    accidents: [
      {
        date: "2026-11-02",
        type: "이륜차 전도",
        description: "오토바이 운전자 균열 구간에서 미끄러짐",
        injuries: 1
      }
    ],
    dataSource: "MOCK",
    analysisDate: "2026-11-25"
  },
  {
    id: "CMP-2026-003",
    location: "부산광역시 부산진구 부전동 890",
    riskScore: 35,
    riskGrade: "low",
    complaints: {
      total: 1,
      resolved: 0,
      unresolved: 1,
      items: [
        { id: "REQ-020", date: "2026-11-18", type: "노면 마모", status: "미처리" }
      ]
    },
    damage: {
      type: "노면 마모",
      severity: "경미",
      discoveredDate: "2026-11-15",
      currentStatus: "접수 완료",
      size: "약 2m² 구간",
      description: "교차로 정지선 부근 노면 마모. 미끄럼 위험 경미."
    },
    accidents: [],
    dataSource: "MOCK",
    analysisDate: "2026-11-25"
  },
  {
    id: "CMP-2026-004",
    location: "부산광역시 남구 대연동 345",
    riskScore: 91,
    riskGrade: "critical",
    complaints: {
      total: 8,
      resolved: 3,
      unresolved: 5,
      items: [
        { id: "REQ-030", date: "2026-09-20", type: "포트홀", status: "처리 완료" },
        { id: "REQ-031", date: "2026-09-28", type: "도로 침하", status: "처리 완료" },
        { id: "REQ-032", date: "2026-10-05", type: "포트홀", status: "처리 완료" },
        { id: "REQ-033", date: "2026-10-15", type: "포트홀", status: "처리 중" },
        { id: "REQ-034", date: "2026-10-22", type: "도로 침하", status: "미처리" },
        { id: "REQ-035", date: "2026-11-01", type: "포트홀", status: "미처리" },
        { id: "REQ-036", date: "2026-11-10", type: "노면 균열", status: "미처리" },
        { id: "REQ-037", date: "2026-11-20", type: "도로 파손", status: "미처리" }
      ]
    },
    damage: {
      type: "도로 침하",
      severity: "심각",
      discoveredDate: "2026-09-15",
      currentStatus: "긴급 보수 필요",
      size: "폭 1.2m × 길이 2m × 깊이 8cm",
      description: "하수관 손상으로 추정되는 도로 침하. 반복 발생 구간으로 근본 원인 조사 필요."
    },
    accidents: [
      {
        date: "2026-10-01",
        type: "차량 파손",
        description: "버스 하부 충격으로 운행 중단",
        injuries: 0
      },
      {
        date: "2026-10-18",
        type: "보행자 낙상",
        description: "보행자 침하 구간에서 넘어짐",
        injuries: 1
      },
      {
        date: "2026-11-05",
        type: "차량 사고",
        description: "승용차 급정거로 후방 추돌",
        injuries: 2
      }
    ],
    dataSource: "MOCK",
    analysisDate: "2026-11-25"
  },
  {
    id: "CMP-2026-005",
    location: "부산광역시 동래구 명륜동 112",
    riskScore: null,
    riskGrade: null,
    complaints: {
      total: 2,
      resolved: 0,
      unresolved: 2,
      items: [
        { id: "REQ-040", date: "2026-11-22", type: "포트홀", status: "미처리" },
        { id: "REQ-041", date: "2026-11-25", type: "포트홀", status: "미처리" }
      ]
    },
    damage: {
      type: "포트홀",
      severity: null,
      discoveredDate: "2026-11-20",
      currentStatus: "현장 확인 전",
      size: null,
      description: null
    },
    accidents: [],
    dataSource: "MOCK",
    analysisDate: null
  }
];
