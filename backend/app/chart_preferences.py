"""Durable, tenant-scoped chart preferences (MongoDB Atlas or SQLite)."""
from __future__ import annotations
import json, os, sqlite3, time
from pathlib import Path
from .learning_memory import _mongo

def get_chart_preferences(user_id: str) -> dict:
    db = _mongo()
    if db is not None:
        item = db.chart_preferences.find_one({"user_id": user_id}, {"_id": 0, "payload": 1, "updated_at": 1})
        return {"preferences": (item or {}).get("payload", {}), "updated_at": (item or {}).get("updated_at")}
    path = Path(os.getenv("LEARNING_DB_PATH", "./data/learning_memory.sqlite3"))
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=10)
    try:
        conn.execute("CREATE TABLE IF NOT EXISTS chart_preferences (user_id TEXT PRIMARY KEY, payload TEXT NOT NULL, updated_at INTEGER NOT NULL)")
        row = conn.execute("SELECT payload, updated_at FROM chart_preferences WHERE user_id=?", (user_id,)).fetchone()
        conn.commit()
        return {"preferences": json.loads(row[0]), "updated_at": row[1]} if row else {"preferences": {}, "updated_at": None}
    finally:
        conn.close()

def save_chart_preferences(user_id: str, payload: dict) -> dict:
    encoded = json.dumps(payload, separators=(",", ":"), allow_nan=False)
    if len(encoded) > 20000:
        raise ValueError("Chart preferences payload is too large")
    updated_at = int(time.time())
    db = _mongo()
    if db is not None:
        db.chart_preferences.create_index("user_id", unique=True)
        db.chart_preferences.update_one({"user_id": user_id}, {"$set": {"payload": payload, "updated_at": updated_at}}, upsert=True)
    else:
        path = Path(os.getenv("LEARNING_DB_PATH", "./data/learning_memory.sqlite3"))
        path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(path, timeout=10)
        try:
            conn.execute("CREATE TABLE IF NOT EXISTS chart_preferences (user_id TEXT PRIMARY KEY, payload TEXT NOT NULL, updated_at INTEGER NOT NULL)")
            conn.execute("INSERT INTO chart_preferences(user_id,payload,updated_at) VALUES(?,?,?) ON CONFLICT(user_id) DO UPDATE SET payload=excluded.payload,updated_at=excluded.updated_at", (user_id, encoded, updated_at))
            conn.commit()
        finally:
            conn.close()
    return {"preferences": payload, "updated_at": updated_at}
