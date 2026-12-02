import { useState } from 'react';
import { Search, MapPin, ExternalLink, ChevronDown, AlertCircle, ChevronLeft, ChevronRight } from 'lucide-react';
import styles from './Sidebar.module.css';

const STATUS_FILTERS = ['전체', '미처리', '처리 중', '완료'];
const SORT_OPTIONS = [
  { value: 'riskDesc', label: '위험도 높은순' },
  { value: 'riskAsc', label: '위험도 낮은순' },
  { value: 'dateDesc', label: '최신 접수순' },
  { value: 'dateAsc', label: '오래된 접수순' },
];

function riskBadgeClass(level) {
  if (!level) return styles.risk_unknown;
  return styles[`risk_${level}`] || styles.risk_unknown;
}

function formatDate(iso) {
  return new Date(iso).toLocaleDateString('ko-KR', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  });
}

function sortComplaints(list, sortKey) {
  const sorted = [...list];
  switch (sortKey) {
    case 'riskDesc': return sorted.sort((a, b) => b.riskScore - a.riskScore);
    case 'riskAsc': return sorted.sort((a, b) => a.riskScore - b.riskScore);
    case 'dateDesc': return sorted.sort((a, b) => new Date(b.receivedAt) - new Date(a.receivedAt));
    case 'dateAsc': return sorted.sort((a, b) => new Date(a.receivedAt) - new Date(b.receivedAt));
    default: return sorted;
  }
}

export default function Sidebar({
  complaints,
  selectedId,
  onSelect,
  coordMissingList,
  page = 1,
  totalPages = 1,
  total = 0,
  onPageChange,
}) {
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('전체');
  const [sortKey, setSortKey] = useState('riskDesc');
  const [showMissing, setShowMissing] = useState(false);

  let filtered = complaints;
  if (statusFilter !== '전체') {
    filtered = filtered.filter((c) => c.status === statusFilter);
  }
  if (search.trim()) {
    const q = search.trim().toLowerCase();
    filtered = filtered.filter(
      (c) =>
        (c.id || '').toLowerCase().includes(q) ||
        (c.address || '').toLowerCase().includes(q) ||
        (c.type || '').toLowerCase().includes(q)
    );
  }
  filtered = sortComplaints(filtered, sortKey);

  return (
    <aside className={styles.sidebar}>
      <div className={styles.searchRow}>
        <div className={styles.searchBox}>
          <Search size={16} className={styles.searchIcon} />
          <input
            type="text"
            className={styles.searchInput}
            placeholder="ID, 주소, 유형 검색"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
      </div>

      <div className={styles.filters}>
        <div className={styles.statusFilters}>
          {STATUS_FILTERS.map((s) => (
            <button
              key={s}
              className={`${styles.filterBtn} ${statusFilter === s ? styles.filterActive : ''}`}
              onClick={() => setStatusFilter(s)}
            >
              {s}
            </button>
          ))}
        </div>
        <div className={styles.sortRow}>
          <label htmlFor="sort-select" className={styles.sortLabel}>정렬</label>
          <select
            id="sort-select"
            className={styles.sortSelect}
            value={sortKey}
            onChange={(e) => setSortKey(e.target.value)}
          >
            {SORT_OPTIONS.map((o) => (
              <option key={o.value} value={o.value}>{o.label}</option>
            ))}
          </select>
          <ChevronDown size={14} className={styles.sortChevron} />
        </div>
      </div>

      <div className={styles.listInfo}>
        <span className={styles.listCount}>{filtered.length}건</span>
        {coordMissingList.length > 0 && (
          <button
            className={styles.missingToggle}
            onClick={() => setShowMissing(!showMissing)}
          >
            <AlertCircle size={14} />
            좌표 누락 {coordMissingList.length}건
          </button>
        )}
      </div>

      {showMissing && coordMissingList.length > 0 && (
        <div className={styles.missingPanel}>
          <p className={styles.missingTitle}>좌표 미확인 민원</p>
          {coordMissingList.map((c) => (
            <div key={c.id} className={styles.missingItem}>
              <span>{c.id}</span>
              <span className={styles.missingReason}>{c.coordMissingReason}</span>
            </div>
          ))}
        </div>
      )}

      <ul className={styles.list}>
        {filtered.map((c) => (
          <li
            key={c.id}
            className={`${styles.item} ${selectedId === c.id ? styles.itemActive : ''}`}
            onClick={() => onSelect(c)}
          >
            <div className={styles.itemTop}>
              <span className={styles.itemId}>{c.id}</span>
              <span className={`${styles.riskBadge} ${riskBadgeClass(c.riskLevel)}`}>
                {c.riskLevel ? `${c.riskScore}점` : '등급 미확인'}
              </span>
            </div>
            <div className={styles.itemMid}>
              <span className={styles.itemType}>{c.type || '정보 없음'}</span>
              <span className={styles.itemStatus}>{c.status}</span>
            </div>
            <div className={styles.itemBot}>
              <span className={styles.itemAddr}>
                <MapPin size={12} /> {c.district || '정보 없음'}
              </span>
              <span className={styles.itemDate}>{c.receivedAt ? formatDate(c.receivedAt) : '정보 없음'}</span>
            </div>
            <a
              className={styles.detailLink}
              href={`/detail?id=${c.id}`}
              onClick={(e) => e.stopPropagation()}
            >
              <ExternalLink size={12} /> 상세 평가
            </a>
          </li>
        ))}
        {filtered.length === 0 && (
          <li className={styles.empty}>검색 결과가 없습니다.</li>
        )}
      </ul>

      {totalPages > 1 && (
        <div className={styles.pagination}>
          <button
            className={styles.pageBtn}
            disabled={page <= 1}
            onClick={() => onPageChange(page - 1)}
          >
            <ChevronLeft size={14} /> 이전
          </button>
          <span className={styles.pageInfo}>
            {page} / {totalPages} ({total}건)
          </span>
          <button
            className={styles.pageBtn}
            disabled={page >= totalPages}
            onClick={() => onPageChange(page + 1)}
          >
            다음 <ChevronRight size={14} />
          </button>
        </div>
      )}
    </aside>
  );
}
