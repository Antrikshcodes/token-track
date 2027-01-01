from fastapi.testclient import TestClient

from tokentrack.main import app


def test_health_reports_database_state(monkeypatch):
    monkeypatch.setattr("tokentrack.main.database_ready", lambda: True)
    response = TestClient(app).get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database_ready": True}


def test_health_reports_degraded_database(monkeypatch):
    monkeypatch.setattr("tokentrack.main.database_ready", lambda: False)
    response = TestClient(app).get("/api/health")
    assert response.json() == {"status": "degraded", "database_ready": False}
