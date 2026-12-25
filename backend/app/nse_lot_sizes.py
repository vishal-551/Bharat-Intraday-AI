"""Official NSE permitted-lot ingestion, durable snapshots and fail-closed lookup.

NSE publishes the Permitted Lot Sizes CSV under its Equity Derivatives
Contract Information page. Report retrieval time is stored as the snapshot
as-of timestamp; the CSV itself is never treated as a broker contract feed.
"""
from __future__ import annotations

import csv
import hashlib
import io
import re
import time
import urllib.request
from datetime import datetime, timezone
from typing import Any

NSE_LOT_CSV_URL = "https://nsearchives.nseindia.com/content/fo/fo_mktlots.csv"
NSE_INFORMATION_URL = "https://www.nseindia.com/static/products-services/equity-derivatives-contract-information"
CACHE_TTL_SECONDS = 6 * 60 * 60
MAX_REPORT_AGE_SECONDS = 72 * 60 * 60
_cache: dict[str, Any] = {"loaded_at": 0.0, "rows": None, "as_of": None, "sha256": None}


def _key(value: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", str(value).strip().upper())


def parse_nse_lot_report(content: str) -> dict[str, dict[str, int]]:
    """Return {SYMBOL: {EXPIRY_COLUMN: lot_size}} from the official wide CSV."""
    rows = list(csv.reader(io.StringIO(content.lstrip("\ufeff"))))
    if not rows:
        raise ValueError("NSE permitted-lot report is empty")
    header_index = next(
        (i for i, row in enumerate(rows[:12])
         if any(("SYMBOL" in c.upper() or "UNDERLYING" in c.upper()) for c in row)),
        None,
    )
    if header_index is None:
        raise ValueError("NSE report format not recognized: symbol header missing")
    header = rows[header_index]
    symbol_col = next(
        (i for i, col in enumerate(header)
         if "SYMBOL" in col.upper() or "UNDERLYING" in col.upper()), None
    )
    if symbol_col is None:
        raise ValueError("NSE report format not recognized: symbol column missing")
    expiry_cols = {
        _key(col): i for i, col in enumerate(header)
        if _key(col) and i != symbol_col
    }
    if not expiry_cols:
        raise ValueError("NSE report has no expiry columns")
    result: dict[str, dict[str, int]] = {}
    for row in rows[header_index + 1:]:
        if len(row) <= symbol_col:
            continue
        symbol = row[symbol_col].strip().upper()
        if not symbol or symbol in {"SYMBOL", "UNDERLYING"}:
            continue
        lots: dict[str, int] = {}
        for expiry, col_index in expiry_cols.items():
            if col_index >= len(row):
                continue
            raw = row[col_index].strip().replace(",", "")
            if not raw or raw in {"-", "NA", "N/A"}:
                continue
            try:
                value = int(float(raw))
            except ValueError:
                continue
            if value > 0:
                lots[expiry] = value
        if lots:
            result[symbol] = lots
    if not result:
        raise ValueError("NSE report contained no valid symbol/lot-size rows")
    return result


def parse_nse_lot_csv(content: str, symbol: str, expiry: str) -> int:
    """Compatibility helper for a single symbol and expiry lookup."""
    report = parse_nse_lot_report(content)
    symbol_rows = report.get(symbol.strip().upper())
    lot = symbol_rows.get(_key(expiry)) if symbol_rows else None
    if not lot:
        raise ValueError("symbol/expiry has no permitted lot size in the NSE report")
    return lot


def _download_nse_report() -> tuple[str, str]:
    request = urllib.request.Request(
        NSE_LOT_CSV_URL,
        headers={
            "User-Agent": "Mozilla/5.0 BharatIntradayAI/1.0",
            "Accept": "text/csv,application/octet-stream,*/*",
            "Referer": NSE_INFORMATION_URL,
        },
    )
    with urllib.request.urlopen(request, timeout=15) as response:
        if response.status != 200:
            raise RuntimeError("NSE lot-size report is unavailable")
        data = response.read(5_000_000)
    if not data or len(data) >= 5_000_000:
        raise RuntimeError("NSE lot-size report is empty or exceeds the safety limit")
    report = data.decode("utf-8-sig")
    if not report.strip() or "<html" in report[:500].lower():
        raise RuntimeError("NSE did not return a valid CSV report")
    return report, datetime.now(timezone.utc).isoformat()


def _persist_snapshot(rows: dict[str, dict[str, int]], retrieved_at: str,
                      sha256: str, row_count: int) -> None:
    from .learning_memory import save_record
    save_record("nse_lot_report", {
        "source": "NSE_PERMITTED_LOT_SIZE_REPORT",
        "source_url": NSE_LOT_CSV_URL,
        "retrieved_at": retrieved_at,
        "sha256": sha256,
        "symbol_count": len(rows),
        "contract_lot_count": row_count,
        "rows": rows,
    })
    save_record("nse_lot_refresh", {
        "status": "success", "source": "NSE_PERMITTED_LOT_SIZE_REPORT",
        "retrieved_at": retrieved_at, "sha256": sha256,
        "symbol_count": len(rows), "contract_lot_count": row_count,
    })


def latest_nse_lot_snapshot() -> dict[str, Any] | None:
    """Read latest durable snapshot; supports MongoDB Atlas and local SQLite."""
    from .learning_memory import recent_records
    records = recent_records("nse_lot_report", limit=1)
    if not records:
        return None
    payload = records[0].get("payload", {})
    return payload if isinstance(payload, dict) else None


def refresh_nse_lot_report(*, force: bool = True) -> dict[str, Any]:
    """Download, validate, hash and persist a complete NSE CSV snapshot."""
    report, retrieved_at = _download_nse_report()
    rows = parse_nse_lot_report(report)
    digest = hashlib.sha256(report.encode("utf-8")).hexdigest()
    contract_count = sum(len(value) for value in rows.values())
    _persist_snapshot(rows, retrieved_at, digest, contract_count)
    _cache.update({
        "rows": rows, "loaded_at": time.time(), "as_of": retrieved_at,
        "sha256": digest,
    })
    return {
        "status": "success", "source": "NSE_PERMITTED_LOT_SIZE_REPORT",
        "source_url": NSE_LOT_CSV_URL, "retrieved_at": retrieved_at,
        "sha256": digest, "symbol_count": len(rows),
        "contract_lot_count": contract_count,
        "stored": True,
    }


def _load_snapshot() -> tuple[dict[str, dict[str, int]], str, str]:
    now = time.time()
    if _cache["rows"] is not None and now - float(_cache["loaded_at"]) <= CACHE_TTL_SECONDS:
        return _cache["rows"], str(_cache["as_of"]), str(_cache["sha256"] or "")
    snapshot = latest_nse_lot_snapshot()
    if snapshot:
        rows = snapshot.get("rows")
        retrieved_at = snapshot.get("retrieved_at")
        digest = snapshot.get("sha256", "")
        if isinstance(rows, dict) and retrieved_at:
            _cache.update({"rows": rows, "loaded_at": now, "as_of": retrieved_at, "sha256": digest})
            return rows, str(retrieved_at), str(digest)
    report, retrieved_at = _download_nse_report()
    rows = parse_nse_lot_report(report)
    digest = hashlib.sha256(report.encode("utf-8")).hexdigest()
    _persist_snapshot(rows, retrieved_at, digest, sum(len(x) for x in rows.values()))
    _cache.update({"rows": rows, "loaded_at": now, "as_of": retrieved_at, "sha256": digest})
    return rows, retrieved_at, digest


def nse_lot_report_status(*, now: datetime | None = None) -> dict[str, Any]:
    snapshot = latest_nse_lot_snapshot()
    retrieved_at = snapshot.get("retrieved_at") if snapshot else None
    age_seconds = None
    if retrieved_at:
        try:
            stamp = datetime.fromisoformat(str(retrieved_at).replace("Z", "+00:00"))
            age_seconds = max(0, int(((now or datetime.now(timezone.utc)) - stamp).total_seconds()))
        except ValueError:
            retrieved_at = None
    stale = age_seconds is None or age_seconds > MAX_REPORT_AGE_SECONDS
    return {
        "status": "stale" if stale else "fresh",
        "stale_alert": stale,
        "retrieved_at": retrieved_at,
        "age_seconds": age_seconds,
        "max_age_seconds": MAX_REPORT_AGE_SECONDS,
        "source_url": NSE_LOT_CSV_URL,
        "symbol_count": snapshot.get("symbol_count") if snapshot else 0,
        "contract_lot_count": snapshot.get("contract_lot_count") if snapshot else 0,
        "sha256": snapshot.get("sha256") if snapshot else None,
        "warning": "NSE lot-size snapshot is missing or stale. Risk Guardian must block derivative sizing until a fresh report is ingested." if stale else None,
    }


def get_current_nse_lot_size(symbol: str, expiry: str, *, force_refresh: bool = False) -> dict[str, Any]:
    """Return only a fresh official lot-size record; never guess or use stale data."""
    if force_refresh:
        refresh_nse_lot_report()
    try:
        rows, retrieved_at, digest = _load_snapshot()
    except Exception as exc:
        raise RuntimeError("Current NSE permitted-lot report could not be verified; derivative sizing is blocked") from exc
    stamp = datetime.fromisoformat(retrieved_at.replace("Z", "+00:00"))
    age = (datetime.now(timezone.utc) - stamp).total_seconds()
    if age < 0 or age > MAX_REPORT_AGE_SECONDS:
        raise RuntimeError("NSE permitted-lot report is stale; refresh is required and derivative sizing is blocked")
    symbol_rows = rows.get(symbol.strip().upper())
    lot = symbol_rows.get(_key(expiry)) if isinstance(symbol_rows, dict) else None
    if not lot:
        raise RuntimeError("Requested symbol/expiry is not present in the latest NSE permitted-lot report")
    return {
        "symbol": symbol.upper(), "expiry": expiry, "lot_size": int(lot),
        "source": NSE_LOT_CSV_URL, "source_name": "NSE Permitted Lot Sizes",
        "retrieved_at": retrieved_at, "sha256": digest,
        "cache_max_age_seconds": CACHE_TTL_SECONDS,
    }


def clear_lot_cache() -> None:
    _cache.update({"rows": None, "loaded_at": 0.0, "as_of": None, "sha256": None})
