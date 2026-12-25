from app import learning_memory


def test_journals_are_private_to_each_account(monkeypatch, tmp_path):
    monkeypatch.setenv("LEARNING_DB_PATH", str(tmp_path / "learning.sqlite3"))
    monkeypatch.setattr(learning_memory, "_mongo", lambda: None)

    learning_memory.save_record("journal", {"thesis": "private A"}, user_id="user-a")
    learning_memory.save_record("journal", {"thesis": "private B"}, user_id="user-b")
    learning_memory.save_record("news", {"title": "shared market headline"})

    assert [row["payload"]["thesis"] for row in learning_memory.recent_records("journal", user_id="user-a")] == ["private A"]
    assert [row["payload"]["thesis"] for row in learning_memory.recent_records("journal", user_id="user-b")] == ["private B"]
    assert learning_memory.recent_records("journal", user_id=None) == []
    assert any(row["kind"] == "news" for row in learning_memory.recent_records(user_id="user-a"))


def test_journal_write_requires_account_scope(monkeypatch, tmp_path):
    monkeypatch.setenv("LEARNING_DB_PATH", str(tmp_path / "learning.sqlite3"))
    monkeypatch.setattr(learning_memory, "_mongo", lambda: None)

    try:
        learning_memory.save_record("journal", {"thesis": "not scoped"})
    except ValueError as exc:
        assert "account" in str(exc)
    else:
        raise AssertionError("Unscoped journal writes must be rejected")


def test_sqlite_existing_records_table_migrates_user_id(monkeypatch, tmp_path):
    import sqlite3
    path = tmp_path / "legacy.sqlite3"
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE records (id TEXT PRIMARY KEY, kind TEXT NOT NULL, created_at TEXT NOT NULL, payload TEXT NOT NULL)")
    conn.commit()
    conn.close()

    monkeypatch.setenv("LEARNING_DB_PATH", str(path))
    conn = learning_memory._sqlite()
    try:
        columns = {row[1] for row in conn.execute("PRAGMA table_info(records)").fetchall()}
        assert "user_id" in columns
    finally:
        conn.close()
