import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_health_endpoint_is_public_and_information_only():
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["product_mode"] == "INFORMATION_ONLY"


def test_admin_login_requires_server_side_configuration(monkeypatch):
    monkeypatch.delenv("ADMIN_USERNAME", raising=False)
    monkeypatch.delenv("ADMIN_PASSWORD", raising=False)
    response = client.post("/api/admin/session", json={"username": "x", "password": "y"})
    assert response.status_code == 503


def test_admin_login_issues_bearer_session_and_logout_revokes_it(monkeypatch):
    monkeypatch.setenv("ADMIN_USERNAME", "operator")
    monkeypatch.setenv("ADMIN_PASSWORD", "test-secret-password")
    response = client.post("/api/admin/session", json={
        "username": "operator", "password": "test-secret-password"
    })
    assert response.status_code == 200
    token = response.json()["access_token"]
    assert response.json()["token_type"] == "Bearer"
    assert "test-secret-password" not in response.text

    headers = {"Authorization": "Bearer " + token}
    status = client.get("/api/admin/status", headers=headers)
    assert status.status_code == 200
    assert status.json()["authenticated"] is True

    logout = client.delete("/api/admin/session", headers=headers)
    assert logout.status_code == 200
    assert client.get("/api/admin/status", headers=headers).status_code == 401


def test_admin_rejects_basic_auth_and_missing_session(monkeypatch):
    monkeypatch.setenv("ADMIN_USERNAME", "operator")
    monkeypatch.setenv("ADMIN_PASSWORD", "test-secret-password")
    assert client.get("/api/admin/status").status_code == 401
    assert client.get("/api/admin/status", headers={
        "Authorization": "Basic b3BlcmF0b3I6dGVzdC1zZWNyZXQtcGFzc3dvcmQ="
    }).status_code == 401


def test_admin_rejects_invalid_login_and_expired_or_unknown_tokens(monkeypatch):
    monkeypatch.setenv("ADMIN_USERNAME", "operator")
    monkeypatch.setenv("ADMIN_PASSWORD", "test-secret-password")
    bad = client.post("/api/admin/session", json={"username": "operator", "password": "wrong"})
    assert bad.status_code == 401
    assert client.get("/api/admin/status", headers={
        "Authorization": "Bearer unknown-random-token"
    }).status_code == 401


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
        ("GET", "/api/system/readiness"),
    ]
    for method, path in requests:
        response = client.request(method, path)
        assert response.status_code == 401, f"{method} {path} unexpectedly returned {response.status_code}"


def test_cors_preflight_allows_configured_frontend_origin():
    response = client.options("/api/admin/status", headers={
        "Origin": "http://localhost:5173",
        "Access-Control-Request-Method": "GET",
        "Access-Control-Request-Headers": "authorization",
    })
    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == "http://localhost:5173"
    assert "authorization" in response.headers.get("access-control-allow-headers", "").lower()


def test_api_responses_include_baseline_browser_security_headers():
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.headers.get("x-content-type-options") == "nosniff"
    assert response.headers.get("x-frame-options") == "DENY"
    assert response.headers.get("referrer-policy") == "strict-origin-when-cross-origin"
    assert response.headers.get("permissions-policy") == "camera=(), microphone=(), geolocation=()"
    assert response.headers.get("cross-origin-resource-policy") == "cross-origin"


def test_github_pages_origin_can_call_api_cross_origin():
    response = client.options("/api/health", headers={
        "Origin": "https://vishal-551.github.io",
        "Access-Control-Request-Method": "GET",
    })
    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == "https://vishal-551.github.io"


def test_untrusted_origin_is_not_reflected_by_cors():
    response = client.options("/api/health", headers={
        "Origin": "https://example.invalid",
        "Access-Control-Request-Method": "GET",
    })
    assert response.status_code == 400
    assert response.headers.get("access-control-allow-origin") is None


def test_public_api_docs_are_disabled_in_production_mode():
    assert app.docs_url is None
    assert app.redoc_url is None
    assert app.openapi_url is None
    assert client.get("/docs").status_code == 404
    assert client.get("/openapi.json").status_code == 404
