import { useState, useEffect, useCallback } from 'react';
import Header from './components/Header';
import StatsBar from './components/StatsBar';
import Sidebar from './components/Sidebar';
import KakaoMap from './components/KakaoMap';
import PhotoPreview from './components/PhotoPreview';
import {
  fetchComplaintsList,
  fetchComplaintsGeoJSON,
  fetchDashboardSummary,
  fetchMapConfig,
} from './services/api';
import styles from './App.module.css';

const REFRESH_INTERVAL = 30_000;

export default function App() {
  const [mapComplaints, setMapComplaints] = useState([]);
  const [listResult, setListResult] = useState({ items: [], total: 0, page: 1, totalPages: 1 });
  const [stats, setStats] = useState({ total: 0, pending: 0, inProgress: 0, completed: 0, urgent: 0 });
  const [dataSource, setDataSource] = useState('MOCK');
  const [isSimulation, setIsSimulation] = useState(true);
  const [lastUpdated, setLastUpdated] = useState(null);
  const [selectedId, setSelectedId] = useState(null);
  const [detailComplaint, setDetailComplaint] = useState(null);
  const [loading, setLoading] = useState(true);
  const [fetchError, setFetchError] = useState(null);
  const [page, setPage] = useState(1);
  const [mapConfig, setMapConfig] = useState(null);

  useEffect(() => {
    fetchMapConfig()
      .then((cfg) => { if (cfg) setMapConfig(cfg); })
      .catch(() => {});
  }, []);

  const loadData = useCallback(async (currentPage = 1) => {
    try {
      const [geoResult, listRes, summaryRes] = await Promise.all([
        fetchComplaintsGeoJSON(),
        fetchComplaintsList(currentPage),
        fetchDashboardSummary(),
      ]);

      setMapComplaints(geoResult.items);
      setListResult(listRes);
      setStats(summaryRes);
      setDataSource(geoResult.dataSource);
      setIsSimulation(geoResult.isSimulation);
      setLastUpdated(geoResult.fetchedAt);
      setFetchError(null);
    } catch (err) {
      setFetchError(err.message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData(page);
    const timer = setInterval(() => loadData(page), REFRESH_INTERVAL);
    return () => clearInterval(timer);
  }, [loadData, page]);

  const coordMissingList = mapComplaints.filter((c) => c.coordMissing);

  const handleSelect = useCallback((complaint) => {
    setSelectedId(complaint.id);
    setDetailComplaint(complaint);
  }, []);

  const handleCloseDetail = useCallback(() => {
    setDetailComplaint(null);
  }, []);

  const handlePageChange = useCallback((newPage) => {
    setPage(newPage);
  }, []);

  if (loading) {
    return (
      <div className={styles.loadingScreen}>
        <div className={styles.spinner} />
        <p>데이터를 불러오는 중입니다…</p>
      </div>
    );
  }

  return (
    <div className={styles.app}>
      <Header dataSource={dataSource} isSimulation={isSimulation} lastUpdated={lastUpdated} />
      {fetchError && (
        <div className={styles.errorBanner}>
          API 오류: {fetchError}
          {lastUpdated && (
            <span>
              {' '}— 마지막 성공: {new Date(lastUpdated).toLocaleTimeString('ko-KR')}
            </span>
          )}
        </div>
      )}
      <StatsBar stats={stats} />
      <main className={styles.main}>
        <Sidebar
          complaints={listResult.items}
          selectedId={selectedId}
          onSelect={handleSelect}
          coordMissingList={coordMissingList}
          page={listResult.page}
          totalPages={listResult.totalPages}
          total={listResult.total}
          onPageChange={handlePageChange}
        />
        <KakaoMap
          complaints={mapComplaints}
          selectedId={selectedId}
          onSelectComplaint={handleSelect}
          mapConfig={mapConfig}
        />
      </main>
      <PhotoPreview complaint={detailComplaint} onClose={handleCloseDetail} />
    </div>
  );
}
