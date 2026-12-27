"""Long-term research memory and daily RSS ingestion.

MongoDB Atlas is the recommended persistent store on hosted deployments.
SQLite is a local-development fallback; ephemeral hosts may reset it.
"""
from __future__ import annotations
import hashlib
import json
import os
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock

_mongo_client = None
_mongo_db = None
_mongo_lock = Lock()
_sqlite_init_lock = Lock()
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
    db = sqlite3.connect(path, timeout=30)
    # WAL allows multiple backend workers/processes to read while another writes.
    # The configured LEARNING_DB_PATH must point to the same durable local volume
    # for every worker; use MongoDB Atlas when workers run on separate hosts.
    db.execute('PRAGMA busy_timeout=30000')
    # Serialize first-time WAL/schema setup across threads sharing this process.
    # SQLite's journal_mode pragma can otherwise race even with busy_timeout.
    with _sqlite_init_lock:
        db.execute('PRAGMA journal_mode=WAL')
        db.execute('PRAGMA synchronous=NORMAL')
        db.execute("""CREATE TABLE IF NOT EXISTS records (
            id TEXT PRIMARY KEY, kind TEXT NOT NULL, created_at TEXT NOT NULL,
            payload TEXT NOT NULL, user_id TEXT)""")
        columns = {row[1] for row in db.execute("PRAGMA table_info(records)").fetchall()}
        if "user_id" not in columns:
            db.execute("ALTER TABLE records ADD COLUMN user_id TEXT")
        db.execute("CREATE INDEX IF NOT EXISTS idx_records_user_kind_created ON records(user_id, kind, created_at)")
        db.commit()
    return db

def store_admin_session(token_hash: str, expires_at: float) -> None:
    """Persist only a digest of the opaque admin bearer token."""
    db = _mongo()
    if db is not None:
        from datetime import datetime
        db.admin_sessions.create_index("expires_at", expireAfterSeconds=0)
        db.admin_sessions.update_one(
            {"_id": token_hash},
            {"$set": {"expires_at": datetime.fromtimestamp(expires_at, timezone.utc)}},
            upsert=True,
        )
        return
    conn = _sqlite()
    try:
        conn.execute("""CREATE TABLE IF NOT EXISTS admin_sessions (
            token_hash TEXT PRIMARY KEY, expires_at REAL NOT NULL)""")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_admin_sessions_expiry ON admin_sessions(expires_at)")
        conn.execute("INSERT OR REPLACE INTO admin_sessions(token_hash, expires_at) VALUES(?, ?)",
                     (token_hash, expires_at))
        conn.commit()
    finally:
        conn.close()


def get_admin_session_expiry(token_hash: str) -> float | None:
    db = _mongo()
    if db is not None:
        row = db.admin_sessions.find_one({"_id": token_hash}, {"expires_at": 1})
        if not row:
            return None
        expiry = row.get("expires_at")
        return expiry.timestamp() if hasattr(expiry, "timestamp") else None
    conn = _sqlite()
    try:
        conn.execute("""CREATE TABLE IF NOT EXISTS admin_sessions (
            token_hash TEXT PRIMARY KEY, expires_at REAL NOT NULL)""")
        row = conn.execute("SELECT expires_at FROM admin_sessions WHERE token_hash=?", (token_hash,)).fetchone()
        return float(row[0]) if row else None
    finally:
        conn.close()


def delete_admin_session(token_hash: str) -> bool:
    db = _mongo()
    if db is not None:
        return db.admin_sessions.delete_one({"_id": token_hash}).deleted_count == 1
    conn = _sqlite()
    try:
        conn.execute("""CREATE TABLE IF NOT EXISTS admin_sessions (
            token_hash TEXT PRIMARY KEY, expires_at REAL NOT NULL)""")
        cur = conn.execute("DELETE FROM admin_sessions WHERE token_hash=?", (token_hash,))
        conn.commit()
        return cur.rowcount == 1
    finally:
        conn.close()


def cleanup_admin_sessions(now: float | None = None) -> int:
    current = time.time() if now is None else now
    db = _mongo()
    if db is not None:
        from datetime import datetime
        result = db.admin_sessions.delete_many({"expires_at": {"$lte": datetime.fromtimestamp(current, timezone.utc)}})
        return int(result.deleted_count)
    conn = _sqlite()
    try:
        conn.execute("""CREATE TABLE IF NOT EXISTS admin_sessions (
            token_hash TEXT PRIMARY KEY, expires_at REAL NOT NULL)""")
        cur = conn.execute("DELETE FROM admin_sessions WHERE expires_at <= ?", (current,))
        conn.commit()
        return int(cur.rowcount)
    finally:
        conn.close()


def _id(kind, payload, user_id=None):
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)
    scope = user_id or "shared"
    return hashlib.sha256((scope + kind + raw).encode()).hexdigest()

def _refuse_ephemeral_fallback():
    """Never silently downgrade a configured hosted MongoDB store to ephemeral SQLite."""
    if os.getenv("MONGODB_URI", "").strip():
        raise RuntimeError(
            "MongoDB Atlas is configured but unavailable; refusing the temporary SQLite "
            "fallback so durable research data is not written to ephemeral storage."
        )


def save_record(kind: str, payload: dict, user_id: str | None = None):
    if kind == "journal" and not user_id:
        raise ValueError("A user account is required for private journal records")
    doc = {"_id": _id(kind, payload, user_id), "kind": kind, "created_at": _now(), "payload": payload, "user_id": user_id}
    db = _mongo()
    if db is not None:
        result = db.learning_records.update_one({"_id": doc["_id"]}, {"$setOnInsert": doc}, upsert=True)
        return {"stored": True, "duplicate": result.upserted_id is None, "storage": "mongodb_atlas"}
    _refuse_ephemeral_fallback()
    conn = _sqlite()
    try:
        cur = conn.execute("INSERT OR IGNORE INTO records(id,kind,created_at,payload,user_id) VALUES(?,?,?,?,?)",
                           (doc["_id"], kind, doc["created_at"], json.dumps(payload, ensure_ascii=False, default=str), user_id))
        conn.commit()
        return {"stored": True, "duplicate": cur.rowcount == 0, "storage": "sqlite_local"}
    finally:
        conn.close()

def recent_records(kind: str | None = None, limit: int = 50, user_id: str | None = None):
    db = _mongo()
    if db is not None:
        query = {"kind": kind} if kind else {}
        if kind == "journal":
            query["user_id"] = user_id
        elif user_id:
            query = {"$and": [query, {"$or": [{"kind": {"$ne": "journal"}}, {"user_id": user_id}]}]}
        else:
            query = {"$and": [query, {"kind": {"$ne": "journal"}}]}
        return list(db.learning_records.find(query, {"_id": 0}).sort("created_at", -1).limit(limit))
    _refuse_ephemeral_fallback()
    conn = _sqlite()
    try:
        if kind == "journal":
            rows = conn.execute("SELECT kind,created_at,payload FROM records WHERE kind=? AND user_id=? ORDER BY created_at DESC LIMIT ?", (kind,user_id,limit)).fetchall()
        elif kind and user_id:
            rows = conn.execute("SELECT kind,created_at,payload FROM records WHERE kind=? AND (kind!='journal' OR user_id=?) ORDER BY created_at DESC LIMIT ?", (kind,user_id,limit)).fetchall()
        elif kind:
            rows = conn.execute("SELECT kind,created_at,payload FROM records WHERE kind=? AND kind!='journal' ORDER BY created_at DESC LIMIT ?", (kind,limit)).fetchall()
        elif user_id:
            rows = conn.execute("SELECT kind,created_at,payload FROM records WHERE kind!='journal' OR user_id=? ORDER BY created_at DESC LIMIT ?", (user_id,limit)).fetchall()
        else:
            rows = conn.execute("SELECT kind,created_at,payload FROM records WHERE kind!='journal' ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
        return [{"kind":k,"created_at":t,"payload":json.loads(p)} for k,t,p in rows]
    finally:
        conn.close()

def ingest_daily_news():
    from .research import get_briefing
    briefing = get_briefing(None, 50)
    saved, duplicates = 0, 0
    for item in briefing.get("items", []):
        # Explainable priority score: relevance, source category and freshness.
        title = str(item.get("title", "")).lower()
        categories = item.get("event_categories", []) or []
        terms = ("rbi", "fed", "inflation", "cpi", "gdp", "budget", "sebi", "fii", "fpi", "dii", "crude", "nifty", "sensex", "earnings")
        score = 15 + min(45, sum(5 for term in terms if term in title)) + min(24, len(categories) * 8)
        published = item.get("published_at")
        freshness = "unknown"
        if published:
            try:
                from datetime import datetime
                age = max(0, (datetime.now(timezone.utc) - datetime.fromisoformat(published)).total_seconds() / 3600)
                freshness = "under_6h" if age <= 6 else "under_24h" if age <= 24 else "older"
                score += 12 if age <= 6 else 6 if age <= 24 else 0
            except (TypeError, ValueError):
                pass
        item["impact_score"] = min(100, score)
        item["impact_level"] = "high_review_priority" if score >= 70 else "medium_review_priority" if score >= 45 else "low_review_priority"
        item["freshness_bucket"] = freshness
        item["impact_method"] = "Heuristic relevance ranking, not a price-direction forecast."
        result = save_record("news", item)
        saved += int(not result["duplicate"])
        duplicates += int(result["duplicate"])
    from .ai_assistant import analyse_market_news
    news_items = briefing.get("items", [])
    try:
        intelligence = analyse_market_news(news_items)
    except RuntimeError as exc:
        intelligence = {"mode": "unavailable", "status": "analysis_failed",
                        "summary": "AI analysis could not complete. Check backend logs and provider configuration.",
                        "event_assessments": [], "error_type": type(exc).__name__}
    ai_record = {"run_at": _now(), "source_type": briefing.get("source_type"),
                 "items_analysed": len(news_items), "intelligence": intelligence}
    ai_saved = save_record("daily_ai_briefing", ai_record)
    summary = {"run_at": _now(), "items_seen": len(news_items),
               "new_items": saved, "duplicates": duplicates,
               "ai_status": intelligence.get("status", "unknown"),
               "ai_mode": intelligence.get("mode", "unknown"),
               "source_errors": briefing.get("source_errors", [])}
    save_record("daily_learning_run", summary)
    return {**summary, "ai_briefing_stored": ai_saved.get("stored", False)}

def learning_insights(limit: int = 500, user_id: str | None = None):
    """Summarise only explicitly journalled observations; never infer a diagnosis."""
    from collections import Counter
    rows = recent_records("journal", limit, user_id=user_id)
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
