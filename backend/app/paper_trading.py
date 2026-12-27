"""Account-scoped paper trading simulator state, orders and durable ledger."""
from __future__ import annotations
from datetime import datetime, timezone
import json, os, sqlite3
from pathlib import Path
from .learning_memory import _mongo, _refuse_ephemeral_fallback

INITIAL_CASH = 100000.0


def _now():
    return datetime.now(timezone.utc).isoformat()


def _empty(user_id):
    return {"user_id": user_id, "cash": INITIAL_CASH, "orders": [], "ledger": [],
            "version": 0, "created_at": _now(), "updated_at": _now()}


def _sqlite():
    path = Path(os.getenv("LEARNING_DB_PATH", "./data/learning_memory.sqlite3"))
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=30)
    conn.execute("PRAGMA busy_timeout=30000")
    conn.execute("""CREATE TABLE IF NOT EXISTS paper_portfolios (
        user_id TEXT PRIMARY KEY, cash REAL NOT NULL, orders TEXT NOT NULL,
        ledger TEXT NOT NULL, version INTEGER NOT NULL, created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL)""")
    return conn


def get_state(user_id: str):
    db = _mongo()
    if db is not None:
        db.paper_portfolios.create_index("user_id", unique=True)
        db.paper_portfolios.update_one({"user_id": user_id},
            {"$setOnInsert": _empty(user_id)}, upsert=True)
        doc = db.paper_portfolios.find_one({"user_id": user_id}, {"_id": 0})
        return doc
    _refuse_ephemeral_fallback()
    conn = _sqlite()
    try:
        conn.execute("INSERT OR IGNORE INTO paper_portfolios VALUES(?,?,?,?,?,?,?)",
            (user_id, INITIAL_CASH, "[]", "[]", 0, _now(), _now()))
        conn.commit()
        row = conn.execute("SELECT cash,orders,ledger,version,created_at,updated_at FROM paper_portfolios WHERE user_id=?", (user_id,)).fetchone()
        return {"user_id": user_id, "cash": row[0], "orders": json.loads(row[1]),
                "ledger": json.loads(row[2]), "version": row[3],
                "created_at": row[4], "updated_at": row[5]}
    finally:
        conn.close()


def _position_qty(orders, symbol):
    return sum((int(o["quantity"]) if o["side"] == "BUY" else -int(o["quantity"]))
               for o in orders if o["symbol"] == symbol)


def place_order(user_id: str, symbol: str, side: str, quantity: int, price: float,
                stop=None, target=None, reason="Manual"):
    symbol = symbol.strip().upper()
    if not symbol or len(symbol) > 32 or side not in {"BUY", "SELL"}:
        raise ValueError("Invalid symbol or side")
    if quantity < 1 or quantity > 1000000 or price <= 0:
        raise ValueError("Quantity and price must be positive and within limits")
    if stop is not None and stop <= 0 or target is not None and target <= 0:
        raise ValueError("Stop and target must be positive")
    for _ in range(8):
        state = get_state(user_id)
        cash = float(state["cash"])
        orders = state["orders"]
        cost = quantity * price
        new_cash = cash - cost if side == "BUY" else cash + cost
        if side == "BUY" and cost > cash:
            raise ValueError("Insufficient virtual cash")
        if side == "SELL" and quantity > _position_qty(orders, symbol):
            raise ValueError("Sell quantity exceeds available paper position")
        now = _now()
        order = {"id": __import__("secrets").token_urlsafe(12), "symbol": symbol,
                 "side": side, "quantity": quantity, "price": price,
                 "stop": stop, "target": target, "reason": reason,
                 "time": now, "created_at": now}
        ledger = {"id": __import__("secrets").token_urlsafe(12), "type": "ORDER_FILL",
                  "order_id": order["id"], "symbol": symbol, "side": side,
                  "quantity": quantity, "price": price,
                  "cash_delta": -cost if side == "BUY" else cost, "balance_after": new_cash,
                  "created_at": now}
        db = _mongo()
        if db is not None:
            result = db.paper_portfolios.update_one(
                {"user_id": user_id, "version": state["version"]},
                {"$set": {"cash": new_cash, "updated_at": now},
                 "$push": {"orders": order, "ledger": ledger}, "$inc": {"version": 1}})
            if result.modified_count == 1:
                return {"order": order, "cash": new_cash, "version": state["version"] + 1}
        else:
            _refuse_ephemeral_fallback()
            conn = _sqlite()
            try:
                conn.execute("BEGIN IMMEDIATE")
                row = conn.execute("SELECT cash,orders,ledger,version FROM paper_portfolios WHERE user_id=?", (user_id,)).fetchone()
                if row is None or row[3] != state["version"]:
                    conn.rollback()
                    continue
                current_orders = json.loads(row[1])
                current_cash = float(row[0])
                if side == "BUY" and cost > current_cash:
                    raise ValueError("Insufficient virtual cash")
                if side == "SELL" and quantity > _position_qty(current_orders, symbol):
                    raise ValueError("Sell quantity exceeds available paper position")
                current_cash += -cost if side == "BUY" else cost
                current_orders.append(order)
                current_ledger = json.loads(row[2]); current_ledger.append({**ledger, "balance_after": current_cash})
                conn.execute("UPDATE paper_portfolios SET cash=?,orders=?,ledger=?,version=version+1,updated_at=? WHERE user_id=?",
                    (current_cash, json.dumps(current_orders), json.dumps(current_ledger), now, user_id))
                conn.commit()
                return {"order": order, "cash": current_cash, "version": row[3] + 1}
            finally:
                conn.close()
    raise RuntimeError("Paper portfolio changed concurrently; retry the order")


def import_legacy(user_id: str, cash: float, orders: list):
    """One-time idempotent import from the previous browser-local simulator."""
    if not 0 < cash <= 1000000000 or len(orders) > 5000:
        raise ValueError("Invalid legacy paper portfolio")
    db = _mongo()
    state = get_state(user_id)
    if state.get("legacy_imported"):
        return {"imported": False, "reason": "already_imported", "state": state}
    if state.get("orders") or state.get("ledger") or state.get("version", 0):
        return {"imported": False, "reason": "portfolio_already_in_use", "state": state}
    clean = []
    for item in orders:
        side = str(item.get("side", "")).upper()
        symbol = str(item.get("symbol", "")).strip().upper()
        qty, price = int(item.get("quantity", 0)), float(item.get("price", 0))
        if side not in {"BUY", "SELL"} or not symbol or qty < 1 or price <= 0:
            raise ValueError("Legacy order contains invalid fields")
        clean.append({"id": str(item.get("id") or __import__("secrets").token_urlsafe(12)),
            "symbol": symbol, "side": side, "quantity": qty, "price": price,
            "stop": item.get("stop"), "target": item.get("target"),
            "reason": item.get("reason", "Legacy import"),
            "time": item.get("time") or _now(), "created_at": _now()})
    ledger = [{"id": __import__("secrets").token_urlsafe(12), "type": "LEGACY_IMPORT",
        "order_id": o["id"], "symbol": o["symbol"], "side": o["side"],
        "quantity": o["quantity"], "price": o["price"],
        "cash_delta": 0, "balance_after": cash, "created_at": _now()} for o in clean]
    now = _now()
    if db is not None:
        result = db.paper_portfolios.update_one(
            {"user_id": user_id, "version": 0, "orders": {"$size": 0}},
            {"$set": {"cash": cash, "orders": clean, "ledger": ledger,
                      "legacy_imported": True, "updated_at": now}, "$inc": {"version": 1}})
        if result.modified_count != 1:
            return {"imported": False, "reason": "portfolio_already_in_use", "state": get_state(user_id)}
    else:
        _refuse_ephemeral_fallback()
        conn = _sqlite()
        try:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT version,orders FROM paper_portfolios WHERE user_id=?", (user_id,)).fetchone()
            if not row or row[0] != 0 or json.loads(row[1]):
                conn.rollback()
                return {"imported": False, "reason": "portfolio_already_in_use", "state": get_state(user_id)}
            conn.execute("UPDATE paper_portfolios SET cash=?,orders=?,ledger=?,version=1,updated_at=? WHERE user_id=?",
                (cash, json.dumps(clean), json.dumps(ledger), now, user_id))
            conn.commit()
        finally:
            conn.close()
    return {"imported": True, "state": get_state(user_id)}
