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
