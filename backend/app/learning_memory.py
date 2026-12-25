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
from threading import Lock

_mongo_client = None
_mongo_db = None
_mongo_lock = Lock()
_mongo_error = None

def _now():
    return datetime.now(timezone.utc).isoformat()

def _mongo():
    global _mongo_client, _mongo_db, _mongo_error
    uri = os.getenv("MONGODB_URI", "").strip()
    if not uri:
        _mongo_error = "MONGODB_URI not configured"
        return None
    with _mongo_lock:
        if _mongo_db is not None:
            return _mongo_db
        try:
            from pymongo import MongoClient
            client = MongoClient(uri, serverSelectionTimeoutMS=4000, connectTimeoutMS=4000)
            client.admin.command("ping")
            _mongo_client = client
            _mongo_db = client[os.getenv("MONGODB_DATABASE", "bharat_intraday_ai")]
            _mongo_error = None
            return _mongo_db
        except Exception as exc:
            _mongo_error = type(exc).__name__
            return None

def storage_status():
    db = _mongo()
    if db is not None:
        return {"storage": "mongodb_atlas", "persistent_store_configured": True,
                "persistent_store_connected": True, "fallback_active": False, "error": None}
    configured = bool(os.getenv("MONGODB_URI", "").strip())
    return {"storage": "sqlite_local", "persistent_store_configured": configured,
            "persistent_store_connected": False, "fallback_active": True,
            "error": _mongo_error.split(":", 1)[0] if _mongo_error else None,
            "warning": "SQLite is not durable on ephemeral hosting. MongoDB Atlas is not currently reachable."}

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

def learning_insights(limit: int = 500):
    """Summarise only explicitly journalled observations; never infer a diagnosis."""
    from collections import Counter
    rows = recent_records("journal", limit)
    emotion_counts, symbol_counts, category_counts = Counter(), Counter(), Counter()
    reviewed = 0
    reviewed_emotions, unreviewed_emotions = Counter(), Counter()
    for row in rows:
        payload = row.get("payload", {})
        category_counts[str(payload.get("category") or "analysis")] += 1
        if payload.get("symbol"):
            symbol_counts[str(payload["symbol"]).upper()] += 1
        tags = [str(tag).strip().lower() for tag in payload.get("emotion_tags", []) or [] if str(tag).strip()]
        for tag in tags:
            emotion_counts[tag] += 1
        if str(payload.get("outcome_review") or "").strip():
            reviewed += 1
            for tag in tags:
                reviewed_emotions[tag] += 1
        else:
            for tag in tags:
                unreviewed_emotions[tag] += 1
    return {
        "journal_entries_analysed": len(rows),
        "entries_with_outcome_review": reviewed,
        "category_counts": dict(category_counts.most_common()),
        "symbol_counts": dict(symbol_counts.most_common(20)),
        "self_reported_emotion_tags": dict(emotion_counts.most_common(20)),
        "emotion_tags_on_reviewed_entries": dict(reviewed_emotions.most_common(20)),
        "emotion_tags_on_unreviewed_entries": dict(unreviewed_emotions.most_common(20)),
        "review_coverage_pct": round(reviewed / len(rows) * 100, 1) if rows else 0,
        "insight_limitations": "Descriptive counts from user-entered journal data only. Not a psychological diagnosis, causal finding, or proof of trading edge.",
        "next_step": "Add consistent outcome reviews and structured fields before interpreting recurring patterns."
    }
