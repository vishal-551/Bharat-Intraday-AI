"""Official NSE permitted-lot report ingestion, validation and dated snapshots."""
from __future__ import annotations
import csv, hashlib, io, re, time, urllib.request
from datetime import datetime, timezone
from typing import Any

NSE_LOT_CSV_URL = "https://nsearchives.nseindia.com/content/fo/fo_mktlots.csv"
CACHE_TTL_SECONDS = 6 * 60 * 60
STALE_AFTER_SECONDS = 30 * 60 * 60
_cache: dict[str, Any] = {"loaded_at": 0.0, "rows": None, "as_of": None, "snapshot": None}

def _expiry_key(value: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", str(value).upper())

def _parse_report(content: str) -> tuple[list[str], dict[str, dict[str, int]]]:
    if not content or not content.strip():
        raise ValueError("NSE permitted-lot report is empty")
    rows = list(csv.reader(io.StringIO(content)))
    header_index = next((i for i,row in enumerate(rows[:12]) if any("SYMBOL" in c.upper() or "UNDERLYING" in c.upper() for c in row)), None)
    if header_index is None:
        raise ValueError("NSE report format not recognized: symbol header missing")
    header = [str(x).strip() for x in rows[header_index]]
    symbol_col = next(i for i,col in enumerate(header) if "SYMBOL" in col.upper() or "UNDERLYING" in col.upper())
    expiry_cols = [(i,col) for i,col in enumerate(header) if i != symbol_col and _expiry_key(col)]
    if not expiry_cols:
        raise ValueError("NSE report has no expiry columns")
    lots: dict[str,dict[str,int]] = {}
    for row in rows[header_index+1:]:
        if len(row) <= symbol_col: continue
        symbol = row[symbol_col].strip().upper()
        if not symbol or symbol in {"SYMBOL","UNDERLYING"}: continue
        contracts = {}
        for index,expiry in expiry_cols:
            if index >= len(row): continue
            raw = row[index].replace(",","").strip()
            if not raw: continue
            try: numeric=float(raw); lot=int(numeric)
            except ValueError: continue
            if numeric == lot and lot > 0: contracts[expiry]=lot
        if contracts: lots[symbol]=contracts
    if not lots: raise ValueError("NSE report contains no valid positive lot sizes")
    return [expiry for _,expiry in expiry_cols], lots

def parse_nse_lot_csv(content: str, symbol: str, expiry: str) -> int:
    expiries,lots=_parse_report(content)
    matched=next((key for key in expiries if _expiry_key(key)==_expiry_key(expiry)),None)
    if matched is None: raise ValueError("requested expiry is not present in the latest NSE report")
    try: return lots[symbol.strip().upper()][matched]
    except KeyError as exc: raise ValueError("symbol/expiry has no permitted lot size in the NSE report") from exc

def _download_nse_report() -> tuple[str,str]:
    request=urllib.request.Request(NSE_LOT_CSV_URL,headers={"User-Agent":"Mozilla/5.0 BharatIntradayAI/1.0","Accept":"text/csv,*/*"})
    with urllib.request.urlopen(request,timeout=15) as response:
        if response.status != 200: raise RuntimeError("NSE lot-size report is unavailable")
        data=response.read(5_000_000)
    report=data.decode("utf-8-sig")
    if not report.strip() or "<html" in report[:500].lower(): raise RuntimeError("NSE did not return a valid CSV report")
    _parse_report(report)
    return report,datetime.now(timezone.utc).isoformat()

def _persist_snapshot(snapshot: dict[str,Any]) -> None:
    from .learning_memory import save_record
    save_record("nse_lot_snapshot",snapshot)

def _public_snapshot(snapshot: dict[str,Any]) -> dict[str,Any]:
    return {key:value for key,value in snapshot.items() if key!="lots"} | {"lots_preview":[{"symbol":symbol,"expiries":contracts} for symbol,contracts in list(snapshot.get("lots",{}).items())[:12]]}

def refresh_nse_lot_sizes(*, force_refresh: bool=True) -> dict[str,Any]:
    try:
        report,retrieved_at=_download_nse_report()
        expiries,lots=_parse_report(report)
        snapshot={"source":NSE_LOT_CSV_URL,"source_name":"NSE Permitted Lot Sizes","retrieved_at":retrieved_at,
          "retrieval_date_utc":retrieved_at[:10],"report_sha256":hashlib.sha256(report.encode("utf-8")).hexdigest(),
          "expiries":expiries,"symbols_count":len(lots),"lots":lots,"status":"fresh","stale_after_seconds":STALE_AFTER_SECONDS}
        _cache.update({"rows":report,"loaded_at":time.time(),"as_of":retrieved_at,"snapshot":snapshot})
        _persist_snapshot(snapshot)
        return {"status":"refreshed","snapshot":_public_snapshot(snapshot)}
    except Exception as exc:
        _cache.update({"rows":None,"loaded_at":0.0,"as_of":None,"snapshot":None})
        return {"status":"unavailable","alert":"NSE_LOT_REPORT_REFRESH_FAILED",
          "message":"Official NSE lot-size report could not be refreshed and validated. Derivative sizing remains blocked.",
          "error_type":type(exc).__name__}

def get_latest_nse_lot_status(*, now: datetime|None=None) -> dict[str,Any]:
    from .learning_memory import recent_records
    current=now or datetime.now(timezone.utc)
    if current.tzinfo is None: current=current.replace(tzinfo=timezone.utc)
    records=recent_records("nse_lot_snapshot",limit=1)
    snapshot=records[0]["payload"] if records else _cache.get("snapshot")
    if not snapshot:
        return {"status":"unavailable","stale":True,"alert":"NSE_LOT_REPORT_MISSING",
          "message":"No validated NSE lot-size snapshot is stored. Derivative sizing is blocked.","source":NSE_LOT_CSV_URL}
    try:
        retrieved=datetime.fromisoformat(snapshot["retrieved_at"].replace("Z","+00:00"))
        age=max(0,int((current-retrieved).total_seconds()))
    except (KeyError,TypeError,ValueError): age=STALE_AFTER_SECONDS+1
    stale=age>STALE_AFTER_SECONDS
    return {"status":"stale" if stale else "fresh","stale":stale,
      "alert":"NSE_LOT_REPORT_STALE" if stale else None,
      "message":"NSE lot-size snapshot is stale; refresh before derivative sizing." if stale else None,
      "retrieved_at":snapshot.get("retrieved_at"),"age_seconds":age,"stale_after_seconds":STALE_AFTER_SECONDS,
      "symbols_count":snapshot.get("symbols_count",0),"expiries":snapshot.get("expiries",[]),
      "source":NSE_LOT_CSV_URL,"report_sha256":snapshot.get("report_sha256")}

def get_current_nse_lot_size(symbol: str, expiry: str, *, force_refresh: bool=False) -> dict[str,Any]:
    now=time.time()
    if force_refresh or _cache["rows"] is None or now-float(_cache["loaded_at"])>CACHE_TTL_SECONDS:
        result=refresh_nse_lot_sizes(force_refresh=True)
        if result["status"]!="refreshed": raise RuntimeError(result["message"])
    lot=parse_nse_lot_csv(str(_cache["rows"]),symbol,expiry)
    return {"symbol":symbol.upper(),"expiry":expiry,"lot_size":lot,"source":NSE_LOT_CSV_URL,
      "source_name":"NSE Permitted Lot Sizes","retrieved_at":str(_cache["as_of"]),"cache_max_age_seconds":CACHE_TTL_SECONDS}

def clear_lot_cache() -> None:
    _cache.update({"rows":None,"loaded_at":0.0,"as_of":None,"snapshot":None})
