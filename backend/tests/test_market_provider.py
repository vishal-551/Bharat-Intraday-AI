import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.market_provider import MarketProviderManager


class FakeYahoo:
    def __init__(self):
        self.history_calls = []
        self.snapshot_calls = 0

    def status(self):
        return {
            "connected": True,
            "fresh": True,
            "symbols": ["NIFTY 50"],
            "state": "cached_data_available",
        }

    def history(self, symbol, interval):
        self.history_calls.append((symbol, interval))
        return [{"close": 100}]

    def snapshot(self):
        self.snapshot_calls += 1
        return [{"symbol": "NIFTY 50", "price": 100}]


def test_truedata_credentials_do_not_activate_unreviewed_provider(monkeypatch):
    monkeypatch.setenv("MARKET_DATA_PROVIDER", "truedata")
    monkeypatch.setenv("TRUEDATA_USERNAME", "test-user")
    monkeypatch.setenv("TRUEDATA_PASSWORD", "test-password")
    manager = MarketProviderManager()
    fake = FakeYahoo()
    manager.yahoo = fake

    status = manager.status()

    assert status["active_provider"] == "yahoo_free"
    assert status["fallback_active"] is True
    assert status["primary_provider_status"]["configured"] is True
    assert status["primary_provider_status"]["integration_state"] == (
        "awaiting_vendor_api_documentation_and_compliance_review"
    )
    assert "test-password" not in str(status)


def test_market_routes_continue_to_use_yahoo_adapter(monkeypatch):
    monkeypatch.setenv("MARKET_DATA_PROVIDER", "truedata")
    manager = MarketProviderManager()
    fake = FakeYahoo()
    manager.yahoo = fake

    bars = manager.history("NIFTY 50", "5m")
    snapshot = manager.snapshot()

    assert bars == [{"close": 100}]
    assert snapshot == [{"symbol": "NIFTY 50", "price": 100}]
    assert fake.history_calls == [("NIFTY 50", "5m")]
    assert fake.snapshot_calls == 1


def test_unconfigured_truedata_is_reported_without_claiming_connection(monkeypatch):
    monkeypatch.setenv("MARKET_DATA_PROVIDER", "truedata")
    monkeypatch.delenv("TRUEDATA_USERNAME", raising=False)
    monkeypatch.delenv("TRUEDATA_PASSWORD", raising=False)
    manager = MarketProviderManager()
    manager.yahoo = FakeYahoo()

    status = manager.status()

    assert status["primary_provider_status"]["configured"] is False
    assert status["active_provider"] == "yahoo_free"


def test_market_status_identifies_stale_cached_candle_series():
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo
    import time
    from app.free_feed import FreeMarketFeed

    feed = FreeMarketFeed()
    old_time = (datetime.now(ZoneInfo("Asia/Kolkata")) - timedelta(minutes=30)).isoformat()
    feed._cache[("NIFTY 50", "5m")] = [{"time": old_time, "close": 100}]
    feed._cache_at[("NIFTY 50", "5m")] = time.time()

    status = feed.status()

    assert status["stale_series_count"] == 1
    assert status["stale_cached_series"][0]["symbol"] == "NIFTY 50"
    assert status["stale_cached_series"][0]["freshness"] == "stale"
    assert status["latest_candle_age_seconds"] >= 1800


def test_market_status_marks_recent_cached_candle_fresh():
    from datetime import datetime
    from zoneinfo import ZoneInfo
    import time
    from app.free_feed import FreeMarketFeed

    feed = FreeMarketFeed()
    recent_time = datetime.now(ZoneInfo("Asia/Kolkata")).isoformat()
    feed._cache[("NIFTY 50", "5m")] = [{"time": recent_time, "close": 100}]
    feed._cache_at[("NIFTY 50", "5m")] = time.time()

    status = feed.status()

    assert status["stale_series_count"] == 0
    assert status["latest_cached_series"][0]["freshness"] == "fresh"


def test_market_status_reports_when_stale_cache_is_served_after_provider_error(monkeypatch):
    from datetime import datetime
    from zoneinfo import ZoneInfo
    import time
    from app.free_feed import FreeMarketFeed

    feed = FreeMarketFeed()
    feed._cache[("NIFTY 50", "5m")] = [{
        "time": datetime.now(ZoneInfo("Asia/Kolkata")).isoformat(),
        "open": 100, "high": 101, "low": 99, "close": 100, "volume": 10,
    }]
    feed._cache_at[("NIFTY 50", "5m")] = time.time() - 60
    monkeypatch.setattr(
        "app.free_feed.yf.Ticker",
        lambda symbol: type("Ticker", (), {
            "history": lambda self, **kwargs: (_ for _ in ()).throw(RuntimeError("provider down"))
        })(),
    )

    returned = feed.history("NIFTY 50", "5m")
    status = feed.status()

    assert returned[0]["close"] == 100
    assert status["cache_fallback_active"] is True
    assert status["fallback_cached_series"] == [
        {"symbol": "NIFTY 50", "timeframe": "5m"}
    ]
    assert "RuntimeError" in status["last_error"]


def test_successful_provider_refresh_clears_cache_fallback_flag(monkeypatch):
    from datetime import datetime
    from zoneinfo import ZoneInfo
    import pandas as pd
    import time
    from app.free_feed import FreeMarketFeed

    feed = FreeMarketFeed()
    feed._cache[("NIFTY 50", "5m")] = [{
        "time": datetime.now(ZoneInfo("Asia/Kolkata")).isoformat(),
        "open": 100, "high": 101, "low": 99, "close": 100, "volume": 10,
    }]
    feed._cache_at[("NIFTY 50", "5m")] = time.time() - 60
    feed._fallback_active.add(("NIFTY 50", "5m"))
    index = pd.DatetimeIndex([datetime.now(ZoneInfo("Asia/Kolkata"))])
    frame = pd.DataFrame({
        "Open": [101], "High": [102], "Low": [100], "Close": [101.5], "Volume": [20],
    }, index=index)
    monkeypatch.setattr(
        "app.free_feed.yf.Ticker",
        lambda symbol: type("Ticker", (), {"history": lambda self, **kwargs: frame})(),
    )

    refreshed = feed.history("NIFTY 50", "5m")
    status = feed.status()

    assert refreshed[0]["close"] == 101.5
    assert status["cache_fallback_active"] is False
    assert status["fallback_cached_series"] == []
    assert status["last_error"] is None



def test_provider_facade_exposes_market_data_agent_report(monkeypatch):
    monkeypatch.setenv("MARKET_DATA_PROVIDER", "truedata")
    manager = MarketProviderManager()
    fake = FakeYahoo()
    manager.yahoo = fake

    report = manager.data_agent_report()

    assert report["agent"] == "Bharat Trade Market Data Agent"
    assert report["agent_state"] == "SOURCE_UNVERIFIED"
    assert report["live_exchange_verified"] is False
    assert report["real_time_guaranteed"] is False
    assert report["checks"] == {
        "provider_connected": True,
        "recent_candles_available": True,
        "stale_series_detected": False,
        "fallback_cache_in_use": False,
        "exchange_source_verified": False,
    }
    assert report["active_provider"] == "yahoo_free"



def test_provider_error_message_is_stable_if_concurrent_success_clears_shared_error(monkeypatch):
    from app.free_feed import FreeMarketFeed

    feed = FreeMarketFeed()

    class ClearingLock:
        def __init__(self):
            self.entries = 0

        def __enter__(self):
            self.entries += 1
            return self

        def __exit__(self, exc_type, exc, tb):
            # Simulate another concurrent request succeeding and clearing
            # the shared diagnostic after this request records its failure.
            if self.entries == 2:
                feed.last_error = None
            return False

    feed._lock = ClearingLock()
    monkeypatch.setattr(
        "app.free_feed.yf.Ticker",
        lambda symbol: type("Ticker", (), {
            "history": lambda self, **kwargs: (_ for _ in ()).throw(RuntimeError("provider down"))
        })(),
    )

    try:
        feed.history("NIFTY 50", "5m")
    except RuntimeError as exc:
        assert "RuntimeError: provider down" in str(exc)
    else:
        raise AssertionError("Expected provider failure")
