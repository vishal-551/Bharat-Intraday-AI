""""Free, unofficial Yahoo Finance market-data adapter.

Yahoo Finance availability, latency and coverage are not guaranteed. Never treat
this feed as exchange-grade or as proof of executable prices.
"""
from __future__ import annotations
from datetime import datetime
from zoneinfo import ZoneInfo
from threading import Lock
from collections import deque
from concurrent.futures import ThreadPoolExecutor
import time
import pandas as pd
import yfinance as yf

IST = ZoneInfo("Asia/Kolkata")
SYMBOLS = {
    # Major NSE indices (Yahoo Finance symbols; unofficial feed)
    # Global spot commodity reference (Yahoo symbol; availability is provider-dependent).
    "XAUUSD": "XAUUSD=X",
    "NIFTY 50": "^NSEI", "BANKNIFTY": "^NSEBANK", "FINNIFTY": "^CNXFINANCE",
    "MIDCPNIFTY": "^NSEMDCP50", "NIFTY NEXT 50": "^NSMIDCP",
    "NIFTY 100": "^CNX100", "NIFTY 200": "^CNX200", "NIFTY 500": "^CNX500",
    "NIFTY IT": "^CNXIT", "NIFTY AUTO": "^CNXAUTO", "NIFTY PHARMA": "^CNXPHARMA",
    "NIFTY FMCG": "^CNXFMCG", "NIFTY METAL": "^CNXMETAL", "NIFTY REALTY": "^CNXREALTY",
    "NIFTY ENERGY": "^CNXENERGY", "NIFTY PSU BANK": "^CNXPSUBANK",
    "NIFTY INFRA": "^CNXINFRA", "INDIA VIX": "^INDIAVIX",
    # Liquid NSE equities / widely followed F&O names
    **{name: f"{name}.NS" for name in (
        "RELIANCE HDFCBANK ICICIBANK SBIN INFY TCS ITC LT AXISBANK KOTAKBANK "
        "BHARTIARTL HINDUNILVR BAJFINANCE BAJAJFINSV MARUTI TATAMOTORS "
        "TATASTEEL JSWSTEEL HCLTECH WIPRO TECHM SUNPHARMA DRREDDY CIPLA "
        "APOLLOHOSP TITAN ASIANPAINT ULTRACEMCO GRASIM NTPC POWERGRID ONGC "
        "COALINDIA ADANIENT ADANIPORTS TRENT BEL HAL IRCTC ZOMATO ETERNAL "
        "JIOFIN INDUSINDBK BANKBARODA PNB CANBK IDFCFIRSTB FEDERALBNK "
        "DLF GODREJCP HINDALCO VEDL TATACONSUM TATAPOWER M&M EICHERMOT "
        "HEROMOTOCO BAJAJ-AUTO TVSMOTOR IOC BPCL GAIL PETRONET "
        "DMART PIDILITIND DABUR BRITANNIA NESTLEIND SBILIFE HDFCLIFE "
        "SHRIRAMFIN CHOLAFIN MUTHOOTFIN PFC RECLTD"
    ).split()}
}
CACHE_SECONDS = 15

class FreeMarketFeed:
    def __init__(self):
        self._cache = {}
        self._cache_at = {}
        self._fallback_active = set()
        self._lock = Lock()
        self.last_error = None
        self._fetch_samples = deque(maxlen=100)
        self._last_fetch_at = None
        self._last_fetch_latency_ms = None

    def _record_fetch(self, started_at: float):
        elapsed_ms = round((time.perf_counter() - started_at) * 1000, 1)
        with self._lock:
            self._last_fetch_latency_ms = elapsed_ms
            self._last_fetch_at = datetime.now(IST).isoformat()
            self._fetch_samples.append(elapsed_ms)

    def status(self):
        now = time.time()
        with self._lock:
            ages = {}
            for cache_key, cached_at in self._cache_at.items():
                if len(cache_key) == 3:
                    symbol, interval, period = cache_key
                elif len(cache_key) == 2:
                    symbol, interval = cache_key
                    period = "legacy"
                else:
                    continue
                ages[f"{symbol}:{interval}:{period}"] = round(now - cached_at, 1)
        latest = []
        with self._lock:
            for cache_key, bars in self._cache.items():
                if len(cache_key) == 3:
                    symbol, interval, period = cache_key
                elif len(cache_key) == 2:
                    symbol, interval = cache_key
                    period = "legacy"
                else:
                    continue
                if bars:
                    latest.append({"symbol": symbol, "timeframe": interval, "period": period, "timestamp": bars[-1].get("time")})
        latest.sort(key=lambda x: x["timestamp"] or "", reverse=True)
        now_ist = datetime.now(IST)
        for item in latest:
            try:
                item["age_seconds"] = max(
                    0, round((now_ist - datetime.fromisoformat(item["timestamp"])).total_seconds())
                )
                item["freshness"] = "fresh" if item["age_seconds"] <= 900 else "stale"
            except (TypeError, ValueError):
                item["age_seconds"] = None
                item["freshness"] = "unknown"
        latest_timestamp = latest[0]["timestamp"] if latest else None
        latest_age = latest[0].get("age_seconds") if latest else None
        stale_series = [item for item in latest if item["freshness"] == "stale"]
        with self._lock:
            fallback_keys = set()
            for cache_key in self._fallback_active:
                if len(cache_key) >= 2:
                    fallback_keys.add((cache_key[0], cache_key[1]))
            fallback_series = [
                {"symbol": symbol, "timeframe": interval}
                for symbol, interval in sorted(fallback_keys)
            ]
        with self._lock:
            fetch_samples = sorted(self._fetch_samples)
            latency_metrics = {
                "last_fetch_latency_ms": self._last_fetch_latency_ms,
                "last_fetch_at": self._last_fetch_at,
                "fetch_sample_count": len(fetch_samples),
                "fetch_latency_p50_ms": fetch_samples[int((len(fetch_samples) - 1) * 0.50)] if fetch_samples else None,
                "fetch_latency_p95_ms": fetch_samples[int((len(fetch_samples) - 1) * 0.95)] if fetch_samples else None,
            }
        return {
            **latency_metrics,
            "provider": "Yahoo Finance (unofficial free source)",
            "state": "cached_data_available" if ages else "ready_no_data_yet",
            "configured": True,
            "connected": bool(ages),
            "fresh": latest_age is not None and latest_age <= 900,
            "latest_candle_at": latest_timestamp,
            "latest_candle_age_seconds": latest_age,
            "latest_cached_series": latest[:10],
            "stale_cached_series": stale_series[:10],
            "stale_series_count": len(stale_series),
            "cache_fallback_active": bool(fallback_series),
            "fallback_cached_series": fallback_series,
            "cache_age_seconds": ages,
            "staleness_note": "Freshness uses latest candle timestamp; market-closed periods naturally have older candles.",
            "symbols": list(SYMBOLS),
            "last_error": self.last_error,
            "data_quality": "May be delayed, rate-limited or unavailable; not exchange-grade",
            "product_mode": "INFORMATION_ONLY",
        }

    def history(self, symbol: str, interval: str = "5m", period: str | None = None):
        key = symbol.upper()
        if key not in SYMBOLS:
            raise ValueError("Unsupported symbol")
        allowed_intervals = {"1m","2m","5m","15m","30m","60m","1d","1wk","1mo"}
        if interval not in allowed_intervals:
            raise ValueError("Unsupported chart interval")
        selected_period = period or {"1m":"7d","2m":"60d","5m":"30d","15m":"60d","30m":"60d","60m":"730d","1d":"5y","1wk":"10y","1mo":"max"}[interval]
        if selected_period not in {"1d","5d","1mo","3mo","ytd","1y","5y","10y","max","730d","60d","30d","7d"}:
            raise ValueError("Unsupported chart range")
        cache_key = (key, interval, selected_period)
        now = time.time()
        with self._lock:
            cached = self._cache.get(cache_key)
            cached_at = self._cache_at.get(cache_key, 0)
            if cached is None:
                legacy_key = (key, interval)
                cached = self._cache.get(legacy_key)
                cached_at = self._cache_at.get(legacy_key, 0)
            else:
                legacy_key = None
            if cached is not None and now - cached_at < CACHE_SECONDS:
                return cached.copy()
        ticker = SYMBOLS[key]
        fetch_started = time.perf_counter()
        try:
            frame = yf.Ticker(ticker).history(
                period=selected_period, interval=interval, auto_adjust=False,
                prepost=False, actions=False
            )
            if frame is None or frame.empty:
                raise RuntimeError("Provider returned no candles")
            frame = frame.rename(columns={
                "Open": "open", "High": "high", "Low": "low",
                "Close": "close", "Volume": "volume"
            })
            frame = frame[["open", "high", "low", "close", "volume"]].dropna()
            if frame.index.tz is None:
                frame.index = frame.index.tz_localize("UTC")
            frame.index = frame.index.tz_convert(IST)
            records = [{
                "time": idx.isoformat(),
                "open": float(row.open), "high": float(row.high),
                "low": float(row.low), "close": float(row.close),
                "volume": int(row.volume) if pd.notna(row.volume) else 0
            } for idx, row in frame.iterrows()]
            if not records:
                raise RuntimeError("Provider returned no usable candles")
            self._record_fetch(fetch_started)
            with self._lock:
                self._cache[cache_key] = records
                self._cache_at[cache_key] = time.time()
                self._fallback_active.discard(cache_key)
                self._fallback_active.discard((key, interval))
                self.last_error = None
            return records
        except Exception as exc:
            self._record_fetch(fetch_started)
            # Keep this request's error local: another concurrent refresh may clear
            # self.last_error after a successful fetch before this request raises.
            error_message = type(exc).__name__ + ": " + str(exc)[:180]
            with self._lock:
                self.last_error = error_message
                old = self._cache.get(cache_key)
                fallback_key = cache_key
                if old is None:
                    fallback_key = (key, interval)
                    old = self._cache.get(fallback_key)
                if old:
                    self._fallback_active.add(fallback_key)
            if old:
                return old.copy()
            raise RuntimeError("Free market-data provider unavailable: " + error_message) from exc

    def data_agent_report(self):
        """Machine-readable feed-health report; never labels this unofficial feed as exchange-live."""
        report = self.status()
        report["agent"] = "Bharat Trade Market Data Agent"
        report["agent_state"] = (
            "SOURCE_UNVERIFIED" if report.get("connected") else "NO_DATA"
        )
        report["live_exchange_verified"] = False
        report["real_time_guaranteed"] = False
        report["checks"] = {
            "provider_connected": bool(report.get("connected")),
            "recent_candles_available": bool(report.get("fresh")),
            "stale_series_detected": bool(report.get("stale_series_count")),
            "fallback_cache_in_use": bool(report.get("cache_fallback_active")),
            "exchange_source_verified": False,
        }
        report["operator_message"] = (
            "Unofficial provider data only. Do not assume real-time exchange accuracy."
            if report.get("connected") else
            "No market data currently available. Trading research must wait."
        )
        return report

    def snapshot(self):
        # Keep the homepage market strip responsive: fetch the core NSE indices
        # concurrently instead of serially requesting every supported equity.
        # Yahoo 1m candles are still unofficial interval data, not exchange ticks.
        symbols = (
            "NIFTY 50", "BANKNIFTY", "FINNIFTY", "INDIA VIX",
            "MIDCPNIFTY", "NIFTY NEXT 50", "GIFT NIFTY", "SENSEX",
            "BSE BANKEX", "NIFTY 100",
        )

        def build_row(symbol):
            try:
                bars = self.history(symbol, "1m", period="5d")
                last = bars[-1]
                today = datetime.now(IST).date()
                dated = [(bar, datetime.fromisoformat(bar["time"]).astimezone(IST).date()) for bar in bars]
                today_bars = [bar for bar, day in dated if day == today]
                prior_bars = [bar for bar, day in dated if day < today]
                session_open_reference = prior_bars[-1]["close"] if prior_bars else (today_bars[0]["open"] if today_bars else last["open"])
                change = ((last["close"] / session_open_reference) - 1) * 100 if session_open_reference else 0
                return {
                    "symbol": symbol,
                    "price": round(last["close"], 2),
                    "change_pct": round(change, 2),
                    "status": "FREE_YAHOO_UNVERIFIED",
                    "tick_time": last["time"],
                    "quote_interval": "1m",
                    "change_basis": "previous_session_close",
                }
            except (RuntimeError, ValueError, IndexError):
                return {
                    "symbol": symbol, "price": None, "change_pct": None,
                    "status": "DATA_UNAVAILABLE", "tick_time": None,
                    "quote_interval": "1m", "change_basis": "previous_session_close",
                }

        with ThreadPoolExecutor(max_workers=5, thread_name_prefix="market-snapshot") as pool:
            return list(pool.map(build_row, symbols))

feed = FreeMarketFeed()
