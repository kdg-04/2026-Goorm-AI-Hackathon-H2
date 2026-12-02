(function () {
  "use strict";

  const listEl = document.getElementById("complaint-list-items");
  const detailEl = document.getElementById("detail-panel");

  let selectedId = null;
  let previewData = null;

  function getRiskGradeLabel(grade) {
    var map = {
      critical: "긴급",
      high: "높음",
      medium: "보통",
      low: "낮음",
    };
    return grade ? map[grade] || "미확인" : "미확인";
  }

  function getRiskGradeClass(grade) {
    var valid = ["critical", "high", "medium", "low"];
    return valid.includes(grade) ? grade : "unknown";
  }

  function getStatusClass(status) {
    if (status === "처리 완료") return "resolved";
    if (status === "처리 중") return "in-progress";
    return "unresolved";
  }

  function getSeverityClass(severity) {
    if (severity === "심각") return "severe";
    if (severity === "보통") return "moderate";
    if (severity === "경미") return "minor";
    return "unknown";
  }

  function displayValue(val) {
    if (val === null || val === undefined) {
      return '<span class="null-value">미확인</span>';
    }
    return escapeHtml(String(val));
  }

  function escapeHtml(str) {
    var div = document.createElement("div");
    div.appendChild(document.createTextNode(str));
    return div.innerHTML;
  }

  // --- PhotoPreview (1단계) + 확장 (2단계) ---
  function showPreview(data) {
    previewData = data;
    closePreview();

    var gradeClass = getRiskGradeClass(data.riskGrade);
    var gradeLabel = getRiskGradeLabel(data.riskGrade);
    var scoreText = data.riskScore !== null ? data.riskScore : "?";

    var overlay = document.createElement("div");
    overlay.className = "photo-preview-overlay";
    overlay.id = "photo-preview-overlay";
    overlay.addEventListener("click", function (e) {
      if (e.target === overlay) closePreview();
    });

    overlay.innerHTML =
      '<div class="photo-preview-card">' +
        '<div class="photo-preview-image">' +
          '<button class="photo-preview-close" type="button" aria-label="닫기">&times;</button>' +
          '<span class="photo-preview-image-icon" aria-hidden="true">&#128247;</span>' +
          '현장 사진 없음' +
        '</div>' +
        '<div class="photo-preview-body">' +
          '<div class="photo-preview-title">' +
            '<span class="photo-preview-id">' + escapeHtml(data.id) + '</span>' +
            '<span class="photo-preview-risk risk-badge--' + gradeClass + '">' +
              scoreText + '점 &middot; ' + escapeHtml(gradeLabel) +
            '</span>' +
          '</div>' +
          '<div class="photo-preview-address">' + escapeHtml(data.location) + '</div>' +
          '<button class="photo-preview-action" id="preview-toggle" type="button">자세히 보기 &#9660;</button>' +
          '<div id="preview-detail-area"></div>' +
        '</div>' +
      '</div>';

    document.body.appendChild(overlay);

    var expanded = false;
    var toggleBtn = overlay.querySelector("#preview-toggle");
    var detailArea = overlay.querySelector("#preview-detail-area");

    toggleBtn.addEventListener("click", function () {
      expanded = !expanded;
      if (expanded) {
        toggleBtn.classList.add("photo-preview-action--active");
        toggleBtn.innerHTML = '접기 &#9650;';
        detailArea.innerHTML = renderExpandedDetail(data);
      } else {
        toggleBtn.classList.remove("photo-preview-action--active");
        toggleBtn.innerHTML = '자세히 보기 &#9660;';
        detailArea.innerHTML = '';
      }
    });

    overlay.querySelector(".photo-preview-close").addEventListener("click", closePreview);

    overlay.addEventListener("keydown", function (e) {
      if (e.key === "Escape") closePreview();
    });

    overlay.querySelector(".photo-preview-close").focus();
  }

  function renderExpandedDetail(data) {
    return (
      '<div class="preview-detail">' +
        renderComplaintsSection(data.complaints) +
        renderDamageSection(data.damage) +
        renderAccidentsSection(data.accidents) +
        renderCommentSection() +
      '</div>'
    );
  }

  function renderCommentSection() {
    return (
      '<div class="comment-section">' +
        '<div class="comment-section-title">' +
          '<span aria-hidden="true">&#128172;</span> 댓글' +
        '</div>' +
        '<div class="comment-empty">아직 댓글이 없습니다.</div>' +
        '<div class="comment-input-wrap">' +
          '<textarea class="comment-input" placeholder="의견을 입력하세요..." rows="1"></textarea>' +
          '<button class="comment-submit" type="button">등록</button>' +
        '</div>' +
      '</div>'
    );
  }

  function closePreview() {
    var existing = document.getElementById("photo-preview-overlay");
    if (existing) existing.remove();
    previewData = null;
  }

  // --- List ---
  function renderList() {
    listEl.innerHTML = "";
    MOCK_COMPLAINTS.forEach(function (item) {
      var gradeClass = getRiskGradeClass(item.riskGrade);
      var scoreText = item.riskScore !== null ? item.riskScore : "?";

      var el = document.createElement("div");
      el.className = "complaint-item";
      el.setAttribute("role", "option");
      el.setAttribute("tabindex", "0");
      el.setAttribute("aria-selected", "false");
      el.setAttribute("data-id", item.id);

      el.innerHTML =
        '<div class="risk-badge risk-badge--' + gradeClass + '">' +
          scoreText +
        "</div>" +
        '<div class="complaint-item-info">' +
          '<div class="complaint-item-id">' + escapeHtml(item.id) + "</div>" +
          '<div class="complaint-item-location">' + escapeHtml(item.location) + "</div>" +
          '<div class="complaint-item-meta">' +
            '<span class="meta-tag">민원 ' + item.complaints.total + "건</span>" +
            '<span class="meta-tag">' + escapeHtml(item.damage.type) + "</span>" +
          "</div>" +
        "</div>";

      el.addEventListener("click", function () {
        selectComplaint(item.id);
      });
      el.addEventListener("keydown", function (e) {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          selectComplaint(item.id);
        }
      });

      listEl.appendChild(el);
    });
  }

  function selectComplaint(id) {
    selectedId = id;

    var items = listEl.querySelectorAll(".complaint-item");
    items.forEach(function (el) {
      el.setAttribute("aria-selected", el.getAttribute("data-id") === id ? "true" : "false");
    });

    var data = MOCK_COMPLAINTS.find(function (c) { return c.id === id; });
    if (data) showPreview(data);
  }

  // --- Detail (2단계) ---
  function renderDetail(data) {
    var gradeClass = getRiskGradeClass(data.riskGrade);

    detailEl.innerHTML =
      renderDetailHeader(data, gradeClass) +
      '<div class="detail-sections">' +
        renderComplaintsSection(data.complaints) +
        renderDamageSection(data.damage) +
        renderAccidentsSection(data.accidents) +
      "</div>";
  }

  function renderDetailHeader(data, gradeClass) {
    var scoreDisplay = data.riskScore !== null ? data.riskScore : "?";
    var gradeLabel = getRiskGradeLabel(data.riskGrade);
    var analysisText = data.analysisDate
      ? "분석 기준일: " + escapeHtml(data.analysisDate)
      : '<span class="null-value">분석 미완료</span>';

    return (
      '<div class="detail-header">' +
        '<div class="detail-title-group">' +
          "<h2>" + escapeHtml(data.id) + "</h2>" +
          '<p class="detail-location">' + escapeHtml(data.location) + "</p>" +
          '<p class="detail-analysis-date">' + analysisText + "</p>" +
        "</div>" +
        '<div class="risk-score-card">' +
          '<div class="risk-score-display risk-badge--' + gradeClass + '">' +
            scoreDisplay +
          "</div>" +
          "<div>" +
            '<div class="risk-score-label">위험점수</div>' +
            '<div class="risk-score-grade risk-badge--' + gradeClass + '" style="border:none;background:none;">' +
              escapeHtml(gradeLabel) +
            "</div>" +
          "</div>" +
        "</div>" +
      "</div>"
    );
  }

  function renderComplaintsSection(complaints) {
    var rows = "";
    complaints.items.forEach(function (item) {
      var statusClass = getStatusClass(item.status);
      rows +=
        "<tr>" +
          "<td>" + escapeHtml(item.id) + "</td>" +
          "<td>" + escapeHtml(item.date) + "</td>" +
          "<td>" + escapeHtml(item.type) + "</td>" +
          '<td><span class="status-badge status-badge--' + statusClass + '">' +
            escapeHtml(item.status) +
          "</span></td>" +
        "</tr>";
    });

    return (
      '<section class="detail-section">' +
        '<div class="section-header">' +
          '<span class="section-header-icon" aria-hidden="true">&#128203;</span>' +
          "처리 민원 현황" +
        "</div>" +
        '<div class="section-body">' +
          '<div class="complaints-summary">' +
            '<div class="complaints-stat">' +
              '<div class="complaints-stat-value complaints-stat-value--total">' + complaints.total + "</div>" +
              '<div class="complaints-stat-label">전체 민원</div>' +
            "</div>" +
            '<div class="complaints-stat">' +
              '<div class="complaints-stat-value complaints-stat-value--resolved">' + complaints.resolved + "</div>" +
              '<div class="complaints-stat-label">처리 완료</div>' +
            "</div>" +
            '<div class="complaints-stat">' +
              '<div class="complaints-stat-value complaints-stat-value--unresolved">' + complaints.unresolved + "</div>" +
              '<div class="complaints-stat-label">미처리</div>' +
            "</div>" +
          "</div>" +
          '<table class="data-table">' +
            "<thead><tr>" +
              "<th>민원 ID</th><th>접수일</th><th>유형</th><th>상태</th>" +
            "</tr></thead>" +
            "<tbody>" + rows + "</tbody>" +
          "</table>" +
        "</div>" +
      "</section>"
    );
  }

  function renderDamageSection(damage) {
    var severityClass = getSeverityClass(damage.severity);
    var severityHtml = damage.severity
      ? '<span class="severity-badge severity-badge--' + severityClass + '">' + escapeHtml(damage.severity) + "</span>"
      : '<span class="null-value">미확인</span>';

    return (
      '<section class="detail-section">' +
        '<div class="section-header">' +
          '<span class="section-header-icon" aria-hidden="true">&#9888;&#65039;</span>' +
          "파손 상태" +
        "</div>" +
        '<div class="section-body">' +
          '<div class="damage-grid">' +
            '<div class="damage-field">' +
              '<div class="damage-field-label">파손 유형</div>' +
              '<div class="damage-field-value">' + displayValue(damage.type) + "</div>" +
            "</div>" +
            '<div class="damage-field">' +
              '<div class="damage-field-label">심각도</div>' +
              '<div class="damage-field-value">' + severityHtml + "</div>" +
            "</div>" +
            '<div class="damage-field">' +
              '<div class="damage-field-label">발견일</div>' +
              '<div class="damage-field-value">' + displayValue(damage.discoveredDate) + "</div>" +
            "</div>" +
            '<div class="damage-field">' +
              '<div class="damage-field-label">현재 상태</div>' +
              '<div class="damage-field-value">' + displayValue(damage.currentStatus) + "</div>" +
            "</div>" +
            '<div class="damage-field">' +
              '<div class="damage-field-label">규모</div>' +
              '<div class="damage-field-value">' + displayValue(damage.size) + "</div>" +
            "</div>" +
          "</div>" +
          '<div class="damage-description">' +
            '<div class="damage-description-label">상세 설명</div>' +
            '<div class="damage-description-text">' + displayValue(damage.description) + "</div>" +
          "</div>" +
        "</div>" +
      "</section>"
    );
  }

  function renderAccidentsSection(accidents) {
    var body = "";

    if (!accidents || accidents.length === 0) {
      body = '<div class="empty-state">기록된 주변 사고 이력이 없습니다.</div>';
    } else {
      accidents.forEach(function (acc) {
        var injuryClass = acc.injuries > 0 ? "has" : "none";
        var injuryText = acc.injuries > 0
          ? "부상자 " + acc.injuries + "명"
          : "인명 피해 없음";

        body +=
          '<div class="accident-card">' +
            '<div class="accident-card-header">' +
              '<span class="accident-date">' + escapeHtml(acc.date) + "</span>" +
              '<span class="accident-type">' + escapeHtml(acc.type) + "</span>" +
            "</div>" +
            '<div class="accident-description">' + escapeHtml(acc.description) + "</div>" +
            '<div class="accident-injuries accident-injuries--' + injuryClass + '">' +
              injuryText +
            "</div>" +
          "</div>";
      });
    }

    return (
      '<section class="detail-section">' +
        '<div class="section-header">' +
          '<span class="section-header-icon" aria-hidden="true">&#128680;</span>' +
          "주변 사고 이력" +
        "</div>" +
        '<div class="section-body">' +
          body +
          '<div class="accident-disclaimer">' +
            "&#8251; 주변 사고 이력은 참고 정보이며, 해당 파손의 직접적 원인이나 사고 발생 확률을 의미하지 않습니다." +
          "</div>" +
        "</div>" +
      "</section>"
    );
  }

  // --- Theme ---
  function initTheme() {
    var saved;
    try { saved = localStorage.getItem("cityflow-theme"); } catch (e) { /* ignore */ }
    if (saved === "dark" || saved === "light") {
      document.documentElement.setAttribute("data-theme", saved);
    }
    updateThemeButton();
  }

  function toggleTheme() {
    var current = document.documentElement.getAttribute("data-theme");
    var isDark = current === "dark" ||
      (!current && window.matchMedia("(prefers-color-scheme: dark)").matches);
    var next = isDark ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", next);
    try { localStorage.setItem("cityflow-theme", next); } catch (e) { /* ignore */ }
    updateThemeButton();
  }

  function updateThemeButton() {
    var btn = document.getElementById("theme-toggle");
    if (!btn) return;
    var current = document.documentElement.getAttribute("data-theme");
    var isDark = current === "dark" ||
      (!current && window.matchMedia("(prefers-color-scheme: dark)").matches);
    btn.textContent = isDark ? "☀️ 라이트 모드" : "🌙 다크 모드";
  }

  // --- Tabs ---
  function initTabs() {
    var tabs = document.querySelectorAll(".tab-btn");
    tabs.forEach(function (tab) {
      tab.addEventListener("click", function () {
        var target = tab.getAttribute("data-tab");
        tabs.forEach(function (t) {
          var isActive = t.getAttribute("data-tab") === target;
          t.style.borderBottom = isActive ? "2px solid var(--color-primary, #3b82f6)" : "none";
          t.style.fontWeight = isActive ? "600" : "400";
          t.style.color = isActive ? "" : "var(--color-text-secondary, #6b7280)";
        });
        ["complaints", "budget", "reports"].forEach(function (id) {
          var el = document.getElementById("tab-" + id);
          if (el) el.style.display = id === target ? "" : "none";
        });
      });
    });
  }

  // --- Budget ---
  function initBudget() {
    var btn = document.getElementById("budget-submit");
    if (!btn) return;
    btn.addEventListener("click", function () {
      var amount = parseInt(document.getElementById("budget-amount").value, 10) || 50000000;
      var repave = document.getElementById("budget-repave-cost").value;
      var repair = document.getElementById("budget-repair-cost").value;
      var opts = {};
      if (repave) opts.repaveCostPerM2Won = parseInt(repave, 10);
      if (repair) opts.perRepairCostWon = parseInt(repair, 10);

      var resultEl = document.getElementById("budget-result");
      resultEl.innerHTML = '<p style="color:var(--color-text-secondary, #6b7280);">최적화 실행 중...</p>';

      if (CityFlowAPI.isMock()) {
        resultEl.innerHTML = '<div class="empty-state">Mock 모드: 백엔드(VITE_API_BASE)를 연결하면 예산 최적화 결과가 표시됩니다.</div>';
        return;
      }

      CityFlowAPI.fetchBudgetOptimize(amount, opts)
        .then(function (res) {
          resultEl.innerHTML = '<pre style="background:var(--color-bg-secondary, #f9fafb);padding:var(--space-4, 16px);border-radius:var(--radius-sm, 4px);overflow:auto;max-height:400px;">' +
            escapeHtml(JSON.stringify(res.data, null, 2)) + '</pre>';
          updateDataBadge(res.dataSource);
        })
        .catch(function (err) {
          resultEl.innerHTML = '<div style="color:var(--color-error, #dc2626);">오류: ' + escapeHtml(err.message) + '</div>';
        });
    });
  }

  // --- Reports ---
  function initReports() {
    var evalBtn = document.getElementById("eval-submit");
    var compBtn = document.getElementById("comp-submit");
    var resultEl = document.getElementById("reports-result");

    if (evalBtn) {
      evalBtn.addEventListener("click", function () {
        var analysisId = document.getElementById("eval-analysis-id").value.trim();
        if (!analysisId) { resultEl.innerHTML = '<div style="color:var(--color-warning, #d97706);">analysis_id를 입력하세요.</div>'; return; }

        if (CityFlowAPI.isMock()) {
          resultEl.innerHTML = '<div class="empty-state">Mock 모드: 백엔드를 연결하면 평가서가 표시됩니다.</div>';
          return;
        }

        resultEl.innerHTML = '<p style="color:var(--color-text-secondary, #6b7280);">평가서 조회 중...</p>';
        CityFlowAPI.fetchEvaluation(analysisId)
          .then(function (res) {
            resultEl.innerHTML = '<pre style="background:var(--color-bg-secondary, #f9fafb);padding:var(--space-4, 16px);border-radius:var(--radius-sm, 4px);overflow:auto;max-height:400px;">' +
              escapeHtml(JSON.stringify(res.data, null, 2)) + '</pre>';
            updateDataBadge(res.dataSource);
          })
          .catch(function (err) {
            resultEl.innerHTML = '<div style="color:var(--color-error, #dc2626);">오류: ' + escapeHtml(err.message) + '</div>';
          });
      });
    }

    if (compBtn) {
      compBtn.addEventListener("click", function () {
        var planId = document.getElementById("comp-plan-id").value.trim();
        var analysisId = document.getElementById("comp-analysis-id").value.trim();
        if (!planId || !analysisId) { resultEl.innerHTML = '<div style="color:var(--color-warning, #d97706);">plan_id와 analysis_id를 모두 입력하세요.</div>'; return; }

        if (CityFlowAPI.isMock()) {
          resultEl.innerHTML = '<div class="empty-state">Mock 모드: 백엔드를 연결하면 종합 보고서가 생성됩니다.</div>';
          return;
        }

        resultEl.innerHTML = '<p style="color:var(--color-text-secondary, #6b7280);">종합 보고서 생성 중...</p>';
        CityFlowAPI.fetchComprehensiveReport(planId, analysisId)
          .then(function (res) {
            resultEl.innerHTML = '<pre style="background:var(--color-bg-secondary, #f9fafb);padding:var(--space-4, 16px);border-radius:var(--radius-sm, 4px);overflow:auto;max-height:400px;">' +
              escapeHtml(JSON.stringify(res.data, null, 2)) + '</pre>';
            updateDataBadge(res.dataSource);
          })
          .catch(function (err) {
            resultEl.innerHTML = '<div style="color:var(--color-error, #dc2626);">오류: ' + escapeHtml(err.message) + '</div>';
          });
      });
    }
  }

  function updateDataBadge(source) {
    var badge = document.getElementById("data-source-badge");
    if (!badge) return;
    badge.textContent = source === "ACTUAL" ? "실시간 연동" : "MOCK 데이터";
  }

  // --- Init ---
  function init() {
    initTheme();
    initTabs();
    initBudget();
    initReports();

    var btn = document.getElementById("theme-toggle");
    if (btn) btn.addEventListener("click", toggleTheme);

    renderList();

    detailEl.innerHTML =
      '<div class="detail-empty">' +
        '<div class="detail-empty-icon" aria-hidden="true">&#128270;</div>' +
        "<p>좌측 목록에서 민원을 선택하세요</p>" +
      "</div>";
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
