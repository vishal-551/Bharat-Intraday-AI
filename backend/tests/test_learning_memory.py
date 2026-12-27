import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import learning_memory


def test_storage_status_does_not_expose_connection_error_details(monkeypatch):
    monkeypatch.setattr(learning_memory, "_mongo", lambda: None)
    monkeypatch.setattr(
        learning_memory,
        "_mongo_error",
        "ServerSelectionTimeoutError: mongodb+srv://user:password@example.invalid",
    )
    result = learning_memory.storage_status()
    assert result["storage"] == "sqlite_local"
    assert result["error"] == "ServerSelectionTimeoutError"
    assert "password" not in str(result)
    assert "example.invalid" not in str(result)



def test_configured_atlas_outage_never_writes_to_ephemeral_sqlite(monkeypatch):
    monkeypatch.setenv("MONGODB_URI", "mongodb+srv://redacted.invalid/example")
    monkeypatch.setattr(learning_memory, "_mongo", lambda: None)
    monkeypatch.setattr(
        learning_memory,
        "_sqlite",
        lambda: (_ for _ in ()).throw(AssertionError("SQLite fallback must not run")),
    )

    import pytest
    with pytest.raises(RuntimeError, match="refusing the temporary SQLite"):
        learning_memory.save_record("journal", {"thesis": "test"}, user_id="user-1")


def test_configured_atlas_outage_does_not_silently_return_empty_history(monkeypatch):
    monkeypatch.setenv("MONGODB_URI", "mongodb+srv://redacted.invalid/example")
    monkeypatch.setattr(learning_memory, "_mongo", lambda: None)
    monkeypatch.setattr(
        learning_memory,
        "_sqlite",
        lambda: (_ for _ in ()).throw(AssertionError("SQLite fallback must not run")),
    )

    import pytest
    with pytest.raises(RuntimeError, match="refusing the temporary SQLite"):
        learning_memory.recent_records("journal", user_id="user-1")
