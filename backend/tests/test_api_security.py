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


def test_admin_status_accepts_valid_http_basic_credentials(monkeypatch):
    import base64

    monkeypatch.setenv("ADMIN_USERNAME", "operator")
    monkeypatch.setenv("ADMIN_PASSWORD", "test-secret-password")
    token = base64.b64encode(b"operator:test-secret-password").decode("ascii")
    response = client.get(
        "/api/admin/status",
        headers={"Authorization": f"Basic {token}"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["authenticated"] is True
    assert payload["product_mode"] == "INFORMATION_ONLY"
    assert "test-secret-password" not in response.text


def test_admin_status_rejects_invalid_http_basic_credentials(monkeypatch):
    import base64

    monkeypatch.setenv("ADMIN_USERNAME", "operator")
    monkeypatch.setenv("ADMIN_PASSWORD", "test-secret-password")
    token = base64.b64encode(b"operator:wrong-password").decode("ascii")
    response = client.get(
        "/api/admin/status",
        headers={"Authorization": f"Basic {token}"},
    )
    assert response.status_code == 401
    assert response.headers.get("www-authenticate") == "Basic"
    assert "test-secret-password" not in response.text


def test_cors_preflight_allows_configured_frontend_origin():
    response = client.options(
        "/api/admin/status",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "authorization",
        },
    )
    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == "http://localhost:5173"
    assert "authorization" in response.headers.get("access-control-allow-headers", "").lower()


def test_all_admin_operations_reject_unauthenticated_requests(monkeypatch):
    monkeypatch.setenv("ADMIN_USERNAME", "operator")
    monkeypatch.setenv("ADMIN_PASSWORD", "test-secret-password")
    requests = [
        ("GET", "/api/admin/status"),
        ("POST", "/api/admin/market-data/refresh"),
        ("POST", "/api/admin/learning/ingest"),
        ("GET", "/api/admin/activity"),
        ("GET", "/api/admin/agent-health"),
        ("POST", "/api/learning/ingest"),
    ]
    for method, path in requests:
        response = client.request(method, path)
        assert response.status_code == 401, f"{method} {path} unexpectedly returned {response.status_code}"
        assert response.headers.get("www-authenticate") == "Basic"


def test_admin_activity_rejects_missing_server_configuration(monkeypatch):
    monkeypatch.delenv("ADMIN_USERNAME", raising=False)
    monkeypatch.delenv("ADMIN_PASSWORD", raising=False)
    response = client.get("/api/admin/activity")
    assert response.status_code == 503
    assert "not configured" in response.json()["detail"].lower()

def test_api_responses_include_baseline_browser_security_headers():
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.headers.get("x-content-type-options") == "nosniff"
    assert response.headers.get("x-frame-options") == "DENY"
    assert response.headers.get("referrer-policy") == "strict-origin-when-cross-origin"
    assert response.headers.get("permissions-policy") == "camera=(), microphone=(), geolocation=()"
    assert response.headers.get("cross-origin-resource-policy") == "cross-origin"

def test_github_pages_origin_can_call_api_cross_origin():
    response = client.options(
        "/api/health",
        headers={
            "Origin": "https://vishal-551.github.io",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == "https://vishal-551.github.io"
    assert response.headers.get("cross-origin-resource-policy") == "cross-origin"


def test_untrusted_origin_is_not_reflected_by_cors():
    response = client.options(
        "/api/health",
        headers={
            "Origin": "https://example.invalid",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert response.status_code == 400
    assert response.headers.get("access-control-allow-origin") is None
