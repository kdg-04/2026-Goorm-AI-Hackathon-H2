const API_BASE = import.meta.env.VITE_API_BASE || '';

const STATUS_MAP = {
  PENDING: '미처리',
  IN_PROGRESS: '처리 중',
  COMPLETED: '완료',
};

const STATUS_REVERSE = {
  '미처리': 'PENDING',
  '처리 중': 'IN_PROGRESS',
  '완료': 'COMPLETED',
};

function normalizeComplaint(raw) {
  const loc = raw.location || {};
  const lat = raw.lat ?? loc.lat ?? null;
  const lng = raw.lng ?? loc.lng ?? null;
  const riskScore = raw.risk_score ?? raw.riskScore ?? 0;
  const beRiskLevel = raw.risk_level || raw.riskLevel || '';

  return {
    id: raw.complaint_id || raw.id,
    status: STATUS_MAP[raw.status] || raw.status,
    riskScore,
    riskLevel: beRiskLevel ? beRiskLevel.toLowerCase() : null,
    type: raw.damage_type || raw.type || null,
    receivedAt: raw.received_at || raw.receivedAt || null,
    address: raw.address || null,
    district: raw.district || null,
    lat,
    lng,
    coordMissing: lat == null || lng == null,
    coordMissingReason: raw.coord_missing_reason || raw.coordMissingReason || (lat == null ? '좌표 정보 없음' : null),
    damageState: raw.damage_state || raw.damageState || null,
    accidentCount: raw.accident_count ?? raw.accidentCount ?? null,
    relatedComplaints: raw.related_complaints ?? raw.relatedComplaints ?? 0,
  };
}

function parseDataSource(dataMeta) {
  if (!dataMeta) return 'UNKNOWN';
  if (dataMeta.is_simulation) return 'SIMULATION';
  if (dataMeta.data_source === 'ACTUAL' || dataMeta.data_source === 'actual') return 'ACTUAL';
  return dataMeta.data_source || 'UNKNOWN';
}

export async function fetchComplaintsList(page = 1, pageSize = 20) {
  const res = await fetch(`${API_BASE}/api/v1/complaints?page=${page}&size=${pageSize}`);
  if (!res.ok) throw new Error(`API 오류: ${res.status}`);
  const data = await res.json();
  const dataMeta = data.data_meta || {};
  const meta = data.meta || {};
  const rawItems = data.items || data.data || data;
  return {
    dataSource: parseDataSource(dataMeta),
    isSimulation: dataMeta.is_simulation ?? false,
    fetchedAt: new Date().toISOString(),
    items: (Array.isArray(rawItems) ? rawItems : []).map(normalizeComplaint),
    total: meta.total ?? data.total ?? rawItems.length,
    page: meta.page ?? data.page ?? page,
    pageSize: meta.size ?? data.size ?? pageSize,
    totalPages: meta.pages ?? data.total_pages ?? 1,
  };
}

export async function fetchComplaintsGeoJSON() {
  const res = await fetch(`${API_BASE}/api/v1/complaints?format=geojson`);
  if (!res.ok) throw new Error(`API 오류: ${res.status}`);
  const data = await res.json();
  const dataMeta = data.data_meta || {};

  let items = [];
  if (data.type === 'FeatureCollection' && data.features) {
    items = data.features.map((f) => {
      const props = f.properties || {};
      const coords = f.geometry?.coordinates || [null, null];
      return normalizeComplaint({
        ...props,
        lng: coords[0],
        lat: coords[1],
      });
    });
  } else {
    const rawItems = data.items || data.data || data;
    items = (Array.isArray(rawItems) ? rawItems : []).map(normalizeComplaint);
  }

  return {
    dataSource: parseDataSource(dataMeta),
    isSimulation: dataMeta.is_simulation ?? false,
    fetchedAt: new Date().toISOString(),
    items,
  };
}

export async function fetchDashboardSummary() {
  const res = await fetch(`${API_BASE}/api/v1/dashboard/summary`);
  if (!res.ok) throw new Error(`통계 API 오류: ${res.status}`);
  const data = await res.json();
  const dataMeta = data.data_meta || {};
  const stats = data.data || data;
  return {
    dataSource: parseDataSource(dataMeta),
    isSimulation: dataMeta.is_simulation ?? false,
    total: stats.total ?? 0,
    pending: stats.pending ?? stats.PENDING ?? 0,
    inProgress: stats.in_progress ?? stats.IN_PROGRESS ?? 0,
    completed: stats.completed ?? stats.COMPLETED ?? 0,
    urgent: stats.urgent_review ?? stats.urgent ?? 0,
  };
}

export async function fetchBudgetOptimize(budget = 50000000, options = {}) {
  const body = { budget };
  if (options.repaveCostPerM2Won != null) body.repave_cost_per_m2_won = options.repaveCostPerM2Won;
  if (options.perRepairCostWon != null) body.per_repair_cost_won = options.perRepairCostWon;
  const res = await fetch(`${API_BASE}/api/v1/budget/optimize`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error(`예산 API 오류: ${res.status}`);
  const data = await res.json();
  return { dataSource: parseDataSource(data.data_meta), data: data.data || data };
}

export async function fetchEvaluation(analysisId) {
  const res = await fetch(`${API_BASE}/api/v1/reports/${analysisId}/evaluation`);
  if (!res.ok) throw new Error(`평가서 API 오류: ${res.status}`);
  const data = await res.json();
  return { dataSource: parseDataSource(data.data_meta), data: data.data || data };
}

export async function fetchComprehensiveReport(planId, analysisId) {
  const res = await fetch(`${API_BASE}/api/v1/reports/comprehensive`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ plan_id: planId, analysis_id: analysisId }),
  });
  if (!res.ok) throw new Error(`종합 보고서 API 오류: ${res.status}`);
  const data = await res.json();
  return { dataSource: parseDataSource(data.data_meta), data: data.data || data };
}

export async function fetchReport(reportId) {
  const res = await fetch(`${API_BASE}/api/v1/reports/${reportId}`);
  if (!res.ok) throw new Error(`보고서 API 오류: ${res.status}`);
  const data = await res.json();
  return { dataSource: parseDataSource(data.data_meta), data: data.data || data };
}

export async function fetchReportsList() {
  const res = await fetch(`${API_BASE}/api/v1/reports`);
  if (!res.ok) throw new Error(`보고서 목록 API 오류: ${res.status}`);
  const data = await res.json();
  return { dataSource: parseDataSource(data.data_meta), items: data.items || data.data || [] };
}

export async function fetchMapConfig() {
  const res = await fetch(`${API_BASE}/api/v1/map/config`);
  if (!res.ok) throw new Error(`맵 설정 API 오류: ${res.status}`);
  return res.json();
}

export { STATUS_MAP, STATUS_REVERSE };
