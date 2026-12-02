import { X } from 'lucide-react';
import styles from './DetailOverlay.module.css';

const RISK_COLORS = {
  critical: 'var(--color-risk-critical)',
  high: 'var(--color-risk-high)',
  medium: 'var(--color-risk-medium)',
  low: 'var(--color-risk-low)',
  unknown: 'var(--color-risk-unknown)',
};

const RISK_LABELS = {
  critical: '긴급',
  high: '높음',
  medium: '보통',
  low: '낮음',
  unknown: '미분류',
};

function statusClass(status) {
  if (status === '완료' || status === '처리 완료') return styles.statusResolved;
  if (status === '처리 중') return styles.statusProgress;
  if (status === '긴급') return styles.statusUrgent;
  return styles.statusPending;
}

function severityClass(severity) {
  if (severity === '매우 심각' || severity === '심각') return styles.severityHigh;
  if (severity === '보통') return styles.severityMid;
  if (severity === '경미') return styles.severityLow;
  return '';
}

function NullValue() {
  return <span className={styles.nullValue}>미확인</span>;
}

function displayVal(val) {
  return val != null ? val : <NullValue />;
}

export default function DetailOverlay({ complaint, onClose }) {
  if (!complaint) return null;

  const { damageDetail: dmg, accidents, complaintItems } = complaint;
  const riskColor = RISK_COLORS[complaint.riskLevel] || RISK_COLORS.unknown;
  const riskLabel = RISK_LABELS[complaint.riskLevel] || '미분류';

  return (
    <div className={styles.overlay} onClick={onClose}>
      <div className={styles.panel} onClick={(e) => e.stopPropagation()}>
        <div className={styles.panelHeader}>
          <div className={styles.headerLeft}>
            <span className={styles.headerId}>{complaint.id}</span>
            <span className={styles.headerAddr}>{complaint.address}</span>
          </div>
          <div className={styles.headerRight}>
            <div
              className={styles.riskBadge}
              style={{ borderColor: riskColor, color: riskColor }}
            >
              <span className={styles.riskScore}>
                {complaint.riskScore ?? '?'}
              </span>
              <span className={styles.riskLabel}>{riskLabel}</span>
            </div>
            <button
              className={styles.closeBtn}
              onClick={onClose}
              aria-label="닫기"
              type="button"
            >
              <X size={18} />
            </button>
          </div>
        </div>

        <div className={styles.panelBody}>
          {/* 민원 접수 목록 */}
          <section className={styles.section}>
            <h3 className={styles.sectionTitle}>
              민원 접수 현황
              <span className={styles.sectionCount}>
                {complaintItems?.length ?? 0}건
              </span>
            </h3>
            {complaintItems && complaintItems.length > 0 ? (
              <div className={styles.tableWrap}>
                <table className={styles.table}>
                  <thead>
                    <tr>
                      <th>민원 ID</th>
                      <th>접수일</th>
                      <th>유형</th>
                      <th>상태</th>
                    </tr>
                  </thead>
                  <tbody>
                    {complaintItems.map((item, idx) => (
                      <tr key={idx}>
                        <td className={styles.cellId}>{item.id}</td>
                        <td>{item.date}</td>
                        <td>{item.type}</td>
                        <td>
                          <span className={`${styles.statusBadge} ${statusClass(item.status)}`}>
                            {item.status}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <p className={styles.empty}>접수된 민원이 없습니다.</p>
            )}
          </section>

          {/* 파손 상태 상세 */}
          <section className={styles.section}>
            <h3 className={styles.sectionTitle}>파손 상태</h3>
            {dmg ? (
              <>
                <div className={styles.fieldGrid}>
                  <div className={styles.field}>
                    <span className={styles.fieldLabel}>파손 유형</span>
                    <span className={styles.fieldValue}>{displayVal(dmg.type)}</span>
                  </div>
                  <div className={styles.field}>
                    <span className={styles.fieldLabel}>심각도</span>
                    <span className={`${styles.fieldValue} ${severityClass(dmg.severity)}`}>
                      {displayVal(dmg.severity)}
                    </span>
                  </div>
                  <div className={styles.field}>
                    <span className={styles.fieldLabel}>규모</span>
                    <span className={styles.fieldValue}>{displayVal(dmg.size)}</span>
                  </div>
                  <div className={styles.field}>
                    <span className={styles.fieldLabel}>발견일</span>
                    <span className={styles.fieldValue}>{displayVal(dmg.discoveredDate)}</span>
                  </div>
                  <div className={styles.field}>
                    <span className={styles.fieldLabel}>현재 상태</span>
                    <span className={styles.fieldValue}>{displayVal(dmg.currentStatus)}</span>
                  </div>
                </div>
                {dmg.description && (
                  <div className={styles.descriptionBox}>
                    <span className={styles.fieldLabel}>상세 설명</span>
                    <p className={styles.descriptionText}>{dmg.description}</p>
                  </div>
                )}
              </>
            ) : (
              <p className={styles.empty}>파손 정보가 없습니다.</p>
            )}
          </section>

          {/* 사고 이력 상세 */}
          <section className={styles.section}>
            <h3 className={styles.sectionTitle}>
              주변 사고 이력
              <span className={styles.sectionCount}>
                {accidents?.length ?? 0}건
              </span>
            </h3>
            {accidents && accidents.length > 0 ? (
              <div className={styles.accidentList}>
                {accidents.map((acc, idx) => (
                  <div key={idx} className={styles.accidentCard}>
                    <div className={styles.accidentHeader}>
                      <span className={styles.accidentDate}>{acc.date}</span>
                      <span className={styles.accidentType}>{acc.type}</span>
                    </div>
                    <p className={styles.accidentDesc}>{acc.description}</p>
                    <span
                      className={
                        acc.injuries > 0
                          ? styles.injuryHas
                          : styles.injuryNone
                      }
                    >
                      {acc.injuries > 0
                        ? `부상자 ${acc.injuries}명`
                        : '인명 피해 없음'}
                    </span>
                  </div>
                ))}
              </div>
            ) : (
              <p className={styles.empty}>기록된 주변 사고 이력이 없습니다.</p>
            )}
            <div className={styles.disclaimer}>
              ※ 주변 사고 이력은 참고 정보이며, 해당 파손의 직접적 원인이나 사고
              발생 확률을 의미하지 않습니다.
            </div>
          </section>
        </div>

        <div className={styles.panelFooter}>
          <span className={styles.footerSource}>
            데이터 출처: {complaint.dataSource ?? 'UNKNOWN'}
          </span>
        </div>
      </div>
    </div>
  );
}
