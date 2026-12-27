import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient
from app.main import app
from app.market_provider import feed

client = TestClient(app)


def test_candle_api_preserves_intraday_timeframe_and_caps_lookback(monkeypatch):
    calls = []

    def fake_history(symbol, interval, period=None):
        calls.append((symbol, interval, period))
        return [{"time": "2026-12-28T09:15:00+05:30", "open": 100,
                 "high": 102, "low": 99, "close": 101, "volume": 1000}]

    monkeypatch.setattr(feed, "history", fake_history)
    response = client.get("/api/candles/RELIANCE?timeframe=15m&period=1mo")
    assert response.status_code == 200
    assert calls[-1] == ("RELIANCE", "15m", "1mo")
    assert response.json()["interval"] == "15m"

    response = client.get("/api/candles/RELIANCE?timeframe=1m&period=1mo")
    assert response.status_code == 200
    assert calls[-1] == ("RELIANCE", "1m", "7d")
    assert response.json()["interval"] == "1m"


def test_candle_api_does_not_downgrade_five_minute_to_daily(monkeypatch):
    calls = []

    def fake_history(symbol, interval, period=None):
        calls.append((symbol, interval, period))
        return [{"time": "2026-12-28T09:15:00+05:30", "open": 100,
                 "high": 102, "low": 99, "close": 101, "volume": 1000}]

    monkeypatch.setattr(feed, "history", fake_history)
    response = client.get("/api/candles/NIFTY%2050?timeframe=5m&period=1y")
    assert response.status_code == 200
    assert calls[-1] == ("NIFTY 50", "5m", "60d")
