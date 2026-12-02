import {
  FileText,
  Clock,
  Loader,
  CheckCircle,
  AlertTriangle,
} from 'lucide-react';
import styles from './StatsBar.module.css';

const CARDS = [
  { key: 'total', label: '전체 민원', icon: FileText, variant: 'default' },
  { key: 'pending', label: '미처리', icon: Clock, variant: 'warning' },
  { key: 'inProgress', label: '처리 중', icon: Loader, variant: 'info' },
  { key: 'completed', label: '완료', icon: CheckCircle, variant: 'success' },
  { key: 'urgent', label: '긴급 위험', icon: AlertTriangle, variant: 'error' },
];

export default function StatsBar({ stats }) {
  return (
    <div className={styles.bar}>
      {CARDS.map(({ key, label, icon: Icon, variant }) => (
        <div key={key} className={`${styles.card} ${styles[variant]}`}>
          <div className={styles.cardHeader}>
            <Icon size={16} />
            <span className={styles.label}>{label}</span>
          </div>
          <span className={styles.value}>{stats[key] ?? '—'}</span>
        </div>
      ))}
    </div>
  );
}
