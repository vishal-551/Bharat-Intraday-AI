import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest
from fastapi import HTTPException

from app import admin
from app.main import app, require_admin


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


def test_admin_session_is_random_expires_and_can_be_revoked(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    from app import learning_memory
    monkeypatch.setenv("LEARNING_DB_PATH", str(tmp_path / "sessions.sqlite3"))
    monkeypatch.setattr(learning_memory, "_mongo", lambda: None)
    monkeypatch.setenv("ADMIN_USERNAME", "operator")
    monkeypatch.setenv("ADMIN_PASSWORD", "strong-test-secret")
    client = TestClient(app)
    login = client.post("/api/admin/session", json={
        "username": "operator", "password": "strong-test-secret"
    })
    assert login.status_code == 200
    token = login.json()["access_token"]
    assert len(token) >= 48
    assert login.json()["token_type"] == "Bearer"
    headers = {"Authorization": "Bearer " + token}
    assert client.get("/api/admin/status", headers=headers).status_code == 200
    logout = client.delete("/api/admin/session", headers=headers)
    assert logout.status_code == 200
    assert client.get("/api/admin/status", headers=headers).status_code == 401


def test_admin_session_expiry_is_enforced_and_cleaned(monkeypatch, tmp_path):
    import hashlib
    import time
    from fastapi.testclient import TestClient
    from app import learning_memory
    monkeypatch.setenv("LEARNING_DB_PATH", str(tmp_path / "sessions.sqlite3"))
    monkeypatch.setattr(learning_memory, "_mongo", lambda: None)
    monkeypatch.setenv("ADMIN_USERNAME", "operator")
    monkeypatch.setenv("ADMIN_PASSWORD", "strong-test-secret")
    client = TestClient(app)
    login = client.post("/api/admin/session", json={
        "username": "operator", "password": "strong-test-secret"
    })
    token = login.json()["access_token"]
    digest = hashlib.sha256(token.encode()).hexdigest()
    learning_memory.store_admin_session(digest, time.time() - 1)
    response = client.get("/api/admin/status", headers={"Authorization": "Bearer " + token})
    assert response.status_code == 401
    assert learning_memory.get_admin_session_expiry(digest) is None


def test_admin_login_throttles_invalid_credentials(monkeypatch):
    from fastapi.testclient import TestClient
    monkeypatch.setenv("ADMIN_USERNAME", "operator")
    monkeypatch.setenv("ADMIN_PASSWORD", "strong-test-secret")
    admin._failed_attempts.clear()
    client = TestClient(app)
    for _ in range(admin._BLOCK_AFTER_FAILURES):
        response = client.post("/api/admin/session", json={
            "username": "operator", "password": "wrong"
        })
        assert response.status_code == 401
    blocked = client.post("/api/admin/session", json={
        "username": "operator", "password": "wrong"
    })
    assert blocked.status_code == 429
    admin._failed_attempts.clear()



def test_sqlite_admin_sessions_are_shared_across_connections_and_cleanup_expired(monkeypatch, tmp_path):
    import time
    from concurrent.futures import ThreadPoolExecutor
    from app import learning_memory

    monkeypatch.setenv("LEARNING_DB_PATH", str(tmp_path / "shared-admin.sqlite3"))
    monkeypatch.setattr(learning_memory, "_mongo", lambda: None)
    expiry = time.time() + 600
    hashes = [f"session-digest-{index}" for index in range(12)]

    # Separate calls open separate SQLite connections, as independent workers do.
    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(lambda value: learning_memory.store_admin_session(value, expiry), hashes))

    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(learning_memory.get_admin_session_expiry, hashes))
    assert results == [expiry] * len(hashes)

    learning_memory.store_admin_session("expired-session", time.time() - 10)
    removed = learning_memory.cleanup_admin_sessions()
    assert removed == 1
    assert learning_memory.get_admin_session_expiry("expired-session") is None
    assert learning_memory.get_admin_session_expiry(hashes[0]) == expiry


def test_mongodb_admin_session_storage_uses_digest_and_ttl_index(monkeypatch):
    import time
    from datetime import datetime, timezone
    from app import learning_memory

    class Collection:
        def __init__(self):
            self.indexes = []
            self.documents = {}
        def create_index(self, field, **kwargs):
            self.indexes.append((field, kwargs))
        def update_one(self, query, update, upsert=False):
            self.documents[query["_id"]] = update["$set"]["expires_at"]
        def find_one(self, query, projection=None):
            expiry = self.documents.get(query["_id"])
            return {"expires_at": expiry} if expiry else None
        def delete_one(self, query):
            existed = query["_id"] in self.documents
            self.documents.pop(query["_id"], None)
            return SimpleNamespace(deleted_count=int(existed))
        def delete_many(self, query):
            cutoff = query["expires_at"]["$lte"]
            expired = [key for key, value in self.documents.items() if value <= cutoff]
            for key in expired:
                self.documents.pop(key)
            return SimpleNamespace(deleted_count=len(expired))

    collection = Collection()
    db = SimpleNamespace(admin_sessions=collection)
    monkeypatch.setattr(learning_memory, "_mongo", lambda: db)
    expiry = time.time() + 300
    digest = "sha256-token-digest-only"
    learning_memory.store_admin_session(digest, expiry)
    assert collection.indexes == [("expires_at", {"expireAfterSeconds": 0})]
    assert digest in collection.documents
    assert isinstance(collection.documents[digest], datetime)
    assert abs(learning_memory.get_admin_session_expiry(digest) - expiry) < 0.01
    assert learning_memory.delete_admin_session(digest) is True
    assert learning_memory.get_admin_session_expiry(digest) is None


def test_admin_session_cleanup_handles_mongodb_expiry(monkeypatch):
    from datetime import datetime, timezone
    from app import learning_memory

    class Collection:
        def __init__(self):
            self.documents = {"expired": datetime.fromtimestamp(100, timezone.utc),
                              "active": datetime.fromtimestamp(500, timezone.utc)}
        def delete_many(self, query):
            cutoff = query["expires_at"]["$lte"]
            expired = [key for key, value in self.documents.items() if value <= cutoff]
            for key in expired:
                self.documents.pop(key)
            return SimpleNamespace(deleted_count=len(expired))

    collection = Collection()
    monkeypatch.setattr(learning_memory, "_mongo", lambda: SimpleNamespace(admin_sessions=collection))
    assert learning_memory.cleanup_admin_sessions(now=200) == 1
    assert set(collection.documents) == {"active"}


def test_admin_nse_lot_status_exposes_stale_alert_without_credentials(monkeypatch):
    monkeypatch.setattr(admin, "_audit", lambda *args, **kwargs: None)
    monkeypatch.setattr("app.nse_lot_sizes.nse_lot_report_status", lambda: {
        "status": "stale", "stale_alert": True, "retrieved_at": None,
        "symbol_count": 0, "contract_lot_count": 0,
        "warning": "NSE lot-size snapshot is stale",
    })
    result = admin.admin_nse_lot_status(True)
    assert result["stale_alert"] is True
    assert result["status"] == "stale"


def test_admin_nse_lot_refresh_is_audited_and_returns_freshness(monkeypatch):
    monkeypatch.setattr(admin, "_audit", lambda *args, **kwargs: None)
    monkeypatch.setattr("app.nse_lot_sizes.refresh_nse_lot_report", lambda: {
        "status": "success", "retrieved_at": "2026-12-25T03:00:00+00:00",
        "symbol_count": 3, "contract_lot_count": 9, "sha256": "abc",
    })
    monkeypatch.setattr("app.nse_lot_sizes.nse_lot_report_status", lambda: {
        "status": "fresh", "stale_alert": False,
    })
    result = admin.admin_refresh_nse_lot_report(True)
    assert result["refresh"]["status"] == "success"
    assert result["report_status"]["status"] == "fresh"


def test_admin_nse_lot_refresh_failure_does_not_leak_provider_error(monkeypatch):
    monkeypatch.setattr(admin, "_audit", lambda *args, **kwargs: None)
    def fail():
        raise RuntimeError("secret-token=do-not-leak")
    monkeypatch.setattr("app.nse_lot_sizes.refresh_nse_lot_report", fail)
    with pytest.raises(HTTPException) as exc:
        admin.admin_refresh_nse_lot_report(True)
    assert exc.value.status_code == 503
    assert "do-not-leak" not in exc.value.detail
