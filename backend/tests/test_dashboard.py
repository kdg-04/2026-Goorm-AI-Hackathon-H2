def test_dashboard_summary(client):
    r = client.get("/api/v1/dashboard/summary")
    assert r.status_code == 200
    body = r.json()
    assert "total" in body
    assert "pending" in body
    assert "in_progress" in body
    assert "completed" in body
    assert "urgent_review" in body
    assert body["data_meta"]["is_simulation"] is True
    assert body["data_meta"]["data_source"] == "MOCK"
