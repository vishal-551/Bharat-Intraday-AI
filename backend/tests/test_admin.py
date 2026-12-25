import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest
from fastapi import HTTPException

from app import admin
from app.main import app, require_admin


def test_admin_requires_server_side_configuration(monkeypatch):
    monkeypatch.delenv("ADMIN_USERNAME", raising=False)
    monkeypatch.delenv("ADMIN_PASSWORD", raising=False)
    with pytest.raises(HTTPException) as exc:
        admin.require_admin(None)
    assert exc.value.status_code == 503


def test_admin_rejects_missing_and_invalid_credentials(monkeypatch):
    monkeypatch.setenv("ADMIN_USERNAME", "operator")
    monkeypatch.setenv("ADMIN_PASSWORD", "strong-test-secret")
    with pytest.raises(HTTPException) as missing:
        admin.require_admin(None)
    assert missing.value.status_code == 401

    wrong = SimpleNamespace(username="operator", password="wrong")
    with pytest.raises(HTTPException) as invalid:
        admin.require_admin(wrong)
    assert invalid.value.status_code == 401


def test_admin_accepts_valid_credentials(monkeypatch):
    monkeypatch.setenv("ADMIN_USERNAME", "operator")
    monkeypatch.setenv("ADMIN_PASSWORD", "strong-test-secret")
    credentials = SimpleNamespace(username="operator", password="strong-test-secret")
    assert admin.require_admin(credentials) is True


def test_admin_status_never_returns_secret_values(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-openai-secret")
    monkeypatch.setenv("OPENAI_MODEL", "test-model")
    monkeypatch.setattr(admin.feed, "status", lambda: {
        "active_provider": "yahoo_free", "primary_provider": "truedata"
    })
    monkeypatch.setattr(admin, "storage_status", lambda: {
        "storage": "sqlite_local", "persistent_store_connected": False
    })

    result = admin.admin_status(True)
    serialized = str(result)
    assert result["authenticated"] is True
    assert result["services"]["ai_research"] == "configured_unverified"
    assert "ai" not in result
    assert "market_data" not in result
    assert "test-openai-secret" not in serialized
    assert "strong-test-secret" not in serialized



def test_admin_market_refresh_returns_provider_snapshot(monkeypatch):
    monkeypatch.setattr(admin.feed, "snapshot", lambda: [{"symbol": "NIFTY 50", "price": 25000}])
    monkeypatch.setattr(admin.feed, "status", lambda: {"active_provider": "yahoo_free"})
    result = admin.admin_refresh_market_data(True)
    assert result["product_mode"] == "INFORMATION_ONLY"
    assert result["market"][0]["symbol"] == "NIFTY 50"
    assert result["status"]["active_provider"] == "yahoo_free"



def test_admin_learning_ingest_is_protected_and_reports_summary(monkeypatch):
    expected = {"run_at": "2026-12-25T10:00:00+00:00", "items_seen": 3,
                "new_items": 2, "duplicates": 1, "source_errors": []}
    monkeypatch.setattr(admin, "ingest_daily_news", lambda: expected)
    result = admin.admin_learning_ingest(True)
    assert result["status"] == "completed"
    assert result["result"]["new_items"] == 2
    assert result["product_mode"] == "INFORMATION_ONLY"


def test_admin_learning_ingest_reports_provider_failure(monkeypatch):
    def fail():
        raise RuntimeError("feed unavailable; token=do-not-leak")
    monkeypatch.setattr(admin, "ingest_daily_news", fail)
    with pytest.raises(HTTPException) as exc:
        admin.admin_learning_ingest(True)
    assert exc.value.status_code == 503
    assert "Learning ingestion failed" in exc.value.detail
    assert "do-not-leak" not in exc.value.detail



def test_admin_activity_returns_bounded_audit_records(monkeypatch):
    captured = {}
    def records(kind, limit):
        captured["kind"] = kind
        captured["limit"] = limit
        return [{"kind": kind, "payload": {"action": "market_data_refresh"}}]
    monkeypatch.setattr(admin, "recent_records", records)
    result = admin.admin_activity(500, True)
    assert captured == {"kind": "admin_audit", "limit": 100}
    assert result["limit"] == 100
    assert result["records"][0]["payload"]["action"] == "market_data_refresh"


def test_admin_refresh_writes_minimal_audit_record(monkeypatch):
    saved = []
    monkeypatch.setattr(admin, "save_record", lambda kind, payload: saved.append((kind, payload)))
    monkeypatch.setattr(admin.feed, "snapshot", lambda: [{"symbol": "NIFTY 50"}])
    monkeypatch.setattr(admin.feed, "status", lambda: {"active_provider": "yahoo_free"})
    admin.admin_refresh_market_data(True)
    assert saved[0][0] == "admin_audit"
    assert saved[0][1]["action"] == "market_data_refresh"
    assert saved[0][1]["details"]["symbols_returned"] == 1



def test_agent_health_distinguishes_configured_from_verified(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "present-but-not-verified")
    monkeypatch.setattr(admin.feed, "status", lambda: {
        "connected": True, "state": "connected", "active_provider": "yahoo_free", "fresh": False
    })
    monkeypatch.setattr(admin, "storage_status", lambda: {
        "persistent_store_connected": False, "storage": "sqlite_local"
    })
    result = admin.admin_agent_health(True)
    assert result["mode"] == "INFORMATION_ONLY"
    assert result["checks"]["ai_research"]["ok"] is True
    assert result["checks"]["ai_research"]["state"] == "configured_unverified"
    assert result["checks"]["market_data"]["state"] == "needs_attention"
    assert result["checks"]["saved_research"]["ok"] is False
    assert result["overall_state"] == "needs_attention"
    assert "provider" not in str(result)
    assert "key_present" not in str(result)


def test_agent_health_reports_missing_ai_configuration(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(admin.feed, "status", lambda: {
        "connected": False, "state": "unavailable", "active_provider": "none", "fresh": False
    })
    monkeypatch.setattr(admin, "storage_status", lambda: {
        "persistent_store_connected": False, "storage": "sqlite_local"
    })
    result = admin.admin_agent_health(True)
    assert result["checks"]["ai_research"]["state"] == "limited_mode"
    assert "key_present" not in str(result)
    assert result["overall_state"] == "needs_attention"


def test_admin_market_refresh_sanitizes_provider_exception(monkeypatch):
    saved = []
    def fail():
        raise RuntimeError("provider failed; api_key=do-not-leak")
    monkeypatch.setattr(admin.feed, "snapshot", fail)
    monkeypatch.setattr(admin, "save_record", lambda kind, payload: saved.append((kind, payload)))
    with pytest.raises(HTTPException) as exc:
        admin.admin_refresh_market_data(True)
    assert exc.value.status_code == 503
    assert "do-not-leak" not in exc.value.detail
    assert "do-not-leak" not in str(saved)
    assert saved[0][1]["details"]["error_type"] == "RuntimeError"


def test_public_learning_ingest_route_requires_admin_dependency():
    route = next(route for route in app.routes if getattr(route, "path", None) == "/api/learning/ingest")
    dependency_calls = {dependency.call for dependency in route.dependant.dependencies}
    assert require_admin in dependency_calls



def test_admin_blocks_repeated_failed_attempts(monkeypatch):
    from fastapi import Request
    from app import admin
    admin._failed_attempts.clear()
    monkeypatch.setenv("ADMIN_USERNAME", "operator")
    monkeypatch.setenv("ADMIN_PASSWORD", "strong-test-secret")
    request = SimpleNamespace(client=SimpleNamespace(host="192.0.2.10"))
    wrong = SimpleNamespace(username="operator", password="wrong")
    for _ in range(5):
        with pytest.raises(HTTPException) as exc:
            admin.require_admin(wrong, request)
        assert exc.value.status_code == 401
    with pytest.raises(HTTPException) as blocked:
        admin.require_admin(wrong, request)
    assert blocked.value.status_code == 429
    admin._failed_attempts.clear()


def test_security_headers_disable_caching_for_private_api():
    import asyncio
    from app.main import add_security_headers
    class Response:
        headers = {}
    async def call_next(_request):
        return Response()
    request = SimpleNamespace(url=SimpleNamespace(path="/api/admin/status", scheme="https"))
    response = asyncio.run(add_security_headers(request, call_next))
    assert response.headers["Cache-Control"] == "no-store, max-age=0"
    assert response.headers["Strict-Transport-Security"].startswith("max-age=")


def test_invalid_admin_credentials_are_rate_limited(monkeypatch):
    monkeypatch.setenv("ADMIN_USERNAME", "operator")
    monkeypatch.setenv("ADMIN_PASSWORD", "strong-test-secret")
    admin._failed_attempts.clear()
    invalid = SimpleNamespace(username="operator", password="wrong")
    for _ in range(admin._BLOCK_AFTER_FAILURES):
        with pytest.raises(HTTPException) as exc:
            admin.require_admin(invalid)
        assert exc.value.status_code == 401
    with pytest.raises(HTTPException) as blocked:
        admin.require_admin(invalid)
    assert blocked.value.status_code == 429
    admin._failed_attempts.clear()


def test_readiness_requires_admin_and_returns_only_safe_service_labels(monkeypatch):
    import app.main as main

    monkeypatch.setenv("OPENAI_API_KEY", "private-test-key")
    monkeypatch.setattr(main, "storage_status", lambda: {
        "persistent_store_connected": True, "storage": "private-database-driver"
    })
    monkeypatch.setattr(admin.feed, "status", lambda: {"connected": True, "fresh": True})
    route = next(route for route in app.routes if getattr(route, "path", None) == "/api/system/readiness")
    assert any(dependency.call is admin.require_admin for dependency in route.dependant.dependencies)

    result = main.system_readiness()
    serialized = str(result)
    assert result["ready"] is True
    assert result["checks"]["saved_research"]["status"] == "Available"
    assert "private-test-key" not in serialized
    assert "private-database-driver" not in serialized
    assert "mongodb" not in serialized.lower()
    assert "openai_key" not in serialized.lower()
