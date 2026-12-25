import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_endpoint_is_public_and_information_only():
    response = client.get("/api/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["product_mode"] == "INFORMATION_ONLY"


def test_admin_status_rejects_unauthenticated_request(monkeypatch):
    monkeypatch.setenv("ADMIN_USERNAME", "operator")
    monkeypatch.setenv("ADMIN_PASSWORD", "test-secret-password")
    response = client.get("/api/admin/status")
    assert response.status_code == 401
    assert response.headers.get("www-authenticate") == "Basic"


def test_admin_status_reports_missing_server_configuration(monkeypatch):
    monkeypatch.delenv("ADMIN_USERNAME", raising=False)
    monkeypatch.delenv("ADMIN_PASSWORD", raising=False)
    response = client.get("/api/admin/status")
    assert response.status_code == 503
    assert "not configured" in response.json()["detail"].lower()


def test_manual_learning_ingest_rejects_unauthenticated_request(monkeypatch):
    monkeypatch.setenv("ADMIN_USERNAME", "operator")
    monkeypatch.setenv("ADMIN_PASSWORD", "test-secret-password")
    response = client.post("/api/learning/ingest")
    assert response.status_code == 401
    assert response.headers.get("www-authenticate") == "Basic"


def test_admin_health_endpoint_rejects_unauthenticated_request(monkeypatch):
    monkeypatch.setenv("ADMIN_USERNAME", "operator")
    monkeypatch.setenv("ADMIN_PASSWORD", "test-secret-password")
    response = client.get("/api/admin/agent-health")
    assert response.status_code == 401
