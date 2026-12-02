"""OSRM으로 미처리 민원 좌표의 도로 형상을 사전 계산.

사용법:
    python data/scripts/build_road_geometry.py

출력: data/processed/road_geometry.json
"""
from __future__ import annotations

import json
import math
import sys
import time
import urllib.request
import urllib.error
from pathlib import Path

OSRM_BASE = "https://router.project-osrm.org/route/v1/driving"
USER_AGENT = "CityFlow-hackathon-demo"
TIMEOUT_S = 5
SLEEP_S = 1.1
MAX_ROUTE_M = 150
OFFSET_M = 30

BEARING_PAIRS = [(0, 180), (45, 225), (90, 270), (135, 315)]

OUTPUT_PATH = Path(__file__).resolve().parent.parent / "processed" / "road_geometry.json"
BACKEND_ROOT = Path(__file__).resolve().parent.parent.parent


def _offset_point(lat: float, lng: float, bearing_deg: float, dist_m: float) -> tuple[float, float]:
    R = 6_371_000
    d = dist_m / R
    brng = math.radians(bearing_deg)
    rlat = math.radians(lat)
    rlng = math.radians(lng)
    lat2 = math.asin(math.sin(rlat) * math.cos(d) + math.cos(rlat) * math.sin(d) * math.cos(brng))
    lng2 = rlng + math.atan2(
        math.sin(brng) * math.sin(d) * math.cos(rlat),
        math.cos(d) - math.sin(rlat) * math.sin(lat2),
    )
    return round(math.degrees(lat2), 6), round(math.degrees(lng2), 6)


def _route_length_m(coords: list[list[float]]) -> float:
    total = 0.0
    R = 6_371_000
    for i in range(len(coords) - 1):
        lng1, lat1 = coords[i]
        lng2, lat2 = coords[i + 1]
        dlat = math.radians(lat2 - lat1)
        dlng = math.radians(lng2 - lng1)
        a = math.sin(dlat / 2) ** 2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlng / 2) ** 2
        total += R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return total


def _fetch_route_pair(lat: float, lng: float, b1: float, b2: float) -> list[list[float]] | None:
    """한 방향 쌍으로 OSRM route를 호출. MAX_ROUTE_M 이하면 반환, 아니면 None."""
    p1_lat, p1_lng = _offset_point(lat, lng, b1, OFFSET_M)
    p2_lat, p2_lng = _offset_point(lat, lng, b2, OFFSET_M)
    waypoints = f"{p1_lng},{p1_lat};{lng},{lat};{p2_lng},{p2_lat}"
    url = f"{OSRM_BASE}/{waypoints}?overview=full&geometries=geojson"

    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp:
            data = json.loads(resp.read())
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        print(f"    FAIL {b1}/{b2}: {exc}")
        return None

    if data.get("code") != "Ok" or not data.get("routes"):
        print(f"    FAIL {b1}/{b2}: code={data.get('code')}")
        return None

    coords = data["routes"][0]["geometry"]["coordinates"]
    length = _route_length_m(coords)
    if length > MAX_ROUTE_M:
        print(f"    SKIP {b1}/{b2}: {length:.0f}m > {MAX_ROUTE_M}m")
        return None

    print(f"    OK   {b1}/{b2}: {len(coords)} points, {length:.0f}m")
    return coords


def _fetch_route(lat: float, lng: float) -> list[list[float]]:
    """4개 방향 쌍을 순서대로 시도. 150m 이하인 첫 경로를 채택."""
    for b1, b2 in BEARING_PAIRS:
        result = _fetch_route_pair(lat, lng, b1, b2)
        if result is not None:
            return result
        time.sleep(SLEEP_S)
    return []


def _load_pending_coords() -> list[tuple[float, float]]:
    sys.path.insert(0, str(BACKEND_ROOT))
    import os
    os.environ.setdefault("CITYFLOW_DATA_DIR", "engine-3.1")
    from app.services import mock_data
    complaints = mock_data.get_all_complaints()
    seen: set[tuple[float, float]] = set()
    coords: list[tuple[float, float]] = []
    for c in complaints:
        if c.get("status") not in ("PENDING", "IN_PROGRESS"):
            continue
        loc = c.get("location") or {}
        lat, lng = loc.get("lat"), loc.get("lng")
        if lat is None or lng is None:
            continue
        key = (round(lat, 6), round(lng, 6))
        if key not in seen:
            seen.add(key)
            coords.append(key)
    return coords


def main() -> None:
    existing: dict[str, list[list[float]]] = {}
    if OUTPUT_PATH.exists():
        with open(OUTPUT_PATH, encoding="utf-8") as f:
            existing = json.load(f)
        print(f"기존 파일 로드: {len(existing)}건")

    coords = _load_pending_coords()
    print(f"미처리 좌표: {len(coords)}건")

    success = fail = cached = 0
    t0 = time.time()
    for i, (lat, lng) in enumerate(coords):
        key = f"{lat:.6f},{lng:.6f}"
        if key in existing and existing[key]:
            cached += 1
            continue
        print(f"[{i+1}/{len(coords)}] {key}")
        route = _fetch_route(lat, lng)
        if route:
            existing[key] = route
            success += 1
        else:
            existing[key] = []
            fail += 1

        if (i + 1) % 50 == 0:
            OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
            with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
                json.dump(existing, f, ensure_ascii=False)
            print(f"  중간 저장: {len(existing)}건")

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
        json.dump(existing, f, ensure_ascii=False)

    elapsed = time.time() - t0
    print(f"\n완료: 성공={success}, 실패={fail}, 캐시={cached}, 소요={elapsed:.0f}초")
    print(f"파일: {OUTPUT_PATH} ({len(existing)}건)")


if __name__ == "__main__":
    main()
