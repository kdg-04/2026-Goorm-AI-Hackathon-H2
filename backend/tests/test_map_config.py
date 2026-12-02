"""GET /api/v1/map/* 테스트."""

from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client():
    from app.main import app
    return TestClient(app, raise_server_exceptions=False)


DAEGU_CENTER_LAT = 35.8714
DAEGU_CENTER_LNG = 128.6014


class TestMapConfig:
    def test_returns_200_without_key(self, client):
        with patch("app.config.KAKAO_JS_APP_KEY", None):
            resp = client.get("/api/v1/map/config")
        assert resp.status_code == 200
        d = resp.json()
        assert d["kakao_app_key"] is None
        assert d["kakao_app_key_missing_reason"] == "서버에 카카오 키 미설정"
        assert d["center"]["lat"] == pytest.approx(35.8714, abs=0.01)
        assert d["center"]["lng"] == pytest.approx(128.6014, abs=0.01)
        assert isinstance(d["zoom_level"], int)

    def test_returns_key_when_set(self, client):
        with patch("app.config.KAKAO_JS_APP_KEY", "test_key_12345"):
            resp = client.get("/api/v1/map/config")
        d = resp.json()
        assert d["kakao_app_key"] == "test_key_12345"
        assert d["kakao_app_key_missing_reason"] is None

    def test_boundary_in_daegu_range(self, client):
        resp = client.get("/api/v1/map/config")
        d = resp.json()
        boundary = d["boundary"]
        assert boundary is not None
        assert len(boundary) >= 1
        ring = boundary[0]
        assert len(ring) >= 10
        for lat, lng in ring:
            assert 35.5 <= lat <= 36.4, f"lat {lat} out of Daegu range"
            assert 128.2 <= lng <= 129.0, f"lng {lng} out of Daegu range"

    def test_boundary_closed_ring(self, client):
        resp = client.get("/api/v1/map/config")
        ring = resp.json()["boundary"][0]
        assert ring[0] == ring[-1], "첫 점과 끝 점이 같아야 함 (닫힌 ring)"

    def test_boundary_source(self, client):
        resp = client.get("/api/v1/map/config")
        src = resp.json()["boundary_source"]
        assert "vuski/admdongkor" in src
        assert "CC BY 4.0" in src


class TestRoadGeometry:
    def test_returns_coordinates_and_source(self, client):
        resp = client.get(
            "/api/v1/map/road-geometry",
            params={"lat": DAEGU_CENTER_LAT, "lng": DAEGU_CENTER_LNG},
        )
        assert resp.status_code == 200
        d = resp.json()
        assert "coordinates" in d
        assert isinstance(d["coordinates"], list)
        assert "source" in d
        assert "OpenStreetMap" in d["source"]
        assert "note" in d

    def test_missing_lat_returns_422(self, client):
        resp = client.get("/api/v1/map/road-geometry", params={"lng": 128.6})
        assert resp.status_code == 422

    def test_missing_lng_returns_422(self, client):
        resp = client.get("/api/v1/map/road-geometry", params={"lat": 35.87})
        assert resp.status_code == 422

    def test_out_of_daegu_range(self, client):
        resp = client.get(
            "/api/v1/map/road-geometry",
            params={"lat": 37.5, "lng": 127.0},
        )
        assert resp.status_code == 422
        assert "대구 범위" in resp.json()["detail"]

    def test_unknown_coord_returns_empty_with_reason(self, client):
        resp = client.get(
            "/api/v1/map/road-geometry",
            params={"lat": 35.95, "lng": 128.5},
        )
        d = resp.json()
        assert d["coordinates"] == []
        assert d["reason"] == "사전 계산 안 된 좌표"

    def test_precomputed_coord(self, client):
        with patch("app.routers.map._load_road_geometry", return_value={
            "35.880000,128.600000": [[128.5999, 35.8799], [128.6001, 35.8801]],
        }):
            resp = client.get(
                "/api/v1/map/road-geometry",
                params={"lat": 35.88, "lng": 128.6},
            )
        d = resp.json()
        assert len(d["coordinates"]) == 2
        assert d["reason"] is None

    def test_precomputed_empty_route(self, client):
        with patch("app.routers.map._load_road_geometry", return_value={
            "35.870000,128.600000": [],
        }):
            resp = client.get(
                "/api/v1/map/road-geometry",
                params={"lat": 35.87, "lng": 128.6},
            )
        d = resp.json()
        assert d["coordinates"] == []
        assert "150m" in d["reason"] or "실패" in d["reason"]
