from __future__ import annotations
import json
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query

from app import config as _cfg

router = APIRouter(prefix="/map", tags=["map"])

_APP_DIR = Path(__file__).resolve().parent.parent
_MAP_CONFIG_PATH = _APP_DIR / "map_config.json"
_BOUNDARY_PATH = _cfg.BASE_DIR / "data" / "processed" / "daegu_boundary.json"

_map_config: dict | None = None
_boundary_data: dict | None = None


def _load_map_config() -> dict:
    global _map_config
    if _map_config is None:
        with open(_MAP_CONFIG_PATH, encoding="utf-8") as f:
            _map_config = json.load(f)
    return _map_config


def _load_boundary() -> dict | None:
    global _boundary_data
    if _boundary_data is None:
        if _BOUNDARY_PATH.is_file():
            with open(_BOUNDARY_PATH, encoding="utf-8") as f:
                _boundary_data = json.load(f)
    return _boundary_data


@router.get("/config")
def get_map_config():
    mc = _load_map_config()
    bd = _load_boundary()

    kakao_key = _cfg.KAKAO_JS_APP_KEY
    missing_reason = None if kakao_key else "서버에 카카오 키 미설정"

    return {
        "kakao_app_key": kakao_key,
        "kakao_app_key_missing_reason": missing_reason,
        "center": mc["center"],
        "zoom_level": mc["zoom_level"],
        "boundary": bd["boundary"] if bd else None,
        "boundary_source": bd["boundary_source"] if bd else None,
    }


_ROAD_GEOM_PATH = _cfg.BASE_DIR / "data" / "processed" / "road_geometry.json"
_road_geom: dict[str, list[list[float]]] | None = None
_OSRM_SOURCE = "OSRM (© OpenStreetMap contributors, ODbL)"
_OSRM_NOTE = "표시용 근사 경로, 실측 위험 구간 아님"


def _load_road_geometry() -> dict[str, list[list[float]]]:
    global _road_geom
    if _road_geom is None:
        if _ROAD_GEOM_PATH.is_file():
            with open(_ROAD_GEOM_PATH, encoding="utf-8") as f:
                _road_geom = json.load(f)
        else:
            _road_geom = {}
    return _road_geom


@router.get("/road-geometry")
def get_road_geometry(
    lat: float = Query(...),
    lng: float = Query(...),
):
    """좌표의 사전 계산된 도로 형상(OSRM) 반환."""
    try:
        lat_f = float(lat)
        lng_f = float(lng)
    except (ValueError, TypeError):
        raise HTTPException(status_code=422, detail="lat·lng는 숫자여야 합니다")

    if not (35.6 <= lat_f <= 36.1 and 128.3 <= lng_f <= 128.8):
        raise HTTPException(status_code=422, detail="대구 범위(위도 35.6~36.1, 경도 128.3~128.8) 밖입니다")

    geom = _load_road_geometry()
    key = f"{lat_f:.6f},{lng_f:.6f}"
    coords = geom.get(key)

    if coords is None:
        return {
            "coordinates": [],
            "source": _OSRM_SOURCE,
            "note": _OSRM_NOTE,
            "reason": "사전 계산 안 된 좌표",
        }

    return {
        "coordinates": coords,
        "source": _OSRM_SOURCE,
        "note": _OSRM_NOTE,
        "reason": None if coords else "경로 150m 초과 또는 OSRM 실패",
    }
