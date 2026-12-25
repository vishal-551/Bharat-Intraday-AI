import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import learning_memory as memory


def test_sqlite_admin_sessions_are_shared_between_independent_connections(monkeypatch, tmp_path):
    database = tmp_path / "shared-admin.sqlite3"
    monkeypatch.setenv("LEARNING_DB_PATH", str(database))
    monkeypatch.setattr(memory, "_mongo", lambda: None)

    digest = "a" * 64
    expiry = time.time() + 600
    memory.store_admin_session(digest, expiry)

    # A fresh SQLite connection (as another worker would open) sees the same session.
    assert memory.get_admin_session_expiry(digest) == expiry
    assert memory.delete_admin_session(digest) is True
    assert memory.get_admin_session_expiry(digest) is None


def test_sqlite_session_cleanup_removes_only_expired_rows(monkeypatch, tmp_path):
    database = tmp_path / "session-cleanup.sqlite3"
    monkeypatch.setenv("LEARNING_DB_PATH", str(database))
    monkeypatch.setattr(memory, "_mongo", lambda: None)
    now = time.time()
    memory.store_admin_session("expired-digest", now - 10)
    memory.store_admin_session("valid-digest", now + 600)

    removed = memory.cleanup_admin_sessions(now)
    assert removed == 1
    assert memory.get_admin_session_expiry("expired-digest") is None
    assert memory.get_admin_session_expiry("valid-digest") == now + 600


def test_session_storage_never_needs_raw_bearer_token(monkeypatch, tmp_path):
    database = tmp_path / "session-digest.sqlite3"
    monkeypatch.setenv("LEARNING_DB_PATH", str(database))
    monkeypatch.setattr(memory, "_mongo", lambda: None)
    raw_token = "opaque-secret-bearer-token"
    import hashlib
    digest = hashlib.sha256(raw_token.encode()).hexdigest()
    memory.store_admin_session(digest, time.time() + 600)

    conn = memory._sqlite()
    try:
        row = conn.execute("SELECT token_hash FROM admin_sessions").fetchone()
    finally:
        conn.close()
    assert row[0] == digest
    assert raw_token not in row[0]
