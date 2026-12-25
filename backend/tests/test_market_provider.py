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
