"""Fail-closed lookup for the official NSE permitted-lot-size report."""
from __future__ import annotations

import csv
import io
import re
import time
import urllib.request
from datetime import datetime, timezone
from typing import Any

NSE_LOT_CSV_URL = "https://nsearchives.nseindia.com/content/fo/fo_mktlots.csv"
CACHE_TTL_SECONDS = 6 * 60 * 60
_cache: dict[str, Any] = {"loaded_at": 0.0, "rows": None, "as_of": None}


def _expiry_key(value: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", str(value).upper())


def parse_nse_lot_csv(content: str, symbol: str, expiry: str) -> int:
    """Parse NSE's wide permitted-lot CSV; expiry must match a report column."""
    rows = list(csv.reader(io.StringIO(content)))
    if not rows:
        raise ValueError("NSE permitted-lot report is empty")
    header_index = next((i for i, row in enumerate(rows[:8]) if any("SYMBOL" in c.upper() or "UNDERLYING" in c.upper() for c in row)), None)
    if header_index is None:
        raise ValueError("NSE report format not recognized: symbol header missing")
    header = rows[header_index]
    symbol_col = next(i for i, col in enumerate(header) if "SYMBOL" in col.upper() or "UNDERLYING" in col.upper())
    expiry_col = next((i for i, col in enumerate(header) if _expiry_key(col) == _expiry_key(expiry)), None)
    if expiry_col is None:
        raise ValueError("requested expiry is not present in the latest NSE report")
    wanted = symbol.strip().upper()
    for row in rows[header_index+1:]:
        if len(row) <= max(symbol_col, expiry_col):
            continue
        if row[symbol_col].strip().upper() == wanted:
            try:
                lot = int(float(row[expiry_col].replace(",", "").strip()))
            except (ValueError, AttributeError):
                break
            if lot <= 0:
                break
            return lot
    raise ValueError("symbol/expiry has no permitted lot size in the NSE report")


def _download_nse_report() -> tuple[str, str]:
    request = urllib.request.Request(
        NSE_LOT_CSV_URL,
        headers={"User-Agent": "Mozilla/5.0 BharatIntradayAI/1.0", "Accept": "text/csv,*/*"},
    )
    with urllib.request.urlopen(request, timeout=12) as response:
        if response.status != 200:
            raise RuntimeError("NSE lot-size report is unavailable")
        data = response.read(5_000_000)
    report = data.decode("utf-8-sig")
    if not report.strip() or "<html" in report[:500].lower():
        raise RuntimeError("NSE did not return a valid CSV report")
    return report, datetime.now(timezone.utc).isoformat()


def get_current_nse_lot_size(symbol: str, expiry: str, *, force_refresh: bool = False) -> dict[str, Any]:
    """Fetch/cached official NSE report; never falls back to hard-coded lots."""
    now = time.time()
    if force_refresh or _cache["rows"] is None or now - float(_cache["loaded_at"]) > CACHE_TTL_SECONDS:
        try:
            report, as_of = _download_nse_report()
        except Exception as exc:
            _cache.update({"rows": None, "loaded_at": 0.0, "as_of": None})
            raise RuntimeError("Current NSE permitted-lot report could not be verified; derivative sizing is blocked") from exc
        _cache.update({"rows": report, "loaded_at": now, "as_of": as_of})
    lot = parse_nse_lot_csv(str(_cache["rows"]), symbol, expiry)
    return {
        "symbol": symbol.upper(),
        "expiry": expiry,
        "lot_size": lot,
        "source": NSE_LOT_CSV_URL,
        "source_name": "NSE Permitted Lot Sizes",
        "retrieved_at": _cache["as_of"],
        "cache_max_age_seconds": CACHE_TTL_SECONDS,
    }


def clear_lot_cache() -> None:
    _cache.update({"rows": None, "loaded_at": 0.0, "as_of": None})
