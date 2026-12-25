"""Official NSE permitted-lot ingestion, immutable snapshots and fail-closed lookup.

NSE's contract-information page is the source of truth for the downloadable
Permitted Lot Sizes report. The report URL is discovered from that page rather
than assuming a permanent file URL. Snapshots are timestamped and SHA-256
fingerprinted in the configured durable learning store.
"""
from __future__ import annotations

import csv
import gzip
import hashlib
import io
import re
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from html.parser import HTMLParser
from typing import Any

NSE_INFORMATION_URL = "https://www.nseindia.com/static/products-services/equity-derivatives-contract-information"
NSE_LEGACY_INFORMATION_URL = "https://www.nseindia.com/products-services/equity-derivatives-contract-information"
NSE_ALLOWED_HOSTS = {"www.nseindia.com", "nsearchives.nseindia.com", "betanseapi.nseindia.com"}
CACHE_TTL_SECONDS = 6 * 60 * 60
MAX_REPORT_AGE_SECONDS = 72 * 60 * 60
MAX_DOWNLOAD_BYTES = 15_000_000
_cache: dict[str, Any] = {"loaded_at": 0.0, "rows": None, "as_of": None, "sha256": None}


def _key(value: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", str(value).strip().upper())


class _ReportLinkParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links: list[tuple[str, str]] = []
        self._href = None
        self._text = ""

    def handle_starttag(self, tag, attrs):
        if tag.lower() == "a":
            self._href = dict(attrs).get("href")
            self._text = ""

    def handle_data(self, data):
        if self._href is not None:
            self._text += data

    def handle_endtag(self, tag):
        if tag.lower() == "a" and self._href is not None:
            self.links.append((self._href, self._text.strip()))
            self._href = None
            self._text = ""


def discover_nse_lot_report_url(html: str, page_url: str = NSE_INFORMATION_URL) -> str:
    """Find the official Permitted Lot Sizes download on NSE's contract page."""
    parser = _ReportLinkParser()
    parser.feed(html)
    candidates = []
    for href, label in parser.links:
        combined = (href + " " + label).lower()
        if "permitted" in combined and "lot" in combined:
            url = urllib.parse.urljoin(page_url, href)
            parsed = urllib.parse.urlparse(url)
            if parsed.scheme == "https" and parsed.hostname in NSE_ALLOWED_HOSTS:
                candidates.append(url)
    if not candidates:
        raise RuntimeError("NSE contract page did not expose an official Permitted Lot Sizes download")
    return candidates[0]


def parse_nse_lot_report(content: str) -> dict[str, dict[str, int]]:
    """Return {SYMBOL: {EXPIRY_COLUMN: lot_size}} from NSE's wide CSV."""
    rows = list(csv.reader(io.StringIO(content.lstrip("\ufeff"))))
    if not rows:
        raise ValueError("NSE permitted-lot report is empty")
    header_index = next(
        (i for i, row in enumerate(rows[:15])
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
                number = float(raw)
                value = int(number)
                if number != value:
                    continue
            except ValueError:
                continue
            if 0 < value <= 1_000_000:
                lots[expiry] = value
        if lots:
            result[symbol] = lots
    if not result:
        raise ValueError("NSE report contained no valid symbol/lot-size rows")
    return result


def parse_nse_lot_csv(content: str, symbol: str, expiry: str) -> int:
    report = parse_nse_lot_report(content)
    symbol_rows = report.get(symbol.strip().upper())
    lot = symbol_rows.get(_key(expiry)) if symbol_rows else None
    if not lot:
        raise ValueError("symbol/expiry has no permitted lot size in the NSE report")
    return lot


def _request(url: str, accept: str = "text/html,application/xhtml+xml,*/*") -> bytes:
    request = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (compatible; BharatIntradayAI/1.0)",
        "Accept": accept,
        "Accept-Language": "en-US,en;q=0.9",
        "Referer": NSE_INFORMATION_URL,
    })
    with urllib.request.urlopen(request, timeout=20) as response:
        if response.status != 200:
            raise RuntimeError("NSE report request failed")
        data = response.read(MAX_DOWNLOAD_BYTES + 1)
    if not data or len(data) > MAX_DOWNLOAD_BYTES:
        raise RuntimeError("NSE response is empty or exceeds the download safety limit")
    return data


def _download_nse_report() -> tuple[str, str, str]:
    page = _request(NSE_INFORMATION_URL).decode("utf-8", errors="replace")
    try:
        report_url = discover_nse_lot_report_url(page)
    except RuntimeError:
        # NSE's older public page path may expose the same official download.
        legacy = _request(NSE_LEGACY_INFORMATION_URL).decode("utf-8", errors="replace")
        report_url = discover_nse_lot_report_url(legacy, NSE_LEGACY_INFORMATION_URL)
    raw = _request(report_url, "text/csv,application/gzip,application/octet-stream,*/*")
    if raw[:2] == b"\\x1f\\x8b":
        raw = bytes(gzip.decompress(raw))
    if raw[:2] == b"PK":
        raise RuntimeError("NSE lot report returned an unsupported ZIP archive")
    report = raw.decode("utf-8-sig", errors="strict")
    if not report.strip() or "<html" in report[:500].lower():
        raise RuntimeError("NSE did not return a valid CSV report")
    # Parse before returning: HTML error pages or schema changes cannot overwrite a good snapshot.
    parse_nse_lot_report(report)
    return report, datetime.now(timezone.utc).isoformat(), report_url


def _persist_snapshot(rows: dict[str, dict[str, int]], retrieved_at: str,
                      sha256: str, report_url: str) -> None:
    from .learning_memory import save_record
    contract_count = sum(len(value) for value in rows.values())
    snapshot = {
        "source": "NSE_PERMITTED_LOT_SIZE_REPORT",
        "source_url": report_url,
        "retrieved_at": retrieved_at,
        "sha256": sha256,
        "symbol_count": len(rows),
        "contract_lot_count": contract_count,
        "rows": rows,
    }
    save_record("nse_lot_report", snapshot)
    save_record("nse_lot_refresh", {
        "status": "success", "source": snapshot["source"],
        "source_url": report_url, "retrieved_at": retrieved_at,
        "sha256": sha256, "symbol_count": len(rows),
        "contract_lot_count": contract_count,
    })


def latest_nse_lot_snapshot() -> dict[str, Any] | None:
    from .learning_memory import recent_records
    records = recent_records("nse_lot_report", limit=1)
    if not records:
        return None
    payload = records[0].get("payload", {})
    return payload if isinstance(payload, dict) else None


def refresh_nse_lot_report(*, force: bool = True) -> dict[str, Any]:
    """Download, parse, validate, fingerprint and persist a complete NSE snapshot."""
    try:
        report, retrieved_at, report_url = _download_nse_report()
        rows = parse_nse_lot_report(report)
        digest = hashlib.sha256(report.encode("utf-8")).hexdigest()
        _persist_snapshot(rows, retrieved_at, digest, report_url)
    except Exception as exc:
        # Keep the last known-good snapshot, but persist a visible operational alert.
        try:
            from .learning_memory import save_record
            save_record("nse_lot_refresh", {
                "status": "failed", "attempted_at": datetime.now(timezone.utc).isoformat(),
                "error_type": type(exc).__name__, "message": str(exc)[:240],
                "source_url": NSE_INFORMATION_URL,
            })
        except Exception:
            pass
        raise
    _cache.update({"rows": rows, "loaded_at": time.time(),
                   "as_of": retrieved_at, "sha256": digest})
    return {
        "status": "success", "source": "NSE_PERMITTED_LOT_SIZE_REPORT",
        "source_url": report_url, "retrieved_at": retrieved_at,
        "sha256": digest, "symbol_count": len(rows),
        "contract_lot_count": sum(len(value) for value in rows.values()),
        "stored": True,
    }


def _load_snapshot() -> tuple[dict[str, dict[str, int]], str, str, str]:
    now = time.time()
    if _cache["rows"] is not None and now - float(_cache["loaded_at"]) <= CACHE_TTL_SECONDS:
        return _cache["rows"], str(_cache["as_of"]), str(_cache["sha256"] or ""), NSE_INFORMATION_URL
    snapshot = latest_nse_lot_snapshot()
    if snapshot:
        rows, retrieved_at = snapshot.get("rows"), snapshot.get("retrieved_at")
        if isinstance(rows, dict) and retrieved_at:
            _cache.update({"rows": rows, "loaded_at": now,
                           "as_of": retrieved_at, "sha256": snapshot.get("sha256", "")})
            return rows, str(retrieved_at), str(snapshot.get("sha256", "")), str(snapshot.get("source_url") or NSE_INFORMATION_URL)
    raise RuntimeError("No NSE permitted-lot snapshot is stored; refresh is required")


def nse_lot_report_status(*, now: datetime | None = None) -> dict[str, Any]:
    snapshot = latest_nse_lot_snapshot()
    try:
        from .learning_memory import recent_records
        refresh_rows = recent_records("nse_lot_refresh", limit=1)
        last_refresh = refresh_rows[0].get("payload", {}) if refresh_rows else None
    except Exception:
        last_refresh = None
    retrieved_at = snapshot.get("retrieved_at") if snapshot else None
    age_seconds = None
    if retrieved_at:
        try:
            stamp = datetime.fromisoformat(str(retrieved_at).replace("Z", "+00:00"))
            age_seconds = int(((now or datetime.now(timezone.utc)) - stamp).total_seconds())
        except (ValueError, TypeError):
            retrieved_at = None
    stale = age_seconds is None or age_seconds < 0 or age_seconds > MAX_REPORT_AGE_SECONDS
    return {
        "status": "stale" if stale else "fresh",
        "stale_alert": stale or bool(last_refresh and last_refresh.get("status") == "failed"),
        "retrieved_at": retrieved_at,
        "age_seconds": age_seconds,
        "max_age_seconds": MAX_REPORT_AGE_SECONDS,
        "source_url": snapshot.get("source_url") if snapshot else NSE_INFORMATION_URL,
        "symbol_count": snapshot.get("symbol_count", 0) if snapshot else 0,
        "contract_lot_count": snapshot.get("contract_lot_count", 0) if snapshot else 0,
        "sha256": snapshot.get("sha256") if snapshot else None,
        "last_refresh_status": last_refresh.get("status") if last_refresh else "never_run",
        "last_refresh_attempted_at": (last_refresh.get("attempted_at") or last_refresh.get("retrieved_at")) if last_refresh else None,
        "warning": "NSE lot-size snapshot is missing or stale. Risk Guardian blocks derivative sizing until a fresh official report is ingested." if stale else ("Latest NSE refresh failed; the last good snapshot is retained." if last_refresh and last_refresh.get("status") == "failed" else None),
    }


def get_current_nse_lot_size(symbol: str, expiry: str, *, force_refresh: bool = False) -> dict[str, Any]:
    if force_refresh:
        refresh_nse_lot_report()
    try:
        rows, retrieved_at, digest, report_url = _load_snapshot()
    except Exception as exc:
        raise RuntimeError("Current NSE permitted-lot report is not stored; derivative sizing is blocked until refresh succeeds") from exc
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
        "source": report_url, "source_name": "NSE Permitted Lot Sizes",
        "retrieved_at": retrieved_at, "sha256": digest,
        "cache_max_age_seconds": CACHE_TTL_SECONDS,
    }


def clear_lot_cache() -> None:
    _cache.update({"rows": None, "loaded_at": 0.0, "as_of": None, "sha256": None})
