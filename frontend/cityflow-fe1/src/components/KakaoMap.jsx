import { useEffect, useRef, useState } from 'react';
import { getLine, getCached, fetchBatchRoadGeometry } from '../services/roadGeometry';
import styles from './KakaoMap.module.css';

const RISK_COLORS = {
  critical: '#dc2626',
  high: '#ea580c',
  medium: '#d97706',
  low: '#16a34a',
};
const RISK_DEFAULT = '#9ca3af';

const RISK_LABELS = {
  critical: '긴급',
  high: '높음',
  medium: '보통',
  low: '낮음',
  null: '등급 미확인',
};

const RISK_ORDER = { critical: 4, high: 3, medium: 2, low: 1 };
const CLUSTER_PX = 60;
const CLUSTER_MIN_ZOOM = 5;

function rc(level) { return RISK_COLORS[level] || RISK_DEFAULT; }

function strokeW(zoom) {
  if (zoom <= 2) return 10;
  if (zoom <= 4) return 7;
  if (zoom <= 6) return 5;
  return 3;
}

function bestRisk(group) {
  let best = null, bs = -1;
  group.forEach((c) => {
    const s = RISK_ORDER[c.riskLevel] || 0;
    if (s > bs) { bs = s; best = c.riskLevel; }
  });
  return best;
}

function inBounds(c, bounds) {
  const s = bounds.getSouthWest();
  const n = bounds.getNorthEast();
  return c.lat >= s.getLat() && c.lat <= n.getLat() &&
         c.lng >= s.getLng() && c.lng <= n.getLng();
}

function clusterItems(map, kakao, items) {
  const proj = map.getProjection();
  const used = new Set();
  const clusters = [];
  items.forEach((c, i) => {
    if (used.has(i)) return;
    const px = proj.pointFromCoords(new kakao.maps.LatLng(c.lat, c.lng));
    const group = [c];
    used.add(i);
    items.forEach((o, j) => {
      if (used.has(j)) return;
      const op = proj.pointFromCoords(new kakao.maps.LatLng(o.lat, o.lng));
      if (Math.hypot(px.x - op.x, px.y - op.y) < CLUSTER_PX) {
        group.push(o); used.add(j);
      }
    });
    clusters.push(group);
  });
  return clusters;
}

function panelHtml(group) {
  const title = group.length === 1 ? group[0].id : `민원 ${group.length}건`;
  const list = group.map((c) => `
    <div class="${styles.panelListItem}">
      <span class="${styles.panelDot}" style="background:${rc(c.riskLevel)}"></span>
      <span class="${styles.panelItemId}">${c.id}</span>
      <span class="${styles.panelItemType}">${c.type || '정보 없음'}</span>
    </div>`).join('');
  const f = group[0];
  const detail = `
    <div class="${styles.panelDetailRow}"><span class="${styles.panelLabel}">위험 점수</span><span class="${styles.panelValue}" style="color:${rc(f.riskLevel)}">${f.riskScore ?? '—'}${f.riskScore != null ? '점' : ''}</span></div>
    <div class="${styles.panelDetailRow}"><span class="${styles.panelLabel}">등급</span><span class="${styles.panelValue}">${f.riskLevel ? (RISK_LABELS[f.riskLevel] || f.riskLevel) : '등급 미확인'}</span></div>
    <div class="${styles.panelDetailRow}"><span class="${styles.panelLabel}">파손 상태</span><span class="${styles.panelValue}">${f.damageState ?? '정보 없음'}</span></div>
    <div class="${styles.panelDetailRow}"><span class="${styles.panelLabel}">사고 이력</span><span class="${styles.panelValue}">${f.accidentCount != null ? f.accidentCount + '건' : '정보 없음'}</span></div>
    <div class="${styles.panelDetailRow}"><span class="${styles.panelLabel}">주소</span><span class="${styles.panelValue}">${f.address || f.district || '정보 없음'}</span></div>`;
  return `<div class="${styles.hoverPanel}">
    <div class="${styles.panelHeader}">${title}</div>
    <div class="${styles.panelBody}">
      <div class="${styles.panelList}"><div class="${styles.panelListTitle}">민원 목록</div>${list}</div>
      <div class="${styles.panelDetail}"><div class="${styles.panelDetailTitle}">상세 정보</div>${detail}</div>
    </div></div>`;
}

function complaintsFingerprint(arr) {
  if (!arr.length) return '';
  return arr.length + ':' + arr[0]?.id + ':' + arr[arr.length - 1]?.id;
}

let cUid = 0;

export default function KakaoMap({ complaints, selectedId, onSelectComplaint, mapConfig }) {
  const containerRef = useRef(null);
  const mapRef = useRef(null);
  const drawRef = useRef({ lines: [], overlays: [], clusters: [] });
  const activeRef = useRef(null);
  const renderTimer = useRef(null);
  const complaintsRef = useRef(complaints);
  const onSelectRef = useRef(onSelectComplaint);
  const fpRef = useRef('');
  const fetchingRef = useRef(false);
  const [sdkLoaded, setSdkLoaded] = useState(false);
  const [error, setError] = useState(null);
  const [loadingRoads, setLoadingRoads] = useState(false);

  onSelectRef.current = onSelectComplaint;

  useEffect(() => {
    const newFp = complaintsFingerprint(complaints);
    if (newFp === fpRef.current) return;
    fpRef.current = newFp;
    complaintsRef.current = complaints;
    render();
  }, [complaints]);

  useEffect(() => {
    const key = mapConfig?.kakao_app_key;
    if (!key) { setError('카카오맵 API 키를 백엔드에서 받아오지 못했습니다'); return; }
    if (window.kakao?.maps) { window.kakao.maps.load(() => setSdkLoaded(true)); return; }
    const s = document.createElement('script');
    s.src = `//dapi.kakao.com/v2/maps/sdk.js?appkey=${key}&autoload=false`;
    s.async = true;
    s.onload = () => window.kakao.maps.load(() => setSdkLoaded(true));
    s.onerror = () => setError('카카오맵 SDK 로딩 실패.');
    document.head.appendChild(s);
  }, [mapConfig]);

  useEffect(() => {
    if (!sdkLoaded || !containerRef.current || !mapConfig) return;
    const kakao = window.kakao;
    const center = mapConfig.center;
    const level = mapConfig.zoom_level;
    const boundary = mapConfig.boundary || [];

    const map = new kakao.maps.Map(containerRef.current, {
      center: new kakao.maps.LatLng(center.lat, center.lng),
      level,
    });
    kakao.maps.event.addListener(map, 'click', () => {
      if (activeRef.current) { activeRef.current.setMap(null); activeRef.current = null; }
    });
    boundary.forEach((ring) => {
      new kakao.maps.Polygon({
        map,
        path: ring.map(([lat, lng]) => new kakao.maps.LatLng(lat, lng)),
        strokeWeight: 4, strokeColor: '#E8356D', strokeOpacity: 0.85,
        strokeStyle: 'solid', fillColor: '#E8356D', fillOpacity: 0.06,
      });
    });
    mapRef.current = map;

    kakao.maps.event.addListener(map, 'zoom_changed', scheduleRender);
    kakao.maps.event.addListener(map, 'dragend', scheduleRender);

    render();
    return () => clearDraw();
  }, [sdkLoaded, mapConfig]);

  function clearDraw() {
    const d = drawRef.current;
    d.lines.forEach((l) => l.setMap(null));
    d.overlays.forEach((o) => o.setMap(null));
    d.clusters.forEach((o) => o.setMap(null));
    d.lines = []; d.overlays = []; d.clusters = [];
    if (activeRef.current) { activeRef.current.setMap(null); activeRef.current = null; }
  }

  function scheduleRender() {
    clearTimeout(renderTimer.current);
    renderTimer.current = setTimeout(render, 200);
  }

  function render() {
    if (!mapRef.current) return;
    const kakao = window.kakao;
    const map = mapRef.current;
    clearDraw();

    const data = complaintsRef.current;
    const zoom = map.getLevel();
    const bounds = map.getBounds();
    const valid = data.filter((c) => c.lat != null && c.lng != null);
    const visible = valid.filter((c) => inBounds(c, bounds));
    const shouldCluster = zoom >= CLUSTER_MIN_ZOOM;
    const d = drawRef.current;
    const weight = strokeW(zoom);

    if (shouldCluster) {
      cUid = 0;
      clusterItems(map, kakao, visible).forEach((group) => {
        const uid = cUid++;
        let cLat = 0, cLng = 0;
        group.forEach((c) => { cLat += c.lat; cLng += c.lng; });
        cLat /= group.length; cLng /= group.length;
        const pos = new kakao.maps.LatLng(cLat, cLng);
        const color = rc(bestRisk(group));
        const marker = new kakao.maps.CustomOverlay({
          content: `<div class="${styles.clusterBubble}" id="cl-${uid}" style="background:${color}"><span class="${styles.clusterCount}">${group.length}</span></div>`,
          position: pos, yAnchor: 0.5, zIndex: 5,
        });
        marker.setMap(map);
        d.clusters.push(marker);

        const panel = new kakao.maps.CustomOverlay({
          content: panelHtml(group), position: pos, yAnchor: 1.2, zIndex: 20,
        });
        d.overlays.push(panel);

        setTimeout(() => {
          const el = document.getElementById(`cl-${uid}`);
          if (!el) return;
          el.addEventListener('mouseenter', () => {
            if (activeRef.current && activeRef.current !== panel) activeRef.current.setMap(null);
            panel.setMap(map);
            activeRef.current = panel;
          });
          el.addEventListener('click', () => {
            const top = group.reduce((a, b) => (RISK_ORDER[b.riskLevel] || 0) > (RISK_ORDER[a.riskLevel] || 0) ? b : a, group[0]);
            onSelectRef.current(top);
          });
        }, 30);
      });
      return;
    }

    visible.forEach((c) => {
      const coords = getLine(c.lat, c.lng);
      const path = coords.map(([lng, lat]) => new kakao.maps.LatLng(lat, lng));
      const color = rc(c.riskLevel);

      const line = new kakao.maps.Polyline({
        map, path, strokeWeight: weight, strokeColor: color,
        strokeOpacity: 0.85, strokeStyle: 'solid',
      });
      d.lines.push(line);

      const hitLine = new kakao.maps.Polyline({
        map, path, strokeWeight: weight + 14,
        strokeColor: '#000000', strokeOpacity: 0.01,
        strokeStyle: 'solid',
      });
      d.lines.push(hitLine);

      const midIdx = Math.floor(coords.length / 2);
      const [mLng, mLat] = coords[midIdx];
      const panel = new kakao.maps.CustomOverlay({
        content: panelHtml([c]),
        position: new kakao.maps.LatLng(mLat, mLng), yAnchor: 1.2, zIndex: 20,
      });
      d.overlays.push(panel);

      kakao.maps.event.addListener(hitLine, 'mouseover', () => {
        line.setOptions({ strokeWeight: weight + 3, strokeOpacity: 1 });
        if (activeRef.current && activeRef.current !== panel) activeRef.current.setMap(null);
        panel.setMap(map);
        activeRef.current = panel;
      });
      kakao.maps.event.addListener(hitLine, 'mouseout', () => {
        line.setOptions({ strokeWeight: weight, strokeOpacity: 0.85 });
        panel.setMap(null);
        if (activeRef.current === panel) activeRef.current = null;
      });
      kakao.maps.event.addListener(hitLine, 'click', () => {
        onSelectRef.current(c);
      });
    });

    const needFetch = visible.filter((c) => !getCached(c.lat, c.lng));
    if (needFetch.length > 0 && !fetchingRef.current) {
      fetchingRef.current = true;
      setLoadingRoads(true);
      fetchBatchRoadGeometry(needFetch).then(() => {
        fetchingRef.current = false;
        setLoadingRoads(false);
        render();
      });
    }
  }

  useEffect(() => {
    if (!mapRef.current || !sdkLoaded || !selectedId) return;
    const c = complaints.find((item) => item.id === selectedId);
    if (!c || c.lat == null) return;
    mapRef.current.panTo(new window.kakao.maps.LatLng(c.lat, c.lng));
  }, [selectedId, complaints, sdkLoaded]);

  if (error) {
    return <div className={styles.mapArea}><div className={styles.error}>{error}</div></div>;
  }

  return (
    <div className={styles.mapArea}>
      <div ref={containerRef} className={styles.mapContainer} />
      {loadingRoads && (
        <div className={styles.roadLoadingBadge}>
          <div className={styles.loadingSpinner} />
          도로 경로 로딩 중…
        </div>
      )}
      <div className={styles.legend}>
        <span className={styles.legendTitle}>위험 등급</span>
        {Object.entries(RISK_LABELS).map(([level, label]) => (
          <div key={level} className={styles.legendItem}>
            <span className={styles.legendLine} style={{ background: RISK_COLORS[level] || RISK_DEFAULT }} />
            <span className={styles.legendLabel}>{label}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
