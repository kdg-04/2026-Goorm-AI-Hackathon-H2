import { Activity } from 'lucide-react';
import styles from './Header.module.css';

export default function Header({ dataSource, isSimulation, lastUpdated }) {
  const isActual = dataSource === 'ACTUAL' && !isSimulation;
  const sourceLabel = isActual ? '실시간 연동' : '시뮬레이션(MOCK)';
  const sourceClass = isActual ? styles.actual : styles.mock;

  return (
    <header className={styles.header}>
      <div className={styles.left}>
        <Activity size={22} className={styles.icon} />
        <h1 className={styles.title}>CityFlow AI</h1>
        <span className={styles.subtitle}>민원 통합 관제</span>
      </div>
      <div className={styles.right}>
        <span className={`${styles.badge} ${sourceClass}`}>{sourceLabel}</span>
        {lastUpdated && (
          <span className={styles.timestamp}>
            갱신 {new Date(lastUpdated).toLocaleTimeString('ko-KR')}
          </span>
        )}
      </div>
    </header>
  );
}
