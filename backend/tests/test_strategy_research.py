import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pandas as pd
from app.strategy import build_signal
from app.research import _sentiment

def test_strategy_returns_observations_not_trade_instruction():
    rows = []
    for i in range(40):
        close = 100 + i * 0.25
        rows.append({"time": f"2026-12-25T09:{i%60:02d}:00+05:30",
                     "open": close - 0.1, "high": close + 0.3,
                     "low": close - 0.3, "close": close,
                     "volume": 1000 + i * 10})
    result = build_signal("NIFTY 50", pd.DataFrame(rows), "5m")
    assert result["symbol"] == "NIFTY 50"
    assert result["timeframe"] == "5m"
    assert "classification" in result
    assert "last_price" in result
    assert "observations" in result
    assert "BUY" not in result["classification"]
    assert "SELL" not in result["classification"]

def test_headline_tone_is_explicitly_heuristic():
    result = _sentiment("Company profit growth surges")
    assert result["label"] == "positive_tone"
    assert "not a validated" in result["note"]
