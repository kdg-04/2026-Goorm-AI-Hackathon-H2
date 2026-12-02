import pytest


class TestListComplaints:
    def test_list_default(self, client):
        r = client.get("/api/v1/complaints")
        assert r.status_code == 200
        body = r.json()
        assert "items" in body
        assert "meta" in body
        assert "data_meta" in body
        assert body["data_meta"]["data_source"] == "MOCK"

    def test_list_filter_status(self, client):
        r = client.get("/api/v1/complaints?status=COMPLETED")
        assert r.status_code == 200
        for item in r.json()["items"]:
            assert item["status"] == "COMPLETED"

    def test_list_filter_risk_level(self, client):
        r = client.get("/api/v1/complaints?risk_level=CRITICAL")
        assert r.status_code == 200
        for item in r.json()["items"]:
            assert item["risk_level"] == "CRITICAL"

    def test_list_pagination(self, client):
        r = client.get("/api/v1/complaints?page=1&size=2")
        assert r.status_code == 200
        body = r.json()
        assert len(body["items"]) <= 2
        assert body["meta"]["page"] == 1
        assert body["meta"]["size"] == 2

    def test_list_geojson(self, client):
        r = client.get("/api/v1/complaints?format=geojson")
        assert r.status_code == 200
        body = r.json()
        assert body["type"] == "FeatureCollection"
        assert "features" in body
        assert "no_location_complaints" in body
        for f in body["features"]:
            coords = f["geometry"]["coordinates"]
            assert len(coords) == 2
            # GeoJSON [lng, lat] 순서 확인
            assert -180 <= coords[0] <= 180
            assert -90 <= coords[1] <= 90

    def test_list_geojson_has_no_location(self, client):
        r = client.get("/api/v1/complaints?format=geojson")
        body = r.json()
        no_loc = body["no_location_complaints"]
        assert len(no_loc) >= 1
        assert "complaint_id" in no_loc[0]
        assert "reason" in no_loc[0]


class TestGetComplaint:
    def test_existing(self, client):
        r = client.get("/api/v1/complaints/C-0001")
        assert r.status_code == 200
        body = r.json()
        assert body["complaint_id"] == "C-0001"
        assert "days_unresolved" in body
        assert "related_complaint_ids" in body

    def test_not_found(self, client):
        r = client.get("/api/v1/complaints/C-9999")
        assert r.status_code == 404

    def test_invalid_id_format(self, client):
        r = client.get("/api/v1/complaints/abc")
        assert r.status_code == 422

    def test_invalid_id_format_numeric(self, client):
        r = client.get("/api/v1/complaints/12345")
        assert r.status_code == 422

    def test_completed_no_unresolved_days(self, client):
        r = client.get("/api/v1/complaints/C-0005")
        assert r.status_code == 200
        assert r.json()["days_unresolved"] is None

    def test_null_cost_preserved(self, client):
        r = client.get("/api/v1/complaints/C-0006")
        assert r.status_code == 200
        body = r.json()
        assert body["cost"] is None
        assert body["cost_unknown_reason"] is not None

    def test_null_location_preserved(self, client):
        r = client.get("/api/v1/complaints/C-0006")
        assert r.status_code == 200
        body = r.json()
        assert body["location"] is None
        assert body["location_missing_reason"] is not None

    def test_data_source_fields(self, client):
        r = client.get("/api/v1/complaints/C-0001")
        body = r.json()
        assert body["data_source"] == "MOCK"
        assert body["risk_level_source"] is not None
        assert body["risk_score_source"] is not None
        assert body["cost_source"] is not None


class TestCreateComplaint:
    def test_create_minimal(self, client):
        r = client.post("/api/v1/complaints", json={"damage_type": "POTHOLE"})
        assert r.status_code == 201
        body = r.json()
        assert body["complaint_id"].startswith("C-")
        assert body["status"] == "PENDING"
        assert body["cost"] is None
        assert body["cost_unknown_reason"] is not None
        assert body["location_missing_reason"] is not None

    def test_create_with_location(self, client):
        r = client.post(
            "/api/v1/complaints",
            json={
                "damage_type": "CRACK",
                "location": {"lat": 35.87, "lng": 128.60},
            },
        )
        assert r.status_code == 201
        body = r.json()
        assert body["location"]["lat"] == 35.87

    def test_create_invalid_damage_type(self, client):
        r = client.post("/api/v1/complaints", json={"damage_type": "INVALID"})
        assert r.status_code == 422


class TestStatusUpdate:
    def test_valid_transition(self, client):
        r = client.patch(
            "/api/v1/complaints/C-0001/status",
            json={"status": "IN_PROGRESS"},
        )
        assert r.status_code == 200
        assert r.json()["status"] == "IN_PROGRESS"

    def test_invalid_transition_backward(self, client):
        r = client.patch(
            "/api/v1/complaints/C-0005/status",
            json={"status": "PENDING"},
        )
        assert r.status_code == 422

    def test_not_found(self, client):
        r = client.patch(
            "/api/v1/complaints/C-9999/status",
            json={"status": "IN_PROGRESS"},
        )
        assert r.status_code == 404

    def test_invalid_id_format(self, client):
        r = client.patch(
            "/api/v1/complaints/bad-id/status",
            json={"status": "IN_PROGRESS"},
        )
        assert r.status_code == 422

    def test_invalid_status_value(self, client):
        r = client.patch(
            "/api/v1/complaints/C-0003/status",
            json={"status": "DELETED"},
        )
        assert r.status_code == 422


class TestDuplicateComplaints:
    """C-0001과 C-0002는 같은 보수대상 R-0001에 연결된 중복 민원"""

    def test_same_repair_target(self, client):
        r1 = client.get("/api/v1/complaints/C-0001")
        r2 = client.get("/api/v1/complaints/C-0002")
        assert r1.json()["repair_target_id"] == r2.json()["repair_target_id"] == "R-0001"

    def test_related_ids_cross_reference(self, client):
        r1 = client.get("/api/v1/complaints/C-0001")
        r2 = client.get("/api/v1/complaints/C-0002")
        assert "C-0002" in r1.json()["related_complaint_ids"]
        assert "C-0001" in r2.json()["related_complaint_ids"]

    def test_duplicate_cost_null_with_reason(self, client):
        r2 = client.get("/api/v1/complaints/C-0002")
        body = r2.json()
        assert body["cost"] is None
        assert body["cost_unknown_reason"] is not None

    def test_budget_groups_by_repair_target(self, client):
        r = client.post("/api/v1/budget/optimize", json={"budget": 50000000})
        body = r.json()
        all_targets = body["selected"] + body["unselected"]
        r0001 = [t for t in all_targets if t["repair_target_id"] == "R-0001"]
        assert len(r0001) == 1
        assert "C-0001" in r0001[0]["complaint_ids"]
        assert "C-0002" in r0001[0]["complaint_ids"]


class TestDataMeta:
    """모든 단건·생성·수정 응답에 data_meta 포함 확인"""

    def test_detail_has_data_meta(self, client):
        r = client.get("/api/v1/complaints/C-0001")
        assert r.status_code == 200
        assert "data_meta" in r.json()
        assert r.json()["data_meta"]["is_simulation"] is True

    def test_create_has_data_meta(self, client):
        r = client.post("/api/v1/complaints", json={"damage_type": "POTHOLE"})
        assert r.status_code == 201
        assert "data_meta" in r.json()

    def test_status_update_has_data_meta(self, client):
        r = client.patch(
            "/api/v1/complaints/C-0004/status",
            json={"status": "IN_PROGRESS"},
        )
        assert r.status_code == 200
        assert "data_meta" in r.json()


class TestErrorFormat:
    """에러 응답이 {"detail", "code"} 형식을 따르는지"""

    def test_404_has_code(self, client):
        r = client.get("/api/v1/complaints/C-9999")
        body = r.json()
        assert "code" in body
        assert body["code"] == "NOT_FOUND"

    def test_422_has_code(self, client):
        r = client.get("/api/v1/complaints/abc")
        body = r.json()
        assert "code" in body
        assert body["code"] == "VALIDATION_ERROR"

    def test_pydantic_422_has_code(self, client):
        r = client.post("/api/v1/complaints", json={"damage_type": "INVALID"})
        body = r.json()
        assert "code" in body
        assert body["code"] == "VALIDATION_ERROR"
