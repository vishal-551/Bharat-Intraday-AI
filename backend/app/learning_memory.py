"""Long-term research memory and daily RSS ingestion.

MongoDB Atlas is the recommended persistent store on hosted deployments.
SQLite is a local-development fallback; ephemeral hosts may reset it.
"""
from __future__ import annotations
import hashlib
import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

def _now():
    return datetime.now(timezone.utc).isoformat()

def _mongo():
    uri = os.getenv("MONGODB_URI", "").strip()
    if not uri:
        return None
    try:
        from pymongo import MongoClient
        client = MongoClient(uri, serverSelectionTimeoutMS=4000)
        client.admin.command("ping")
        return client[os.getenv("MONGODB_DATABASE", "bharat_intraday_ai")]
    except Exception:
        return None

def _sqlite():
    path = Path(os.getenv("LEARNING_DB_PATH", "./data/learning_memory.sqlite3"))
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path)
    db.execute("""CREATE TABLE IF NOT EXISTS records (
        id TEXT PRIMARY KEY, kind TEXT NOT NULL, created_at TEXT NOT NULL,
        payload TEXT NOT NULL)""")
    db.commit()
    return db

def _id(kind, payload):
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256((kind + raw).encode()).hexdigest()

def save_record(kind: str, payload: dict):
    doc = {"_id": _id(kind, payload), "kind": kind, "created_at": _now(), "payload": payload}
    db = _mongo()
    if db is not None:
        result = db.learning_records.update_one({"_id": doc["_id"]}, {"$setOnInsert": doc}, upsert=True)
        return {"stored": True, "duplicate": result.upserted_id is None, "storage": "mongodb_atlas"}
    conn = _sqlite()
    try:
        cur = conn.execute("INSERT OR IGNORE INTO records(id,kind,created_at,payload) VALUES(?,?,?,?)",
                           (doc["_id"], kind, doc["created_at"], json.dumps(payload, ensure_ascii=False, default=str)))
        conn.commit()
        return {"stored": True, "duplicate": cur.rowcount == 0, "storage": "sqlite_local"}
    finally:
        conn.close()

def recent_records(kind: str | None = None, limit: int = 50):
    db = _mongo()
    if db is not None:
        query = {"kind": kind} if kind else {}
        return list(db.learning_records.find(query, {"_id": 0}).sort("created_at", -1).limit(limit))
    conn = _sqlite()
    try:
        if kind:
            rows = conn.execute("SELECT kind,created_at,payload FROM records WHERE kind=? ORDER BY created_at DESC LIMIT ?", (kind,limit)).fetchall()
        else:
            rows = conn.execute("SELECT kind,created_at,payload FROM records ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
        return [{"kind":k,"created_at":t,"payload":json.loads(p)} for k,t,p in rows]
    finally:
        conn.close()

def ingest_daily_news():
    from .research import get_briefing
    briefing = get_briefing(None, 50)
    saved, duplicates = 0, 0
    for item in briefing.get("items", []):
        result = save_record("news", item)
        saved += int(not result["duplicate"])
        duplicates += int(result["duplicate"])
    summary = {"run_at": _now(), "items_seen": len(briefing.get("items", [])),
               "new_items": saved, "duplicates": duplicates,
               "source_errors": briefing.get("source_errors", [])}
    save_record("daily_learning_run", summary)
    return summary
