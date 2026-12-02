var CityFlowAPI = (function () {
  "use strict";

  var API_BASE = "";
  try {
    var el = document.querySelector('meta[name="api-base"]');
    if (el) API_BASE = el.getAttribute("content") || "";
  } catch (e) { /* ignore */ }

  function isMock() {
    return !API_BASE;
  }

  function parseDataSource(dataMeta) {
    if (!dataMeta) return "MOCK";
    if (dataMeta.is_simulation) return "MOCK";
    if (dataMeta.data_source === "ACTUAL" || dataMeta.data_source === "actual") return "ACTUAL";
    return dataMeta.data_source || "MOCK";
  }

  function fetchBudgetOptimize(budget, options) {
    if (isMock()) {
      return Promise.resolve({ dataSource: "MOCK", data: null });
    }
    var body = { budget: budget || 50000000 };
    if (options && options.repaveCostPerM2Won != null) body.repave_cost_per_m2_won = options.repaveCostPerM2Won;
    if (options && options.perRepairCostWon != null) body.per_repair_cost_won = options.perRepairCostWon;
    return fetch(API_BASE + "/api/v1/budget/optimize", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }).then(function (res) {
      if (!res.ok) throw new Error("예산 API 오류: " + res.status);
      return res.json();
    }).then(function (data) {
      return { dataSource: parseDataSource(data.data_meta), data: data.data || data };
    });
  }

  function fetchEvaluation(analysisId) {
    if (isMock()) {
      return Promise.resolve({ dataSource: "MOCK", data: null });
    }
    return fetch(API_BASE + "/api/v1/reports/" + analysisId + "/evaluation")
      .then(function (res) {
        if (!res.ok) throw new Error("평가서 API 오류: " + res.status);
        return res.json();
      }).then(function (data) {
        return { dataSource: parseDataSource(data.data_meta), data: data.data || data };
      });
  }

  function fetchComprehensiveReport(planId, analysisId) {
    if (isMock()) {
      return Promise.resolve({ dataSource: "MOCK", data: null });
    }
    return fetch(API_BASE + "/api/v1/reports/comprehensive", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ plan_id: planId, analysis_id: analysisId }),
    }).then(function (res) {
      if (!res.ok) throw new Error("종합 보고서 API 오류: " + res.status);
      return res.json();
    }).then(function (data) {
      return { dataSource: parseDataSource(data.data_meta), data: data.data || data };
    });
  }

  function fetchReport(reportId) {
    if (isMock()) {
      return Promise.resolve({ dataSource: "MOCK", data: null });
    }
    return fetch(API_BASE + "/api/v1/reports/" + reportId)
      .then(function (res) {
        if (!res.ok) throw new Error("보고서 API 오류: " + res.status);
        return res.json();
      }).then(function (data) {
        return { dataSource: parseDataSource(data.data_meta), data: data.data || data };
      });
  }

  function fetchReportsList() {
    if (isMock()) {
      return Promise.resolve({ dataSource: "MOCK", items: [] });
    }
    return fetch(API_BASE + "/api/v1/reports")
      .then(function (res) {
        if (!res.ok) throw new Error("보고서 목록 API 오류: " + res.status);
        return res.json();
      }).then(function (data) {
        return { dataSource: parseDataSource(data.data_meta), items: data.items || data.data || [] };
      });
  }

  return {
    isMock: isMock,
    fetchBudgetOptimize: fetchBudgetOptimize,
    fetchEvaluation: fetchEvaluation,
    fetchComprehensiveReport: fetchComprehensiveReport,
    fetchReport: fetchReport,
    fetchReportsList: fetchReportsList,
  };
})();
